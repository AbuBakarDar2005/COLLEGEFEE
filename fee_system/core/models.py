"""
Core models for Govt. Islamia Graduate College, Civil Lines, Lahore.
These models (Program, Term, Student) are shared across Fee and Attendance Systems.
"""
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError
from django.utils import timezone

# Pakistani CNIC Validator: 5 digits - 7 digits - 1 digit (e.g. 35202-1234567-1)
cnic_validator = RegexValidator(
    regex=r'^\d{5}-\d{7}-\d{1}$',
    message="CNIC must be in the format '35202-1234567-1' (13 digits with dashes)."
)

# Pakistani Mobile Number Validator (e.g. 0300-1234567 or 03001234567 or +923001234567)
phone_validator = RegexValidator(
    regex=r'^((\+92|0)?3\d{2}-?\d{7})$',
    message="Phone number must be a valid Pakistani mobile number (e.g., 0300-1234567 or 03001234567)."
)


class Program(models.Model):
    """
    Academic Programs offered by the College (BS Computer Science, BS English, etc.).
    """
    name = models.CharField(max_length=150, unique=True, help_text="e.g. BS Computer Science")
    code = models.CharField(max_length=20, unique=True, help_text="e.g. BSCS, BSENG, BSMATH")
    duration_years = models.PositiveSmallIntegerField(default=4)
    total_semesters = models.PositiveSmallIntegerField(default=8)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Program'
        verbose_name_plural = 'Programs'

    def __str__(self):
        return f"{self.name} ({self.code})"


class Term(models.Model):
    """
    Academic Term / Semester Session (e.g. Fall 2026, Spring 2027).
    """
    name = models.CharField(max_length=50, unique=True, help_text="e.g. Fall 2026, Spring 2027")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(
        default=False,
        help_text="Only one term can be marked as current at any time."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_date']
        verbose_name = 'Term'
        verbose_name_plural = 'Terms'

    def __str__(self):
        current_str = " (Current)" if self.is_current else ""
        return f"{self.name}{current_str}"

    def clean(self):
        if self.start_date and self.end_date and self.start_date >= self.end_date:
            raise ValidationError("Term start date must precede end date.")

    def save(self, *args, **kwargs):
        self.full_clean()
        if self.is_current:
            # Unset is_current on all other terms
            Term.objects.filter(is_current=True).exclude(pk=self.pk).update(is_current=False)
        super().save(*args, **kwargs)


class Student(models.Model):
    """
    Student model representing enrolled students in BS Programs.
    Can be linked to a Django User account for portal login.
    """
    SEMESTER_CHOICES = [(i, f"Semester {i}") for i in range(1, 9)]

    roll_no = models.CharField(
        max_length=30,
        unique=True,
        db_index=True,
        help_text="College Roll Number (e.g. BSCS-26-001)"
    )
    name = models.CharField(max_length=150)
    father_name = models.CharField(max_length=150)
    cnic = models.CharField(
        max_length=15,
        validators=[cnic_validator],
        db_index=True,
        help_text="Format: 35202-1234567-1"
    )
    phone = models.CharField(
        max_length=20,
        validators=[phone_validator],
        help_text="Student contact number"
    )
    guardian_phone = models.CharField(
        max_length=20,
        validators=[phone_validator],
        help_text="Parent / Guardian contact number"
    )
    email = models.EmailField(blank=True, null=True)
    address = models.TextField(blank=True)
    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name='students'
    )
    semester = models.PositiveSmallIntegerField(
        choices=SEMESTER_CHOICES,
        default=1
    )
    section = models.CharField(max_length=10, default='A')
    is_active = models.BooleanField(
        default=True,
        help_text="Deactivate if student has graduated, struck off, or migrated."
    )
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='student',
        help_text="Associated login user account for Student Portal."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['program', 'semester', 'roll_no']
        indexes = [
            models.Index(fields=['roll_no']),
            models.Index(fields=['cnic']),
            models.Index(fields=['program', 'semester']),
            models.Index(fields=['is_active']),
        ]
        verbose_name = 'Student'
        verbose_name_plural = 'Students'

    def __str__(self):
        return f"{self.roll_no} - {self.name} ({self.program.code} Sem {self.semester})"

    @property
    def formatted_cnic(self):
        return self.cnic


class AuditLog(models.Model):
    """
    Tamper-evident audit log tracking every critical action in the system.
    """
    ACTION_CHOICES = [
        ('CREATE', 'Created Record'),
        ('UPDATE', 'Updated Record'),
        ('DELETE', 'Deleted Record'),
        ('PAYMENT', 'Recorded Payment'),
        ('REVERSE', 'Reversed Payment'),
        ('CONCESSION_APPROVE', 'Approved Concession'),
        ('CONCESSION_REJECT', 'Rejected Concession'),
        ('WAIVER_APPROVE', 'Approved Fine Waiver'),
        ('INSTALLMENT_APPROVE', 'Approved Installment Plan'),
        ('BULK_CHALLAN', 'Generated Bulk Challans'),
        ('RECONCILE', 'Bank Reconciliation Import'),
        ('IMPORT', 'CSV Data Import'),
        ('LOGIN', 'User Logged In'),
        ('LOGOUT', 'User Logged Out'),
        ('LOCKOUT', 'User Locked Out (Axes)'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs'
    )
    action = models.CharField(max_length=30, choices=ACTION_CHOICES, db_index=True)
    model_name = models.CharField(max_length=100, db_index=True)
    object_id = models.CharField(max_length=100, blank=True)
    detail = models.TextField()
    old_values = models.JSONField(default=dict, blank=True)
    new_values = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['action']),
            models.Index(fields=['model_name']),
            models.Index(fields=['timestamp']),
        ]
        verbose_name = 'Audit Log'
        verbose_name_plural = 'Audit Logs'

    def __str__(self):
        username = self.user.username if self.user else "System"
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {username} - {self.action}: {self.model_name}"
