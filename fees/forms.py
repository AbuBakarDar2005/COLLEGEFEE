"""
Forms for the fees application.
"""
from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError
from fees.models import (
    FeeHead, FeeStructure, Concession, Challan, Payment,
    FineRule, FineWaiver, BankStatementImport, CollegeBankConfig,
    InstallmentPlan, Installment
)
from core.models import Student, Program, Term


class FeeHeadForm(forms.ModelForm):
    class Meta:
        model = FeeHead
        fields = ['name', 'code', 'description', 'is_recurring', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Tuition Fee'}),
            'code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. TUITION'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'is_recurring': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class FeeStructureForm(forms.ModelForm):
    class Meta:
        model = FeeStructure
        fields = ['program', 'semester', 'fee_head', 'amount']
        widgets = {
            'program': forms.Select(attrs={'class': 'form-select'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'fee_head': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Amount in PKR', 'step': '0.01'}),
        }

    def clean_amount(self):
        amt = self.cleaned_data.get('amount')
        if amt is not None and amt <= 0:
            raise ValidationError("Fee amount must be greater than zero.")
        return amt


class ConcessionForm(forms.ModelForm):
    class Meta:
        model = Concession
        fields = ['student', 'concession_type', 'discount_type', 'discount_value', 'target_head', 'valid_term', 'document', 'remarks']
        widgets = {
            'student': forms.Select(attrs={'class': 'form-select'}),
            'concession_type': forms.Select(attrs={'class': 'form-select'}),
            'discount_type': forms.Select(attrs={'class': 'form-select'}),
            'discount_value': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'target_head': forms.Select(attrs={'class': 'form-select'}),
            'valid_term': forms.Select(attrs={'class': 'form-select'}),
            'document': forms.FileInput(attrs={'class': 'form-control'}),
            'remarks': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Justification notes...'}),
        }


class ConcessionApprovalForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[('APPROVE', 'Approve Concession'), ('REJECT', 'Reject Concession')],
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'})
    )
    remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Principal remarks / approval justification'})
    )


class SingleChallanGenerateForm(forms.Form):
    student = forms.ModelChoiceField(
        queryset=Student.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select select2'}),
        help_text="Select active student"
    )
    term = forms.ModelChoiceField(
        queryset=Term.objects.all(),
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text="Select academic session term"
    )
    due_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        help_text="Last date for payment at bank"
    )


class BulkChallanGenerateForm(forms.Form):
    program = forms.ModelChoiceField(
        queryset=Program.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text="Select degree program"
    )
    semester = forms.ChoiceField(
        choices=[(i, f"Semester {i}") for i in range(1, 9)],
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text="Select semester"
    )
    term = forms.ModelChoiceField(
        queryset=Term.objects.all(),
        widget=forms.Select(attrs={'class': 'form-select'}),
        help_text="Select term"
    )
    due_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        help_text="Challan payment due date"
    )


class PaymentRecordForm(forms.Form):
    challan_search = forms.CharField(
        required=True,
        label="Challan No or Student Roll No",
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Enter Challan No (e.g. CH-2026F-BSCS1-0001) or Roll No',
            'autofocus': True
        })
    )
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Amount in PKR'})
    )
    payment_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'})
    )
    payment_method = forms.ChoiceField(
        choices=Payment.METHOD_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    reference_no = forms.CharField(
        required=False,
        label="Bank Scroll / Deposit Slip / Online Reference",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. NBP Slip # 48291'})
    )
    installment_id = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput()
    )


class PaymentReversalForm(forms.Form):
    reversal_reason = forms.CharField(
        required=True,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Mandatory audit reason for reversing this payment transaction (e.g., Bank cheque bounced, wrong account credited)...'
        })
    )


class FineWaiverForm(forms.ModelForm):
    class Meta:
        model = FineWaiver
        fields = ['amount', 'reason']
        widgets = {
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Reason for fine waiver approved by Principal'}),
        }


class InstallmentPlanCreateForm(forms.Form):
    total_installments = forms.ChoiceField(
        choices=[(2, '2 Installments'), (3, '3 Installments'), (4, '4 Installments')],
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'installment_count_select'})
    )
    due_date_1 = forms.DateField(widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    amount_1 = forms.DecimalField(max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}))
    
    due_date_2 = forms.DateField(widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    amount_2 = forms.DecimalField(max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}))

    due_date_3 = forms.DateField(required=False, widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    amount_3 = forms.DecimalField(required=False, max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}))

    due_date_4 = forms.DateField(required=False, widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    amount_4 = forms.DecimalField(required=False, max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}))


class BankStatementUploadForm(forms.Form):
    bank_name = forms.CharField(
        initial="National Bank of Pakistan (NBP)",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. National Bank of Pakistan'})
    )
    statement_file = forms.FileField(
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.csv'}),
        help_text="Upload daily bank statement CSV"
    )
    auto_record_exact_matches = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        label="Automatically record payments for exact matches"
    )


class CollegeBankConfigForm(forms.ModelForm):
    class Meta:
        model = CollegeBankConfig
        fields = ['bank_name', 'branch_name', 'branch_code', 'account_title', 'account_number', 'iban', 'is_active']
        widgets = {
            'bank_name': forms.TextInput(attrs={'class': 'form-control'}),
            'branch_name': forms.TextInput(attrs={'class': 'form-control'}),
            'branch_code': forms.TextInput(attrs={'class': 'form-control'}),
            'account_title': forms.TextInput(attrs={'class': 'form-control'}),
            'account_number': forms.TextInput(attrs={'class': 'form-control'}),
            'iban': forms.TextInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
