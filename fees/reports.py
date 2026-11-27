"""
Financial Reports engine for Govt. Islamia Graduate College Fee System.
Provides calculations and exports to both Excel (.xlsx via openpyxl) and PDF for:
1. Daily Collection
2. Monthly Collection
3. Program & Semester-wise Collection
4. Head-wise Fee Income
5. Concession & Scholarship Report
6. Defaulters & Outstanding Dues Report
7. Day-End Cash & Bank Closing Report
"""
import io
from decimal import Decimal
from datetime import datetime
from django.utils import timezone
from django.db.models import Sum, Count, Q
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from fees.models import Payment, Challan, ChallanItem, Concession, FeeHead
from core.models import Program, Term, Student
from fees.pdf import generate_report_pdf


def get_styled_workbook(title, subtitle, headers, data_rows, totals_row=None):
    """
    Creates an openpyxl Workbook styled with College branding, bold headers,
    accounting borders, and auto-fitted columns.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.views.sheetView[0].showGridLines = True

    # Palette
    NAVY = "002B49"
    HEADER_FILL = "004080"
    ALT_FILL = "F4F7F9"
    TOTAL_FILL = "EAECEE"

    # Title Block
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title_cell = ws.cell(row=1, column=1, value="GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE")
    title_cell.font = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    sub_cell = ws.cell(row=2, column=1, value=f"{title} | {subtitle}")
    sub_cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    sub_cell.fill = PatternFill(start_color="005A9C", end_color="005A9C", fill_type="solid")
    sub_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20

    ws.append([])  # Blank row 3

    # Table Header Row (Row 4)
    ws.row_dimensions[4].height = 24
    thin_border = Border(
        left=Side(style='thin', color='D0D0D0'),
        right=Side(style='thin', color='D0D0D0'),
        top=Side(style='thin', color='D0D0D0'),
        bottom=Side(style='thin', color='D0D0D0')
    )

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=header)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color=HEADER_FILL, end_color=HEADER_FILL, fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border

    # Data Rows
    current_row = 5
    for r_idx, row in enumerate(data_rows):
        ws.row_dimensions[current_row].height = 19
        fill_color = ALT_FILL if r_idx % 2 == 1 else "FFFFFF"
        for col_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=current_row, column=col_idx, value=val)
            cell.font = Font(name="Calibri", size=9.5)
            cell.border = thin_border
            cell.fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type="solid")

            # Format numbers as currency if float/Decimal
            if isinstance(val, (int, float, Decimal)):
                cell.number_format = '#,##0.00'
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
        current_row += 1

    # Totals Row
    if totals_row:
        ws.row_dimensions[current_row].height = 22
        for col_idx, val in enumerate(totals_row, start=1):
            cell = ws.cell(row=current_row, column=col_idx, value=val)
            cell.font = Font(name="Calibri", size=10, bold=True, color=NAVY)
            cell.fill = PatternFill(start_color=TOTAL_FILL, end_color=TOTAL_FILL, fill_type="solid")
            cell.border = Border(
                top=Side(style='thin', color='000000'),
                bottom=Side(style='double', color='000000'),
                left=Side(style='thin', color='D0D0D0'),
                right=Side(style='thin', color='D0D0D0')
            )
            if isinstance(val, (int, float, Decimal)):
                cell.number_format = '#,##0.00'
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-adjust column widths
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or '')
            if cell.row > 2 and len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ==============================================================================
# REPORT 1: DAILY COLLECTION REPORT
# ==============================================================================

def get_daily_collection_data(report_date=None, payment_method=None):
    if not report_date:
        report_date = timezone.now().date()
    elif isinstance(report_date, str):
        report_date = datetime.strptime(report_date, '%Y-%m-%d').date()

    payments = Payment.objects.filter(payment_date=report_date).select_related(
        'challan__student__program', 'received_by'
    ).order_by('created_at')

    if payment_method:
        payments = payments.filter(payment_method=payment_method)

    valid_payments = [p for p in payments if not p.is_reversed]
    reversed_payments = [p for p in payments if p.is_reversed]

    total_gross = sum((p.amount for p in payments), Decimal('0.00'))
    total_reversed = sum((p.amount for p in reversed_payments), Decimal('0.00'))
    total_net = sum((p.amount for p in valid_payments), Decimal('0.00'))

    cash_net = sum((p.amount for p in valid_payments if p.payment_method == 'CASH'), Decimal('0.00'))
    bank_net = sum((p.amount for p in valid_payments if p.payment_method == 'BANK'), Decimal('0.00'))
    online_net = sum((p.amount for p in valid_payments if p.payment_method == 'ONLINE'), Decimal('0.00'))

    headers = [
        "Receipt No", "Challan No", "Roll No", "Student Name", "Program",
        "Mode", "Bank Ref", "Amount (PKR)", "Received By", "Status"
    ]
    rows = []
    for p in payments:
        ch = p.challan
        st = ch.student
        status_label = "REVERSED" if p.is_reversed else "Valid"
        rows.append([
            p.receipt_no,
            ch.challan_no,
            st.roll_no,
            st.name,
            f"{st.program.code}-S{st.semester}",
            p.get_payment_method_display(),
            p.reference_no or "-",
            float(p.amount),
            p.received_by.username,
            status_label
        ])

    totals_row = [
        "TOTAL (Net Valid)", "", "", "", "",
        f"Cash: {cash_net:,.0f} | Bank: {bank_net:,.0f} | Online: {online_net:,.0f}",
        "", float(total_net), "", f"{len(valid_payments)} valid txs"
    ]

    return {
        'date': report_date,
        'payments': payments,
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
        'total_gross': total_gross,
        'total_reversed': total_reversed,
        'total_net': total_net,
        'cash_net': cash_net,
        'bank_net': bank_net,
        'online_net': online_net,
    }


# ==============================================================================
# REPORT 2: MONTHLY COLLECTION REPORT
# ==============================================================================

def get_monthly_collection_data(year=None, month=None):
    now = timezone.now()
    year = int(year or now.year)
    month = int(month or now.month)

    payments = Payment.objects.filter(
        payment_date__year=year,
        payment_date__month=month,
        is_reversed=False
    ).select_related('challan__student__program')

    # Group by day
    from collections import defaultdict
    daily_groups = defaultdict(lambda: {'count': 0, 'cash': Decimal('0'), 'bank': Decimal('0'), 'online': Decimal('0'), 'total': Decimal('0')})

    for p in payments:
        d = p.payment_date.day
        daily_groups[d]['count'] += 1
        daily_groups[d]['total'] += p.amount
        if p.payment_method == 'CASH':
            daily_groups[d]['cash'] += p.amount
        elif p.payment_method == 'BANK':
            daily_groups[d]['bank'] += p.amount
        else:
            daily_groups[d]['online'] += p.amount

    headers = ["Date", "Day", "Transactions", "Cash (PKR)", "Bank (PKR)", "Online (PKR)", "Total Collection (PKR)"]
    rows = []

    import calendar
    days_in_month = calendar.monthrange(year, month)[1]

    tot_tx = 0
    tot_cash = Decimal('0')
    tot_bank = Decimal('0')
    tot_online = Decimal('0')
    tot_overall = Decimal('0')

    for day in range(1, days_in_month + 1):
        dt = datetime(year, month, day).date()
        stats = daily_groups[day]
        if stats['count'] > 0:
            rows.append([
                dt.strftime('%d-%b-%Y'),
                dt.strftime('%A'),
                stats['count'],
                float(stats['cash']),
                float(stats['bank']),
                float(stats['online']),
                float(stats['total'])
            ])
            tot_tx += stats['count']
            tot_cash += stats['cash']
            tot_bank += stats['bank']
            tot_online += stats['online']
            tot_overall += stats['total']

    totals_row = [
        "MONTHLY TOTAL", "", tot_tx,
        float(tot_cash), float(tot_bank), float(tot_online), float(tot_overall)
    ]

    return {
        'year': year,
        'month': month,
        'month_name': datetime(year, month, 1).strftime('%B %Y'),
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
        'total_amount': tot_overall,
        'tot_cash': tot_cash,
        'tot_bank': tot_bank,
        'tot_online': tot_online,
        'total_transactions': tot_tx,
    }


# ==============================================================================
# REPORT 3: PROGRAM-WISE & SEMESTER-WISE COLLECTION
# ==============================================================================

def get_program_semester_collection_data(term_id=None, program_id=None, semester=None):
    current_term = Term.objects.filter(is_current=True).first()
    if term_id:
        term = Term.objects.filter(id=term_id).first() or current_term
    else:
        term = current_term

    challans = Challan.objects.filter(status__in=['PAID', 'PARTIALLY_PAID', 'UNPAID', 'OVERDUE'])
    if term:
        challans = challans.filter(term=term)
    if program_id:
        challans = challans.filter(student__program_id=program_id)
    if semester:
        challans = challans.filter(student__semester=semester)

    programs = Program.objects.all().order_by('name')
    if program_id:
        programs = programs.filter(id=program_id)

    headers = ["Program", "Semester", "Total Challans", "Total Billed (PKR)", "Collected (PKR)", "Pending Dues (PKR)", "Recovery %"]
    rows = []

    overall_billed = Decimal('0')
    overall_paid = Decimal('0')
    overall_balance = Decimal('0')

    sem_range = [int(semester)] if semester else range(1, 9)

    for prog in programs:
        for sem in sem_range:
            sem_challans = challans.filter(student__program=prog, student__semester=sem)
            count = sem_challans.count()
            if count == 0:
                continue

            billed = sum((c.total_payable for c in sem_challans), Decimal('0'))
            paid = sum((c.paid_amount for c in sem_challans), Decimal('0'))
            balance = sum((c.balance_due for c in sem_challans), Decimal('0'))
            recovery_pct = (paid / billed * 100) if billed > 0 else Decimal('0')

            rows.append([
                prog.name,
                f"Semester {sem}",
                count,
                float(billed),
                float(paid),
                float(balance),
                f"{recovery_pct:.1f}%"
            ])

            overall_billed += billed
            overall_paid += paid
            overall_balance += balance

    overall_recovery = (overall_paid / overall_billed * 100) if overall_billed > 0 else Decimal('0')
    totals_row = [
        "TOTAL", "All Semesters", len(rows),
        float(overall_billed), float(overall_paid), float(overall_balance), f"{overall_recovery:.1f}%"
    ]

    return {
        'term': term,
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
        'overall_billed': overall_billed,
        'overall_paid': overall_paid,
        'overall_balance': overall_balance,
        'overall_recovery': overall_recovery,
    }


# ==============================================================================
# REPORT 4: HEAD-WISE INCOME REPORT
# ==============================================================================

def get_headwise_income_data(term_id=None):
    term = Term.objects.filter(id=term_id).first() if term_id else Term.objects.filter(is_current=True).first()

    items = ChallanItem.objects.select_related('fee_head', 'challan')
    if term:
        items = items.filter(challan__term=term)

    heads = FeeHead.objects.all().order_by('name')
    headers = ["Fee Head Code", "Fee Head Name", "Challans Billed", "Total Amount (PKR)", "% of Total"]
    rows = []

    grand_total = sum((item.amount for item in items), Decimal('0'))

    for head in heads:
        head_items = items.filter(fee_head=head)
        count = head_items.count()
        total_amt = sum((i.amount for i in head_items), Decimal('0'))
        pct = (total_amt / grand_total * 100) if grand_total > 0 else Decimal('0')

        if count > 0:
            rows.append([
                head.code,
                head.name,
                count,
                float(total_amt),
                f"{pct:.1f}%"
            ])

    totals_row = ["TOTAL", "All Heads", len(rows), float(grand_total), "100.0%"]

    return {
        'term': term,
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
        'grand_total': grand_total,
    }


# ==============================================================================
# REPORT 5: CONCESSION REPORT
# ==============================================================================

def get_concession_report_data(term_id=None, status_filter=None, program_id=None, semester=None):
    concessions = Concession.objects.select_related('student__program', 'valid_term', 'approved_by')
    if term_id:
        concessions = concessions.filter(valid_term_id=term_id)
    if status_filter:
        concessions = concessions.filter(status=status_filter)
    if program_id:
        concessions = concessions.filter(student__program_id=program_id)
    if semester:
        concessions = concessions.filter(student__semester=semester)

    headers = ["Roll No", "Student Name", "Program", "Semester", "Type", "Discount", "Term", "Status", "Approved By"]
    rows = []
    total_approved_amount = Decimal('0')

    for c in concessions:
        st = c.student
        val_str = f"{c.discount_value}%" if c.discount_type == 'PERCENTAGE' else f"Rs. {c.discount_value:,.2f}"
        rows.append([
            st.roll_no,
            st.name,
            st.program.code,
            f"Sem {st.semester}",
            c.get_concession_type_display(),
            val_str,
            c.valid_term.name,
            c.get_status_display(),
            c.approved_by.username if c.approved_by else "Pending"
        ])
        if c.status == 'APPROVED' and c.discount_type == 'FIXED_AMOUNT':
            total_approved_amount += c.discount_value

    totals_row = [
        "TOTAL CONCESSIONS", f"Count: {concessions.count()}", "", "", "",
        f"Fixed Sum: Rs. {total_approved_amount:,.2f}", "", "", ""
    ]

    return {
        'concessions': concessions,
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
    }


# ==============================================================================
# REPORT 6: DEFAULTERS REPORT
# ==============================================================================

def get_defaulters_data(program_id=None, semester=None, min_overdue_days=0):
    today = timezone.now().date()
    challans = Challan.objects.filter(
        status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE'],
        due_date__lt=today
    ).select_related('student__program', 'term').order_by('due_date')

    if program_id:
        challans = challans.filter(student__program_id=program_id)
    if semester:
        challans = challans.filter(student__semester=semester)

    min_days = int(min_overdue_days or 0)
    eligible = []
    for ch in challans:
        days = (today - ch.due_date).days
        if days >= min_days:
            eligible.append((ch, days))

    headers = [
        "Roll No", "Student Name", "Father Name", "Phone", "Guardian Phone",
        "Program", "Sem", "Challan No", "Due Date", "Days Overdue", "Balance Due (PKR)"
    ]
    rows = []
    total_defaulted = Decimal('0')

    for ch, days in eligible:
        st = ch.student
        bal = ch.balance_due
        total_defaulted += bal
        rows.append([
            st.roll_no,
            st.name,
            st.father_name,
            st.phone,
            st.guardian_phone,
            st.program.code,
            f"Semester {st.semester}",
            ch.challan_no,
            ch.due_date.strftime('%d-%b-%Y'),
            days,
            float(bal)
        ])

    totals_row = [
        "TOTAL DEFAULTERS", f"Students: {len(eligible)}", "", "", "",
        "", "", "", "", "", float(total_defaulted)
    ]

    return {
        'challans': [item[0] for item in eligible],
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
        'total_defaulted': total_defaulted,
        'count': len(eligible),
    }


# ==============================================================================
# REPORT 7: DAY-END CASH & BANK CLOSING REPORT
# ==============================================================================

def get_day_end_closing_data(closing_date=None):
    if not closing_date:
        closing_date = timezone.now().date()
    elif isinstance(closing_date, str):
        closing_date = datetime.strptime(closing_date, '%Y-%m-%d').date()

    payments = Payment.objects.filter(payment_date=closing_date).select_related('received_by', 'challan')
    valid = [p for p in payments if not p.is_reversed]
    reversed_p = [p for p in payments if p.is_reversed]

    # Mode breakdowns
    cash_payments = [p for p in valid if p.payment_method == 'CASH']
    bank_payments = [p for p in valid if p.payment_method == 'BANK']
    online_payments = [p for p in valid if p.payment_method == 'ONLINE']

    cash_total = sum((p.amount for p in cash_payments), Decimal('0'))
    bank_total = sum((p.amount for p in bank_payments), Decimal('0'))
    online_total = sum((p.amount for p in online_payments), Decimal('0'))
    grand_total = cash_total + bank_total + online_total

    # Staff drawer reconciliation
    staff_breakdown = {}
    for p in valid:
        staff_name = p.received_by.username
        if staff_name not in staff_breakdown:
            staff_breakdown[staff_name] = {'cash': Decimal('0'), 'bank': Decimal('0'), 'online': Decimal('0'), 'total': Decimal('0')}
        staff_breakdown[staff_name]['total'] += p.amount
        if p.payment_method == 'CASH':
            staff_breakdown[staff_name]['cash'] += p.amount
        elif p.payment_method == 'BANK':
            staff_breakdown[staff_name]['bank'] += p.amount
        else:
            staff_breakdown[staff_name]['online'] += p.amount

    headers = ["Payment Method / Staff", "Tx Count", "Total Amount (PKR)", "Notes / Drawer Status"]
    rows = [
        ["Physical Cash in Fee Counter Drawer", len(cash_payments), float(cash_total), "To be deposited into College Bank A/C"],
        ["Direct Bank Challan Deposits (NBP)", len(bank_payments), float(bank_total), "Verified via Bank Scrolls / Counterfoils"],
        ["Online / Raast / 1Link Transfers", len(online_payments), float(online_total), "Verified via Electronic Statement"],
    ]

    for staff, bkd in staff_breakdown.items():
        rows.append([f"  - Staff: {staff}", "", float(bkd['total']), f"Cash: Rs. {bkd['cash']:,.2f} | Bank: Rs. {bkd['bank']:,.2f}"])

    totals_row = ["NET DAY-END COLLECTION", len(valid), float(grand_total), "Reconciled & Closed"]

    return {
        'date': closing_date,
        'cash_total': cash_total,
        'bank_total': bank_total,
        'online_total': online_total,
        'grand_total': grand_total,
        'valid_count': len(valid),
        'reversed_count': len(reversed_p),
        'staff_breakdown': staff_breakdown,
        'headers': headers,
        'rows': rows,
        'totals_row': totals_row,
    }
