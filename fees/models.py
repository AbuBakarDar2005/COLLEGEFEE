"""
Fee Management Models for Govt. Islamia Graduate College, Civil Lines, Lahore.
Handles Fee Heads, Fee Structures, Concessions, Challans, Installment Plans,
Payments, Late Fines, Bank Reconciliation, and Bank Configuration.
"""
from decimal import Decimal
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone
from core.models import Student, Program, Term


class FeeHead(models.Model):
    """
    Categories of Fees (Tuition, Admission, Exam, Library, Sports, Lab, ID Card, Fine, etc.).
    """
    name = models.CharField(max_length=100, unique=True, help_text="e.g. Tuition Fee, Science Lab Fee")
    code = models.CharField(max_length=30, unique=True, help_text="e.g. TUITION, ADMISSION, LAB")
    description = models.TextField(blank=True)
    is_recurring = models.BooleanField(
        default=True,
        help_text="Recurring fees apply each semester. Non-recurring apply once on admission."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Fee Head'
        verbose_name_plural = 'Fee Heads'

    def __str__(self):
        return f"{self.name} ({self.code})"


class FeeStructure(models.Model):
    """
    Fee rules per Program, Semester, and Fee Head.
    Modifying this record does not affect already generated Challans.
    """
    SEMESTER_CHOICES = [(i, f"Semester {i}") for i in range(1, 9)]

    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='fee_structures')
    semester = models.PositiveSmallIntegerField(choices=SEMESTER_CHOICES)
    fee_head = models.ForeignKey(FeeHead, on_delete=models.PROTECT, related_name='fee_structures')
    amount = models.DecimalField(max_digits=10, decimal_places=2, help_text="Amount in PKR")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('program', 'semester', 'fee_head')
        ordering = ['program', 'semester', 'fee_head']
        indexes = [
            models.Index(fields=['program', 'semester']),
        ]
        verbose_name = 'Fee Structure'
        verbose_name_plural = 'Fee Structures'

    def __str__(self):
        return f"{self.program.code} - Sem {self.semester}: {self.fee_head.name} = Rs. {self.amount}"


class Concession(models.Model):
    """
    Fee Concessions / Scholarships (e.g. Zakat, HEC Need-Based, Merit, Sibling).
    Must be approved by Principal before applying to Challans.
    """
    TYPE_CHOICES = [
        ('ZAKAT', 'Zakat / Morafah'),
        ('HEC_NEED', 'HEC Need Based Scholarship'),
        ('MERIT', 'Merit Scholarship'),
        ('SIBLING', 'Sibling / Kinship Concession'),
        ('SPORTS', 'Sports / Talent Quota'),
        ('COLLEGE_EMPLOYEE', 'Son of College Employee'),
        ('OTHER', 'Special Concession / Other'),
    ]

    DISCOUNT_TYPE_CHOICES = [
        ('PERCENTAGE', 'Percentage (%)'),
        ('FIXED_AMOUNT', 'Fixed Amount (PKR)'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pending Principal Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='concessions')
    concession_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    discount_type = models.CharField(max_length=20, choices=DISCOUNT_TYPE_CHOICES, default='FIXED_AMOUNT')
    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        help_text="Percentage (e.g. 50.00) or Fixed Amount (e.g. 5000.00)"
    )
    target_head = models.ForeignKey(
        FeeHead,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Leave blank to apply discount against total fee."
    )
    valid_term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='concessions')
    document = models.FileField(upload_to='concession_docs/', blank=True, null=True)
    remarks = models.TextField(blank=True, help_text="Justification or committee notes")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING', db_index=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_concessions'
    )
    approval_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Concession'
        verbose_name_plural = 'Concessions'

    def __str__(self):
        val_str = f"{self.discount_value}%" if self.discount_type == 'PERCENTAGE' else f"Rs. {self.discount_value}"
        return f"{self.student.roll_no} - {self.get_concession_type_display()} ({val_str}) [{self.status}]"

    def clean(self):
        if self.discount_type == 'PERCENTAGE' and (self.discount_value <= 0 or self.discount_value > 100):
            raise ValidationError("Percentage concession must be between 1% and 100%.")
        if self.discount_type == 'FIXED_AMOUNT' and self.discount_value <= 0:
            raise ValidationError("Fixed concession amount must be greater than zero.")


