"""
Forms for the core app (Authentication, Students, Programs, Terms, and CSV import).
"""
import csv
import io
from django import forms
from django.contrib.auth.models import User, Group
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from core.models import Student, Program, Term
from core.permissions import ROLE_STUDENT


class LoginForm(AuthenticationForm):
    """
    Standard login form with Bootstrap 5 classes and Axes integration.
    """
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Roll No (students) or Username (staff)',
            'autocomplete': 'username',
            'autofocus': True,
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Password',
            'autocomplete': 'current-password',
        })
    )


class StudentForm(forms.ModelForm):
    """
    Form to add a new student with auto-user account creation option.
    """
    create_portal_user = forms.BooleanField(
        required=False,
        initial=True,
        label="Create Student Portal Login",
        help_text="Automatically creates a login account with username = Roll Number and default password 'Islamia@2026'."
    )
    initial_password = forms.CharField(
        required=False,
        initial="Islamia@2026",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        help_text="Initial password (minimum 10 characters)."
    )

    class Meta:
        model = Student
        fields = [
            'roll_no', 'name', 'father_name', 'cnic', 'phone',
            'guardian_phone', 'email', 'address', 'program',
            'semester', 'section', 'is_active'
        ]
        widgets = {
            'roll_no': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. BSCS-26-001'}),
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Full Name'}),
            'father_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': "Father's Name"}),
            'cnic': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '35202-1234567-1'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '0300-1234567'}),
            'guardian_phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '0300-7654321'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'student@gmail.com'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Residential Address'}),
            'program': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'A'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_initial_password(self):
        create_user = self.cleaned_data.get('create_portal_user')
        pwd = self.cleaned_data.get('initial_password')
        if create_user and pwd and len(pwd) < 10:
            raise ValidationError("Password must be at least 10 characters long.")
        return pwd


class StudentEditForm(forms.ModelForm):
    """
    Form to edit existing student profile.
    """
    class Meta:
        model = Student
        fields = [
            'roll_no', 'name', 'father_name', 'cnic', 'phone',
            'guardian_phone', 'email', 'address', 'program',
            'semester', 'section', 'is_active'
        ]
        widgets = {
            'roll_no': forms.TextInput(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'father_name': forms.TextInput(attrs={'class': 'form-control'}),
            'cnic': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'guardian_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'program': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'section': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class StudentCSVImportForm(forms.Form):
    """
    Form for bulk importing students from a CSV file.
    Expected CSV columns:
    roll_no, name, father_name, cnic, phone, guardian_phone, program_code, semester, section, email
    """
    csv_file = forms.FileField(
        label="Select CSV File",
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.csv'}),
        help_text="CSV must contain headers: roll_no, name, father_name, cnic, phone, guardian_phone, program_code, semester, section, email"
    )
    create_portal_accounts = forms.BooleanField(
        required=False,
        initial=True,
        label="Auto-generate Student Portal Accounts",
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        help_text="Creates portal user accounts with default password 'Islamia@2026' for new students."
    )

    def clean_csv_file(self):
        f = self.cleaned_data['csv_file']
        if not f.name.endswith('.csv'):
            raise ValidationError("File must be a .csv file.")
        if f.size > 5 * 1024 * 1024:
            raise ValidationError("File size exceeds 5MB limit.")
        return f


class ProgramForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = ['name', 'code', 'duration_years', 'total_semesters', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. BS Computer Science'}),
            'code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. BSCS'}),
            'duration_years': forms.NumberInput(attrs={'class': 'form-control'}),
            'total_semesters': forms.NumberInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class TermForm(forms.ModelForm):
    class Meta:
        model = Term
        fields = ['name', 'start_date', 'end_date', 'is_current']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Fall 2026'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'is_current': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
