"""
Tests for bank statement CSV parsing and automated reconciliation.
"""
from decimal import Decimal
from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import Program, Term, Student
from fees.models import Challan, BankStatementImport, BankStatementLine
from fees.reconciliation import reconcile_bank_statement


class BankReconciliationTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='acc_bank', password='Password1234!')
        self.program = Program.objects.create(name='BS Mathematics', code='BSMATH')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.student = Student.objects.create(
            roll_no='BSMATH-26-001', name='Zubair', father_name='Father',
            cnic='35202-5555555-5', phone='0300-5555555', guardian_phone='0321-5555555',
            program=self.program, semester=1
        )
        self.challan_1 = Challan.objects.create(
            challan_no='CH-2026F-BSMATH1-0001', student=self.student, term=self.term,
            due_date=timezone.now().date(), subtotal=Decimal('15000.00'),
            total_payable=Decimal('15000.00'), paid_amount=Decimal('0.00'), status='UNPAID'
        )

    def test_exact_match_auto_reconciles_and_creates_payment(self):
        csv_content = (
            "Date,Narration,Amount,SlipNo\n"
            "2026-09-10,Fee Deposit CH-2026F-BSMATH1-0001,15000,NBP-998811\n"
            "2026-09-10,Unknown Deposit CH-INVALID-9999,5000,NBP-998812\n"
            "2026-09-10,Fee Deposit CH-2026F-BSMATH1-0001,10000,NBP-998813\n"
        )
        stmt = BankStatementImport.objects.create(
            bank_name='National Bank of Pakistan',
            imported_by=self.user
        )

        res = reconcile_bank_statement(stmt, csv_content, auto_pay=True)
        self.assertEqual(res['total_lines'], 3)
        self.assertEqual(res['matched_lines'], 1)
        self.assertEqual(res['unmatched_lines'], 2)

        # Verify challan 1 is paid
        self.challan_1.refresh_from_db()
        self.assertEqual(self.challan_1.status, 'PAID')
        self.assertEqual(self.challan_1.paid_amount, Decimal('15000.00'))

        # Check line statuses
        lines = list(stmt.lines.order_to_list if hasattr(stmt.lines, 'order_to_list') else stmt.lines.all())
        self.assertEqual(lines[0].match_status, 'EXACT_MATCH')
        self.assertEqual(lines[1].match_status, 'CHALLAN_NOT_FOUND')
        # Line 3 is now already paid because Line 1 paid it
        self.assertEqual(lines[2].match_status, 'ALREADY_PAID')
