from datetime import date, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from core.models import Program, Term, Student
from fees.models import FeeHead, FeeStructure, Challan, ChallanItem
from core.permissions import ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK

User = get_user_model()


class PublicWebsiteAndFilterTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.program_cs = Program.objects.create(name="BS Computer Science", code="BSCS", duration_years=4)
        self.program_eng = Program.objects.create(name="BS English", code="BSENG", duration_years=4)
        self.term = Term.objects.create(
            name="Fall 2026",
            start_date=date(2026, 9, 1),
            end_date=date(2027, 1, 31),
            is_current=True
        )

        # Create students across different semesters
        self.user1 = User.objects.create_user(username="student1", password="StrongPassword123!")
        self.st1 = Student.objects.create(
            roll_no="BSCS-26-001",
            name="Ali Ahmed",
            father_name="Ahmed Khan",
            cnic="35202-1111111-1",
            phone="0300-1111111",
            guardian_phone="0300-1111112",
            program=self.program_cs,
            semester=1,
            user=self.user1
        )

        self.user2 = User.objects.create_user(username="student2", password="StrongPassword123!")
        self.st2 = Student.objects.create(
            roll_no="BSCS-26-002",
            name="Bilal Raza",
            father_name="Raza Khan",
            cnic="35202-2222222-2",
            phone="0300-2222222",
            guardian_phone="0300-2222223",
            program=self.program_cs,
            semester=2,
            user=self.user2
        )

        # Overdue challans
        self.past_due = date.today() - timedelta(days=20)
        self.ch1 = Challan.objects.create(
            challan_no="CH-FALL2026-BSCS1-0001",
            student=self.st1,
            term=self.term,
            issue_date=date.today() - timedelta(days=35),
            due_date=self.past_due,
            subtotal=Decimal('25000.00'),
            total_payable=Decimal('25000.00'),
            status='OVERDUE'
        )

        self.ch2 = Challan.objects.create(
            challan_no="CH-FALL2026-BSCS2-0002",
            student=self.st2,
            term=self.term,
            issue_date=date.today() - timedelta(days=35),
            due_date=self.past_due,
            subtotal=Decimal('26000.00'),
            total_payable=Decimal('26000.00'),
            status='OVERDUE'
        )

        # Staff user for defaulters view
        self.principal_user = User.objects.create_user(username="principal_test", password="StrongPassword123!")
        from django.contrib.auth.models import Group
        g_principal, _ = Group.objects.get_or_create(name=ROLE_PRINCIPAL)
        self.principal_user.groups.add(g_principal)

    def test_public_homepage_accessible_without_login(self):
        """Public homepage '/' should return 200 without redirecting to login."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Govt. Islamia Graduate College")
        self.assertContains(response, "BS Computer Science")

    def test_health_check_endpoint(self):
        """Health check endpoint '/health/' returns 200 JSON with status healthy."""
        response = self.client.get('/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json().get('status'), "healthy")
        self.assertEqual(response.json().get('database'), "connected")

    def test_public_challan_verification(self):
        """Public verification endpoint '/verify/' allows public verification by Challan or Roll No."""
        # Initial search page
        response = self.client.get('/verify/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Online Fee Challan Verification")

        # Search by valid challan number
        response_query = self.client.get(f"/verify/?q={self.ch1.challan_no}")
        self.assertEqual(response_query.status_code, 200)
        self.assertContains(response_query, "Ali Ahmed")
        self.assertContains(response_query, self.ch1.challan_no)

        # Search by valid roll number
        response_roll = self.client.get(f"/verify/?q={self.st2.roll_no}")
        self.assertEqual(response_roll.status_code, 200)
        self.assertContains(response_roll, "Bilal Raza")
        self.assertContains(response_roll, self.ch2.challan_no)

        # Search non-existent
        response_none = self.client.get("/verify/?q=NON_EXISTENT_999")
        self.assertEqual(response_none.status_code, 200)
        self.assertContains(response_none, "No Matching Challan Record Found")

    def test_defaulters_filtering_by_semester(self):
        """Defaulters view must correctly isolate records when filtered by semester."""
        self.client.force_login(self.principal_user)

        # All defaulters
        res_all = self.client.get(reverse('fees:defaulters_list'))
        self.assertEqual(res_all.status_code, 200)
        self.assertEqual(res_all.context['data']['count'], 2)

        # Filter Semester 1 only
        res_sem1 = self.client.get(reverse('fees:defaulters_list'), {'semester': '1'})
        self.assertEqual(res_sem1.status_code, 200)
        self.assertEqual(res_sem1.context['data']['count'], 1)
        self.assertEqual(res_sem1.context['data']['challans'][0].student.semester, 1)

        # Filter Semester 2 only
        res_sem2 = self.client.get(reverse('fees:defaulters_list'), {'semester': '2'})
        self.assertEqual(res_sem2.status_code, 200)
        self.assertEqual(res_sem2.context['data']['count'], 1)
        self.assertEqual(res_sem2.context['data']['challans'][0].student.semester, 2)