class Challan(models.Model):
    """
    Student Fee Challan issued for a Term.
    Contains frozen fee head items, concessions, fines, and totals.
    Enforces only one live (non-cancelled) challan per student per term.
    """
    STATUS_CHOICES = [
        ('UNPAID', 'Unpaid'),
        ('PARTIALLY_PAID', 'Partially Paid'),
        ('PAID', 'Fully Paid'),
        ('OVERDUE', 'Overdue'),
        ('CANCELLED', 'Cancelled'),
    ]

    challan_no = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        help_text="Unique Challan Number (e.g. CH-2026F-0001)"
    )
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name='challans')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='challans')
    issue_date = models.DateField(default=timezone.now)
    due_date = models.DateField(db_index=True)
    
    # Financial snapshots
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    concession_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    concession = models.ForeignKey(
        Concession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='applied_challans'
    )
    fine_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    total_payable = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='UNPAID', db_index=True)
    qr_code = models.ImageField(upload_to='challan_qrcodes/', blank=True, null=True)
    has_installments = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-due_date', 'challan_no']
        indexes = [
            models.Index(fields=['challan_no']),
            models.Index(fields=['due_date']),
            models.Index(fields=['status']),
            models.Index(fields=['student', 'term']),
        ]
        # Database constraint: strictly one non-cancelled challan per student per term
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'term'],
                condition=~models.Q(status='CANCELLED'),
                name='unique_live_challan_per_student_term'
            )
        ]
        verbose_name = 'Challan'
        verbose_name_plural = 'Challans'

    def __str__(self):
        return f"{self.challan_no} - {self.student.roll_no} (Rs. {self.total_payable}) [{self.status}]"

    @property
    def balance_due(self):
        """Remaining balance on the challan."""
        bal = self.total_payable - self.paid_amount
        return max(Decimal('0.00'), bal)

    @property
    def is_overdue(self):
        """Returns True if due date has passed and challan is not fully paid."""
        return self.status != 'PAID' and self.status != 'CANCELLED' and self.due_date < timezone.now().date()

    @property
    def days_overdue(self):
        """Number of days overdue."""
        if not self.is_overdue:
            return 0
        delta = timezone.now().date() - self.due_date
        return delta.days

    def update_status_from_payments(self):
        """Recalculate paid_amount and status from valid (non-reversed) payments."""
        valid_payments = self.payments.filter(is_reversed=False)
        total_paid = sum((p.amount for p in valid_payments), Decimal('0.00'))
        self.paid_amount = total_paid

        if self.paid_amount >= self.total_payable and self.total_payable > 0:
            self.status = 'PAID'
        elif self.paid_amount > Decimal('0.00'):
            self.status = 'PARTIALLY_PAID'
        elif self.is_overdue:
            self.status = 'OVERDUE'
        elif self.status != 'CANCELLED':
            self.status = 'UNPAID'
        self.save(update_fields=['paid_amount', 'status', 'updated_at'])


