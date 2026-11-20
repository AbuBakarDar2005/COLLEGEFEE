"""
Tests for single and bulk challan generation, fee freezing, concessions, and scale performance.
"""
import time
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from django.db import IntegrityError
from core.models import Program, Term, Student
from fees.models import FeeHead, FeeStructure, Concession, Challan
from fees.services import create_single_challan, bulk_generate_challans


class ChallanGenerationTestCase(TestCase):
    def setUp(self):
        self.program = Program.objects.create(name='BS Physics', code='BSPHY')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.due_date = timezone.now().date() + timezone.timedelta(days=15)

        # Heads
        self.tuition = FeeHead.objects.create(name='Tuition Fee', code='TUITION')
        self.lab = FeeHead.objects.create(name='Lab Fee', code='LAB')

        # Structure
        FeeStructure.objects.create(program=self.program, semester=1, fee_head=self.tuition, amount=Decimal('15000.00'))
        FeeStructure.objects.create(program=self.program, semester=1, fee_head=self.lab, amount=Decimal('5000.00'))

        # Student
        self.student = Student.objects.create(
            roll_no='BSPHY-26-001', name='Farhan Ali', father_name='Ali',
            cnic='35202-3333333-3', phone='0300-3333333', guardian_phone='0321-3333333',
            program=self.program, semester=1
        )

    def test_single_challan_freezes_items(self):
        challan = create_single_challan(self.student, self.term, self.due_date)
        self.assertEqual(challan.subtotal, Decimal('20000.00'))
        self.assertEqual(challan.total_payable, Decimal('20000.00'))
        self.assertEqual(challan.items.count(), 2)

        # Now change fee structure to higher rate
        rule = FeeStructure.objects.get(program=self.program, semester=1, fee_head=self.tuition)
        rule.amount = Decimal('25000.00')
        rule.save()

        # Issued challan must retain historical frozen fee
        challan.refresh_from_db()
        self.assertEqual(challan.subtotal, Decimal('20000.00'))
        self.assertEqual(challan.total_payable, Decimal('20000.00'))

    def test_approved_concession_automatically_applied(self):
        # Create approved 50% concession
        Concession.objects.create(
            student=self.student,
            concession_type='ZAKAT',
            discount_type='PERCENTAGE',
            discount_value=Decimal('50.00'),
            valid_term=self.term,
            status='APPROVED'
        )
        challan = create_single_challan(self.student, self.term, self.due_date)
        self.assertEqual(challan.subtotal, Decimal('20000.00'))
        self.assertEqual(challan.concession_amount, Decimal('10000.00'))
        self.assertEqual(challan.total_payable, Decimal('10000.00'))

    def test_duplicate_live_challan_prevented(self):
        create_single_challan(self.student, self.term, self.due_date)
        with self.assertRaises(Exception):
            create_single_challan(self.student, self.term, self.due_date)

    def test_bulk_generation_scale_100_students(self):
        # Create 100 students
        new_students = []
        for i in range(1, 101):
            new_students.append(Student(
                roll_no=f"BSPHY-26-BULK-{i:03d}",
                name=f"Bulk Student {i}",
                father_name="Father",
                cnic=f"35202-{2000000 + i:07d}-1",
                phone="0300-0000000",
                guardian_phone="0321-0000000",
                program=self.program,
                semester=1,
                is_active=True
            ))
        Student.objects.bulk_create(new_students)

        # Measure bulk generation time
        start_time = time.time()
        result = bulk_generate_challans(self.program, 1, self.term, self.due_date)
        duration = time.time() - start_time

        # 100 students + existing 1 student = 101 created
        self.assertGreaterEqual(result['created_count'], 100)
        self.assertLess(duration, 5.0, "Bulk generation of 100+ students must finish within seconds!")

        # Running again must skip all 101 students
        result_again = bulk_generate_challans(self.program, 1, self.term, self.due_date)
        self.assertEqual(result_again['created_count'], 0)
        self.assertGreaterEqual(result_again['skipped_count'], 100)


class SemesterFilterTestCase(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User, Group
        from core.permissions import ROLE_CLERK
        self.clerk_group, _ = Group.objects.get_or_create(name=ROLE_CLERK)
        self.clerk_user = User.objects.create_user(username='filter_clerk', password='Password1234!')
        self.clerk_user.groups.add(self.clerk_group)

        self.program = Program.objects.create(name='BS Mathematics', code='BSMATH')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.due_past = timezone.now().date() - timezone.timedelta(days=10)

        # Sem 1 student & overdue challan
        self.student_sem1 = Student.objects.create(
            roll_no='BSMATH-26-S1-01', name='Sem One Student', father_name='Father',
            cnic='35202-3333333-1', phone='0300-3333333', guardian_phone='0321-3333333',
            program=self.program, semester=1, is_active=True
        )
        self.challan_sem1 = Challan.objects.create(
            challan_no='CH-SEM1-001', student=self.student_sem1, term=self.term,
            due_date=self.due_past, total_payable=Decimal('15000.00'), subtotal=Decimal('15000.00'),
            paid_amount=Decimal('0.00'), status='OVERDUE'
        )

        # Sem 2 student & overdue challan
        self.student_sem2 = Student.objects.create(
            roll_no='BSMATH-26-S2-01', name='Sem Two Student', father_name='Father',
            cnic='35202-4444444-1', phone='0300-4444444', guardian_phone='0321-4444444',
            program=self.program, semester=2, is_active=True
        )
        self.challan_sem2 = Challan.objects.create(
            challan_no='CH-SEM2-001', student=self.student_sem2, term=self.term,
            due_date=self.due_past, total_payable=Decimal('15000.00'), subtotal=Decimal('15000.00'),
            paid_amount=Decimal('0.00'), status='OVERDUE'
        )

    def test_defaulters_semester_filter(self):
        from fees.reports import get_defaulters_data
        data_sem2 = get_defaulters_data(semester='2')
        self.assertEqual(data_sem2['count'], 1)
        self.assertEqual(data_sem2['challans'][0].student.semester, 2)
        self.assertEqual(data_sem2['challans'][0].student.roll_no, 'BSMATH-26-S2-01')

        from django.test import Client
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get('/fees/defaulters/?semester=2')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BSMATH-26-S2-01')
        self.assertNotContains(response, 'BSMATH-26-S1-01')

    def test_challans_semester_filter(self):
        from django.test import Client
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get('/fees/challans/?semester=2')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CH-SEM2-001')
        self.assertNotContains(response, 'CH-SEM1-001')

    def test_students_semester_filter(self):
        from django.test import Client
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get('/students/?semester=2')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BSMATH-26-S2-01')
        self.assertNotContains(response, 'BSMATH-26-S1-01')

