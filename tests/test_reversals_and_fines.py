"""
Tests for Payment Reversal by Accountant, Late Fines, and Principal Fine Waivers.
"""
from decimal import Decimal
from datetime import date, timedelta
from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import Program, Term, Student, AuditLog
from fees.models import Challan, Payment, FineRule, FineWaiver
from fees.services import record_payment_safe, reverse_payment_safe, apply_daily_late_fines, waive_fine_safe


class ReversalsAndFinesTestCase(TestCase):
    def setUp(self):
        self.accountant = User.objects.create_user(username='acc_test', password='Password1234!')
        self.principal = User.objects.create_user(username='princ_test', password='Password1234!')
        self.program = Program.objects.create(name='BS English', code='BSENG')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.student = Student.objects.create(
            roll_no='BSENG-26-001', name='Kamran Khan', father_name='Khan',
            cnic='35202-4444444-4', phone='0300-4444444', guardian_phone='0321-4444444',
            program=self.program, semester=1
        )
        self.challan = Challan.objects.create(
            challan_no='CH-REV-001', student=self.student, term=self.term,
            due_date=timezone.now().date(), subtotal=Decimal('15000.00'),
            total_payable=Decimal('15000.00'), paid_amount=Decimal('0.00'), status='UNPAID'
        )

    def test_payment_reversal_restores_balance_and_status(self):
        payment = record_payment_safe(
            challan_id=self.challan.id,
            amount=Decimal('15000.00'),
            payment_date=timezone.now().date(),
            payment_method='BANK',
            reference_no='NBP-999',
            user=self.accountant
        )
        self.challan.refresh_from_db()
        self.assertEqual(self.challan.status, 'PAID')

        # Reverse payment
        reason = "Cheque dishonored by clearing house."
        reverse_payment_safe(payment.id, reason, self.accountant)

        payment.refresh_from_db()
        self.assertTrue(payment.is_reversed)
        self.assertEqual(payment.reversal_reason, reason)
        self.assertEqual(payment.reversed_by, self.accountant)

        self.challan.refresh_from_db()
        self.assertEqual(self.challan.status, 'UNPAID')
        self.assertEqual(self.challan.paid_amount, Decimal('0.00'))
        self.assertEqual(self.challan.balance_due, Decimal('15000.00'))

    def test_late_fine_calculation_and_principal_waiver(self):
        # Configure fine rule: Rs. 50/day, grace period 2 days
        FineRule.objects.create(rule_type='PER_DAY', amount=Decimal('50.00'), grace_period_days=2, is_active=True)

        # Make challan overdue by 7 days (7 - 2 = 5 chargeable days * 50 = Rs. 250)
        self.challan.due_date = timezone.now().date() - timedelta(days=7)
        self.challan.save()

        apply_daily_late_fines()

        self.challan.refresh_from_db()
        self.assertEqual(self.challan.fine_amount, Decimal('250.00'))
        self.assertEqual(self.challan.total_payable, Decimal('15250.00'))
        self.assertEqual(self.challan.status, 'OVERDUE')

        # Principal waives Rs. 200 of the late fine
        waive_fine_safe(self.challan.id, Decimal('200.00'), "Medical grounds verified by Principal", self.principal)

        self.challan.refresh_from_db()
        self.assertEqual(self.challan.fine_amount, Decimal('50.00'))
        self.assertEqual(self.challan.total_payable, Decimal('15050.00'))
        self.assertEqual(self.challan.fine_waivers.count(), 1)