class ChallanItem(models.Model):
    """
    Frozen fee head breakdown inside a Challan.
    Ensures historical fee records remain unchanged when general fee structures change.
    """
    challan = models.ForeignKey(Challan, on_delete=models.CASCADE, related_name='items')
    fee_head = models.ForeignKey(FeeHead, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        ordering = ['fee_head__name']
        verbose_name = 'Challan Item'
        verbose_name_plural = 'Challan Items'

    def __str__(self):
        return f"{self.challan.challan_no}: {self.fee_head.name} - Rs. {self.amount}"


class InstallmentPlan(models.Model):
    """
    Installment plan to split a Challan into 2 to 4 parts.
    Requires approval from Principal.
    """
    challan = models.OneToOneField(Challan, on_delete=models.CASCADE, related_name='installment_plan')
    total_installments = models.PositiveSmallIntegerField(
        choices=[(2, '2 Installments'), (3, '3 Installments'), (4, '4 Installments')],
        default=2
    )
    is_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_installment_plans'
    )
    approval_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Installment Plan'
        verbose_name_plural = 'Installment Plans'

    def __str__(self):
        status_str = "Approved" if self.is_approved else "Pending Approval"
        return f"Plan for {self.challan.challan_no} ({self.total_installments} parts) [{status_str}]"


class Installment(models.Model):
    """
    An individual installment slice.
    """
    STATUS_CHOICES = [
        ('UNPAID', 'Unpaid'),
        ('PARTIALLY_PAID', 'Partially Paid'),
        ('PAID', 'Paid'),
        ('OVERDUE', 'Overdue'),
    ]

    plan = models.ForeignKey(InstallmentPlan, on_delete=models.CASCADE, related_name='installments')
    installment_number = models.PositiveSmallIntegerField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField()
    paid_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='UNPAID')

    class Meta:
        ordering = ['installment_number']
        unique_together = ('plan', 'installment_number')
        verbose_name = 'Installment'
        verbose_name_plural = 'Installments'

    def __str__(self):
        return f"{self.plan.challan.challan_no} - Part {self.installment_number}: Rs. {self.amount} (Due {self.due_date})"

    @property
    def balance_due(self):
        return max(Decimal('0.00'), self.amount - self.paid_amount)


class Payment(models.Model):
    """
    Immutable payment transaction record.
    Payments are never edited or hard-deleted.
    Can only be marked reversed by an Accountant with a mandatory reason.
    """
    METHOD_CHOICES = [
        ('BANK', 'Bank Challan Deposit'),
        ('CASH', 'Cash at Fee Counter'),
        ('ONLINE', 'Online Transfer / 1Link / Raast'),
    ]

    receipt_no = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        help_text="Unique Payment Receipt Number (e.g. REC-20261120-0001)"
    )
    challan = models.ForeignKey(Challan, on_delete=models.PROTECT, related_name='payments')
    installment = models.ForeignKey(
        Installment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payments'
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_date = models.DateField(default=timezone.now)
    payment_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default='BANK')
    reference_no = models.CharField(
        max_length=100,
        blank=True,
        help_text="Bank scroll number, teller stamp number, or online reference"
    )
    received_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='received_payments')
    
    # Reversal tracking
    is_reversed = models.BooleanField(default=False, db_index=True)
    reversal_reason = models.TextField(blank=True)
    reversed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reversed_payments'
    )
    reversed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-payment_date', '-created_at']
        indexes = [
            models.Index(fields=['receipt_no']),
            models.Index(fields=['payment_date']),
            models.Index(fields=['is_reversed']),
            models.Index(fields=['payment_method']),
        ]
        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'

    def __str__(self):
        status_suffix = " [REVERSED]" if self.is_reversed else ""
        return f"{self.receipt_no} - {self.challan.challan_no} (Rs. {self.amount}){status_suffix}"

    def delete(self, *args, **kwargs):
        raise ValidationError("Payments cannot be deleted. Use reversal instead to maintain audit ledger integrity.")


