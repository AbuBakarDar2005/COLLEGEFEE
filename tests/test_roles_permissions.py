"""
Unit and integration tests for role-based access control (RBAC).
Verifies that Principal, Accountant, Clerk, and Student permissions
are strictly enforced on every view in accordance with system specifications.
"""
from django.test import TestCase, Client
from django.contrib.auth.models import User, Group
from django.urls import reverse
from core.models import Program, Term, Student
from fees.models import Challan, Payment
from core.permissions import ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT


class RolePermissionsTestCase(TestCase):
    def setUp(self):
        # Create groups
        self.group_principal, _ = Group.objects.get_or_create(name=ROLE_PRINCIPAL)
        self.group_accountant, _ = Group.objects.get_or_create(name=ROLE_ACCOUNTANT)
        self.group_clerk, _ = Group.objects.get_or_create(name=ROLE_CLERK)
        self.group_student, _ = Group.objects.get_or_create(name=ROLE_STUDENT)

        # Users
        self.principal_user = User.objects.create_user(username='test_principal', password='Password1234!')
        self.principal_user.groups.add(self.group_principal)

        self.accountant_user = User.objects.create_user(username='test_accountant', password='Password1234!')
        self.accountant_user.groups.add(self.group_accountant)

        self.clerk_user = User.objects.create_user(username='test_clerk', password='Password1234!')
        self.clerk_user.groups.add(self.group_clerk)

        self.student_user_1 = User.objects.create_user(username='BSCS-26-001', password='Password1234!')
        self.student_user_1.groups.add(self.group_student)

        self.student_user_2 = User.objects.create_user(username='BSCS-26-002', password='Password1234!')
        self.student_user_2.groups.add(self.group_student)

        # Program and Term
        self.program = Program.objects.create(name='BS Computer Science', code='BSCS')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)

        # Students
        self.student_1 = Student.objects.create(
            roll_no='BSCS-26-001', name='Student One', father_name='Father One',
            cnic='35202-1111111-1', phone='0300-1111111', guardian_phone='0321-1111111',
            program=self.program, semester=1, user=self.student_user_1
        )
        self.student_2 = Student.objects.create(
            roll_no='BSCS-26-002', name='Student Two', father_name='Father Two',
            cnic='35202-2222222-2', phone='0300-2222222', guardian_phone='0321-2222222',
            program=self.program, semester=1, user=self.student_user_2
        )

        self.challan_1 = Challan.objects.create(
            challan_no='CH-TEST-0001', student=self.student_1, term=self.term,
            due_date='2026-12-31', total_payable=15000, subtotal=15000
        )

        self.payment_1 = Payment.objects.create(
            receipt_no='REC-TEST-0001', challan=self.challan_1, amount=15000,
            payment_date='2026-09-01', payment_method='BANK', received_by=self.clerk_user
        )

    def test_unauthenticated_user_redirected_to_login(self):
        client = Client()
        response = client.get(reverse('fees:dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    def test_principal_can_access_audit_log(self):
        client = Client()
        client.force_login(self.principal_user)
        response = client.get(reverse('core:audit_log'))
        self.assertEqual(response.status_code, 200)

    def test_accountant_cannot_access_audit_log(self):
        client = Client()
        client.force_login(self.accountant_user)
        response = client.get(reverse('core:audit_log'))
        self.assertEqual(response.status_code, 403)

    def test_clerk_cannot_access_audit_log(self):
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get(reverse('core:audit_log'))
        self.assertEqual(response.status_code, 403)

    def test_accountant_can_access_fee_structure(self):
        client = Client()
        client.force_login(self.accountant_user)
        response = client.get(reverse('fees:fee_structure_list'))
        self.assertEqual(response.status_code, 200)

    def test_clerk_cannot_access_fee_structure(self):
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get(reverse('fees:fee_structure_list'))
        self.assertEqual(response.status_code, 403)

    def test_accountant_can_access_payment_reversal(self):
        client = Client()
        client.force_login(self.accountant_user)
        response = client.get(reverse('fees:payment_reverse', kwargs={'pk': self.payment_1.pk}))
        self.assertEqual(response.status_code, 200)

    def test_clerk_cannot_access_payment_reversal(self):
        client = Client()
        client.force_login(self.clerk_user)
        response = client.get(reverse('fees:payment_reverse', kwargs={'pk': self.payment_1.pk}))
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_staff_dashboard(self):
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_student_can_access_own_portal(self):
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:student_portal'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BSCS-26-001')
        self.assertNotContains(response, 'BSCS-26-002')

    def test_student_cannot_view_another_student_receipt(self):
        ch2 = Challan.objects.create(
            challan_no='CH-TEST-0002', student=self.student_2, term=self.term,
            due_date='2026-12-31', total_payable=15000, subtotal=15000
        )
        p2 = Payment.objects.create(
            receipt_no='REC-TEST-0002', challan=ch2, amount=15000,
            payment_date='2026-09-01', payment_method='BANK', received_by=self.clerk_user
        )

        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:payment_receipt_pdf', kwargs={'pk': p2.pk}))
        self.assertEqual(response.status_code, 404)

    def test_student_can_download_own_challan_pdf(self):
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:challan_pdf', kwargs={'pk': self.challan_1.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['content-type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_student_cannot_download_another_student_challan_pdf(self):
        ch2 = Challan.objects.create(
            challan_no='CH-TEST-0002B', student=self.student_2, term=self.term,
            due_date='2026-12-31', total_payable=15000, subtotal=15000
        )
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:challan_pdf', kwargs={'pk': ch2.pk}))
        self.assertEqual(response.status_code, 403)

    def test_student_can_download_own_statement_pdf(self):
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:student_statement_pdf'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['content-type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertIn('Statement_BSCS-26-001.pdf', response.get('Content-Disposition', ''))

    def test_student_portal_displays_previous_records(self):
        past_term = Term.objects.create(name='Spring 2026', start_date='2026-02-01', end_date='2026-06-30', is_current=False)
        past_challan = Challan.objects.create(
            challan_no='CH-SPRING-0001', student=self.student_1, term=past_term,
            due_date='2026-03-15', total_payable=15000, subtotal=15000, paid_amount=15000, status='PAID'
        )
        client = Client()
        client.force_login(self.student_user_1)
        response = client.get(reverse('fees:student_portal'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CH-SPRING-0001')
        self.assertContains(response, 'Spring 2026')
        self.assertContains(response, 'Previous Challans Archive')

