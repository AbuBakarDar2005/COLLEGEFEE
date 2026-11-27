"""
Tests for PDF rendering (3-copy Challans, Receipts, Reports) and Excel reports.
"""
from decimal import Decimal
from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import Program, Term, Student
from fees.models import Challan, ChallanItem, FeeHead, Payment
from fees.pdf import generate_challan_pdf, generate_batch_challans_pdf, generate_receipt_pdf, generate_student_statement_pdf
from fees.reports import get_styled_workbook


class PdfAndExcelTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='pdf_tester', password='Password1234!')
        self.program = Program.objects.create(name='BS Chemistry', code='BSCHEM')
        self.term = Term.objects.create(name='Fall 2026', start_date='2026-08-01', end_date='2026-12-31', is_current=True)
        self.student = Student.objects.create(
            roll_no='BSCHEM-26-001', name='Ayesha Noor', father_name='Noor',
            cnic='35202-6666666-6', phone='0300-6666666', guardian_phone='0321-6666666',
            program=self.program, semester=1
        )
        self.tuition = FeeHead.objects.create(name='Tuition Fee', code='TUITION')
        self.challan = Challan.objects.create(
            challan_no='CH-PDF-0001', student=self.student, term=self.term,
            due_date=timezone.now().date(), subtotal=Decimal('18000.00'),
            total_payable=Decimal('18000.00'), paid_amount=Decimal('0.00'), status='UNPAID'
        )
        ChallanItem.objects.create(challan=self.challan, fee_head=self.tuition, amount=Decimal('18000.00'))

        self.payment = Payment.objects.create(
            receipt_no='REC-PDF-0001', challan=self.challan, amount=Decimal('18000.00'),
            payment_date=timezone.now().date(), payment_method='BANK', received_by=self.user
        )

    def test_single_challan_pdf_generation(self):
        pdf_bytes = generate_challan_pdf(self.challan)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'), "PDF output must begin with %PDF magic header.")
        self.assertGreater(len(pdf_bytes), 1000)

    def test_batch_challans_pdf_generation(self):
        pdf_bytes = generate_batch_challans_pdf([self.challan])
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_payment_receipt_pdf_generation(self):
        pdf_bytes = generate_receipt_pdf(self.payment)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_student_statement_pdf_generation(self):
        pdf_bytes = generate_student_statement_pdf(self.student)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertTrue(pdf_bytes.startswith(b'%PDF'))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_excel_workbook_generation(self):
        headers = ["Header 1", "Header 2", "Amount (PKR)"]
        rows = [["Test A", "Desc A", 15000.00], ["Test B", "Desc B", 25000.00]]
        totals = ["TOTAL", "", 40000.00]
        excel_bytes = get_styled_workbook("TEST REPORT", "Subtitle", headers, rows, totals)
        self.assertIsInstance(excel_bytes, bytes)
        # Openpyxl zip-based XLSX starts with PK zip header
        self.assertTrue(excel_bytes.startswith(b'PK'))