class FineRule(models.Model):
    """
    Late fee calculation rule.
    """
    RULE_TYPE_CHOICES = [
        ('PER_DAY', 'Amount Per Day Overdue'),
        ('FIXED_ONE_TIME', 'Fixed One-Time Fine'),
    ]

    rule_type = models.CharField(max_length=20, choices=RULE_TYPE_CHOICES, default='PER_DAY')
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('50.00'), help_text="Amount in PKR")
    grace_period_days = models.PositiveIntegerField(
        default=5,
        help_text="Days after due date before fine starts accumulating."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Fine Rule'
        verbose_name_plural = 'Fine Rules'

    def __str__(self):
        return f"{self.get_rule_type_display()} - Rs. {self.amount} (Grace: {self.grace_period_days} days)"


class FineWaiver(models.Model):
    """
    Waiver of late fee on a specific Challan, approved by Principal.
    """
    challan = models.ForeignKey(Challan, on_delete=models.CASCADE, related_name='fine_waivers')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.TextField(help_text="Reason for fine waiver")
    approved_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='approved_fine_waivers')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Fine Waiver'
        verbose_name_plural = 'Fine Waivers'

    def __str__(self):
        return f"Waiver for {self.challan.challan_no} (Rs. {self.amount}) by {self.approved_by.username}"


class BankStatementImport(models.Model):
    """
    Upload and record of daily bank statement CSV for automated reconciliation.
    """
    file = models.FileField(upload_to='bank_statements/')
    bank_name = models.CharField(max_length=100, default="National Bank of Pakistan (NBP)")
    imported_by = models.ForeignKey(User, on_delete=models.PROTECT)
    import_date = models.DateTimeField(auto_now_add=True)
    total_lines = models.PositiveIntegerField(default=0)
    matched_lines = models.PositiveIntegerField(default=0)
    unmatched_lines = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-import_date']
        verbose_name = 'Bank Statement Import'
        verbose_name_plural = 'Bank Statement Imports'

    def __str__(self):
        return f"{self.bank_name} - {self.import_date.strftime('%Y-%m-%d')} ({self.matched_lines}/{self.total_lines} matched)"


class BankStatementLine(models.Model):
    """
    Individual transaction line from the imported bank CSV.
    """
    MATCH_CHOICES = [
        ('EXACT_MATCH', 'Exact Match & Auto-Reconciled'),
        ('AMOUNT_MISMATCH', 'Amount Mismatch'),
        ('CHALLAN_NOT_FOUND', 'Challan Number Not Found'),
        ('ALREADY_PAID', 'Challan Already Paid'),
        ('MANUALLY_RECONCILED', 'Manually Reconciled'),
    ]

    statement = models.ForeignKey(BankStatementImport, on_delete=models.CASCADE, related_name='lines')
    line_number = models.PositiveIntegerField()
    transaction_date = models.DateField(null=True, blank=True)
    challan_no_extracted = models.CharField(max_length=50, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    bank_reference = models.CharField(max_length=100, blank=True)
    raw_data = models.TextField(blank=True)
    match_status = models.CharField(max_length=30, choices=MATCH_CHOICES, default='CHALLAN_NOT_FOUND')
    matched_challan = models.ForeignKey(Challan, null=True, blank=True, on_delete=models.SET_NULL)
    matched_payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['statement', 'line_number']
        verbose_name = 'Bank Statement Line'
        verbose_name_plural = 'Bank Statement Lines'

    def __str__(self):
        return f"Line {self.line_number}: {self.challan_no_extracted} - Rs. {self.amount} [{self.match_status}]"


class CollegeBankConfig(models.Model):
    """
    Configurable College Bank details printed on the Challans.
    """
    bank_name = models.CharField(max_length=100, default="National Bank of Pakistan")
    branch_name = models.CharField(max_length=150, default="Civil Lines Branch, Lahore")
    branch_code = models.CharField(max_length=20, default="0123")
    account_title = models.CharField(
        max_length=150,
        default="Principal Govt. Islamia Graduate College Civil Lines Lahore BS Fee A/C"
    )
    account_number = models.CharField(max_length=50, default="12345678901234")
    iban = models.CharField(max_length=50, default="PK36NBPA0123001234567890")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'College Bank Config'
        verbose_name_plural = 'College Bank Configs'

    def __str__(self):
        return f"{self.bank_name} - {self.branch_name} ({self.account_number})"

    def save(self, *args, **kwargs):
        if self.is_active:
            CollegeBankConfig.objects.filter(is_active=True).exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)
