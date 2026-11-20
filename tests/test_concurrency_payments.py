"""
Tests for concurrent payment safety, overpayment prevention, and payment immutability.
"""
from decimal import Decimal
from django.test import TestCase
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone
from core.models import Program, Term, Student
from fees.models import Challan, Payment
from fees.services import record_payment_safe


class PaymentConcurrencyTestCase(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_user(username='staff_test', password='Password1234!')
        self.program = Program.objects.create(name='BS Computer Science', code='BSCS')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.student = Student.objects.create(
            roll_no='BSCS-26-999', name='Test Student', father_name='Father',
            cnic='35202-9999999-9', phone='0300-9999999', guardian_phone='0321-9999999',
            program=self.program, semester=1
        )
        self.challan = Challan.objects.create(
            challan_no='CH-CONC-001', student=self.student, term=self.term,
            due_date=timezone.now().date(), subtotal=Decimal('20000.00'),
            total_payable=Decimal('20000.00'), paid_amount=Decimal('0.00'), status='UNPAID'
        )

    def test_partial_payment_updates_status(self):
        payment = record_payment_safe(
            challan_id=self.challan.id,
            amount=Decimal('8000.00'),
            payment_date=timezone.now().date(),
            payment_method='CASH',
            reference_no='RCP-01',
            user=self.staff_user
        )
        self.challan.refresh_from_db()
        self.assertEqual(self.challan.paid_amount, Decimal('8000.00'))
        self.assertEqual(self.challan.balance_due, Decimal('12000.00'))
        self.assertEqual(self.challan.status, 'PARTIALLY_PAID')

    def test_overpayment_is_blocked(self):
        # Attempt to pay more than balance due
        with self.assertRaises(ValidationError) as ctx:
            record_payment_safe(
                challan_id=self.challan.id,
                amount=Decimal('25000.00'),  # Exceeds 20,000
                payment_date=timezone.now().date(),
                payment_method='BANK',
                reference_no='RCP-EXCEED',
                user=self.staff_user
            )
        self.assertIn("exceeds the outstanding balance", str(ctx.exception))
        self.challan.refresh_from_db()
        self.assertEqual(self.challan.paid_amount, Decimal('0.00'))
        self.assertEqual(self.challan.status, 'UNPAID')

    def test_second_concurrent_payment_cannot_overpay(self):
        # First clerk records 15,000
        record_payment_safe(
            challan_id=self.challan.id,
            amount=Decimal('15000.00'),
            payment_date=timezone.now().date(),
            payment_method='BANK',
            reference_no='SLIP-1',
            user=self.staff_user
        )
        self.challan.refresh_from_db()
        self.assertEqual(self.challan.balance_due, Decimal('5000.00'))

        # Second clerk attempts to enter another 10,000 (total would be 25,000)
        with self.assertRaises(ValidationError):
            record_payment_safe(
                challan_id=self.challan.id,
                amount=Decimal('10000.00'),
                payment_date=timezone.now().date(),
                payment_method='CASH',
                reference_no='SLIP-2',
                user=self.staff_user
            )

        # But exact 5,000 is allowed and completes the challan
        record_payment_safe(
            challan_id=self.challan.id,
            amount=Decimal('5000.00'),
            payment_date=timezone.now().date(),
            payment_method='CASH',
            reference_no='SLIP-3',
            user=self.staff_user
        )
        self.challan.refresh_from_db()
        self.assertEqual(self.challan.paid_amount, Decimal('20000.00'))
        self.assertEqual(self.challan.balance_due, Decimal('0.00'))
        self.assertEqual(self.challan.status, 'PAID')

    def test_payment_deletion_is_prohibited(self):
        payment = record_payment_safe(
            challan_id=self.challan.id,
            amount=Decimal('5000.00'),
            payment_date=timezone.now().date(),
            payment_method='BANK',
            reference_no='TEST-DEL',
            user=self.staff_user
        )
        # Attempting hard delete must raise ValidationError
        with self.assertRaises(ValidationError):
            payment.delete()
