"""
Bank reconciliation service:
- Parses bank CSV statements with configurable column mappings
- Regex-based challan extraction from bank narrations
- Automatic matching and reconciliation against unpaid challans
- Flags discrepancies (mismatched amount, challan not found, already paid)
"""
import csv
import io
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime
from django.db import transaction
from django.utils import timezone
from fees.models import BankStatementImport, BankStatementLine, Challan, Payment
from fees.services import record_payment_safe


def parse_amount(val_str):
    """Clean and parse currency amount string."""
    if not val_str:
        return Decimal('0.00')
    cleaned = str(val_str).replace('PKR', '').replace('Rs.', '').replace(',', '').strip()
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return Decimal('0.00')


def extract_challan_number(text):
    """
    Extracts Challan number pattern like CH-2026F-BSCS1-0001 from a raw narration string.
    """
    if not text:
        return ""
    match = re.search(r'(CH-[A-Z0-9]+-[A-Z0-9\-]+)', text, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return ""


def reconcile_bank_statement(statement_import, csv_content, column_mapping=None, auto_pay=True):
    """
    Parses and matches bank statement CSV lines against Challans.
    column_mapping: dict with keys 'date', 'challan_no', 'amount', 'reference'
    """
    if column_mapping is None:
        column_mapping = {}

    io_string = io.StringIO(csv_content)
    reader = csv.DictReader(io_string)

    # Normalize headers
    fieldnames = [f.strip().lower() for f in (reader.fieldnames or [])]
    raw_to_norm = {f: f.strip().lower() for f in (reader.fieldnames or [])}

    # Auto-detect column headers if not explicitly specified
    date_col = column_mapping.get('date') or next((f for f in fieldnames if 'date' in f), None)
    challan_col = column_mapping.get('challan_no') or next((f for f in fieldnames if any(k in f for k in ['challan', 'ref', 'narration', 'desc'])), None)
    amount_col = column_mapping.get('amount') or next((f for f in fieldnames if any(k in f for k in ['credit', 'deposit', 'amount', 'paid'])), None)
    ref_col = column_mapping.get('reference') or next((f for f in fieldnames if any(k in f for k in ['slip', 'tran', 'scroll', 'ref'])), None)

    total_lines = 0
    matched_lines = 0
    unmatched_lines = 0

    lines_to_create = []

    with transaction.atomic():
        for row_idx, raw_row in enumerate(reader, start=1):
            total_lines += 1
            # Normalize row keys
            row = {k.strip().lower(): v.strip() for k, v in raw_row.items() if k}

            # Extract date
            tx_date = None
            if date_col and row.get(date_col):
                date_val = row.get(date_col)
                for fmt in ['%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%m/%d/%Y', '%d-%b-%Y']:
                    try:
                        tx_date = datetime.strptime(date_val, fmt).date()
                        break
                    except ValueError:
                        pass
            if not tx_date:
                tx_date = timezone.now().date()

            # Extract amount
            amt_str = row.get(amount_col, '0') if amount_col else '0'
            amount = parse_amount(amt_str)

            # Extract challan number
            raw_challan = row.get(challan_col, '') if challan_col else ''
            challan_no = extract_challan_number(raw_challan) or raw_challan.strip().upper()

            ref_no = row.get(ref_col, '') if ref_col else f"BANK-CSV-{row_idx}"
            raw_summary = " | ".join([f"{k}:{v}" for k, v in row.items()])

            # Find matching Challan
            matched_challan = None
            matched_payment = None
            match_status = 'CHALLAN_NOT_FOUND'
            notes = ''

            if challan_no:
                matched_challan = Challan.objects.filter(challan_no=challan_no).first()

            if not matched_challan:
                # Try finding by student roll number in narration
                match_roll = re.search(r'([A-Z]{3,4}-\d{2}-\d{3})', raw_summary, re.IGNORECASE)
                if match_roll:
                    roll = match_roll.group(1).upper()
                    matched_challan = Challan.objects.filter(student__roll_no=roll, status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE']).first()
                    if matched_challan:
                        challan_no = matched_challan.challan_no

            if not matched_challan:
                match_status = 'CHALLAN_NOT_FOUND'
                notes = f"Could not locate Challan '{challan_no}' in system."
                unmatched_lines += 1
            elif matched_challan.status == 'PAID':
                match_status = 'ALREADY_PAID'
                notes = f"Challan {challan_no} is already marked as fully paid."
                unmatched_lines += 1
            elif amount <= Decimal('0.00'):
                match_status = 'AMOUNT_MISMATCH'
                notes = "Deposit amount is zero or negative."
                unmatched_lines += 1
            elif amount != matched_challan.balance_due and amount != matched_challan.total_payable:
                match_status = 'AMOUNT_MISMATCH'
                notes = f"Bank amount (Rs. {amount:,.2f}) does not match challan due (Rs. {matched_challan.balance_due:,.2f})."
                unmatched_lines += 1
            else:
                # Exact match!
                match_status = 'EXACT_MATCH'
                notes = "Exact match verified."
                if auto_pay:
                    try:
                        payment = record_payment_safe(
                            challan_id=matched_challan.id,
                            amount=amount,
                            payment_date=tx_date,
                            payment_method='BANK',
                            reference_no=f"Bank Stmt: {statement_import.bank_name} Ref:{ref_no}",
                            user=statement_import.imported_by
                        )
                        matched_payment = payment
                        matched_lines += 1
                    except Exception as e:
                        match_status = 'AMOUNT_MISMATCH'
                        notes = f"Failed to record auto-payment: {str(e)}"
                        unmatched_lines += 1
                else:
                    matched_lines += 1

            line_obj = BankStatementLine(
                statement=statement_import,
                line_number=row_idx,
                transaction_date=tx_date,
                challan_no_extracted=challan_no,
                amount=amount,
                bank_reference=ref_no,
                raw_data=raw_summary,
                match_status=match_status,
                matched_challan=matched_challan,
                matched_payment=matched_payment,
                notes=notes
            )
            lines_to_create.append(line_obj)

        BankStatementLine.objects.bulk_create(lines_to_create)

        statement_import.total_lines = total_lines
        statement_import.matched_lines = matched_lines
        statement_import.unmatched_lines = unmatched_lines
        statement_import.save()

    return {
        'total_lines': total_lines,
        'matched_lines': matched_lines,
        'unmatched_lines': unmatched_lines,
    }
