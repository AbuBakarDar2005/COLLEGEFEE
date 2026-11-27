"""
Views for Fee Management:
- Staff Dashboard with 6-month collection chart and KPIs
- Single and Bulk Challan Generation
- Concurrency-safe Payment Recording and Receipt generation
- Accountant-only Payment Reversal with mandatory reasons
- Principal-only Concession and Fine Waiver Approvals
- Installment Plan Management
- Bank Statement Reconciliation Engine
- Student Portal (Strictly isolated to logged-in student)
- Comprehensive Reports with Excel and PDF exports
"""
from decimal import Decimal
from datetime import datetime, date, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, JsonResponse, Http404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import Student, Program, Term
from fees.models import (
    FeeHead, FeeStructure, Concession, Challan, ChallanItem,
    InstallmentPlan, Installment, Payment, FineRule, FineWaiver,
    BankStatementImport, BankStatementLine, CollegeBankConfig
)
from fees.forms import (
    FeeHeadForm, FeeStructureForm, ConcessionForm, ConcessionApprovalForm,
    SingleChallanGenerateForm, BulkChallanGenerateForm, PaymentRecordForm,
    PaymentReversalForm, FineWaiverForm, InstallmentPlanCreateForm,
    BankStatementUploadForm, CollegeBankConfigForm
)
from fees.services import (
    create_single_challan, bulk_generate_challans,
    record_payment_safe, reverse_payment_safe, waive_fine_safe
)
from fees.pdf import (
    generate_challan_pdf, generate_batch_challans_pdf,
    generate_receipt_pdf, generate_report_pdf, generate_student_statement_pdf
)
from fees.reconciliation import reconcile_bank_statement
from fees.reports import (
    get_styled_workbook,
    get_daily_collection_data, get_monthly_collection_data,
    get_program_semester_collection_data, get_headwise_income_data,
    get_concession_report_data, get_defaulters_data, get_day_end_closing_data
)
from core.permissions import (
    ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT,
    role_required, principal_required, accountant_required,
    accountant_or_principal_required, clerk_or_above_required, student_required,
    is_student, is_staff_member
)
from core.audit import log_audit
from django.core.exceptions import PermissionDenied


# ==============================================================================
# DASHBOARD (Staff: Principal, Accountant, Clerk)
# ==============================================================================

@clerk_or_above_required
def dashboard_view(request):
    """
    Main Fee Operations Dashboard.
    Visual KPI summary:
    - Collected Today
    - Collected This Month
    - Total Pending Dues
    - Overdue Challans Count
    - 6-month historical collection trend for Chart.js
    """
    today = timezone.now().date()
    month_start = today.replace(day=1)

    # 1. Today's collection
    today_payments = Payment.objects.filter(payment_date=today, is_reversed=False)
    collected_today = today_payments.aggregate(Sum('amount'))['amount__sum'] or Decimal('0.00')

    # 2. This month's collection
    month_payments = Payment.objects.filter(payment_date__gte=month_start, is_reversed=False)
    collected_month = month_payments.aggregate(Sum('amount'))['amount__sum'] or Decimal('0.00')

    # 3. Outstanding Dues & Overdue
    unpaid_challans = Challan.objects.filter(status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE'])
    total_billed = unpaid_challans.aggregate(Sum('total_payable'))['total_payable__sum'] or Decimal('0.00')
    total_received = unpaid_challans.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0.00')
    pending_dues = max(Decimal('0.00'), total_billed - total_received)

    overdue_count = Challan.objects.filter(
        status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE'],
        due_date__lt=today
    ).count()

    # 4. Chart Data: Last 6 Months Collection
    chart_labels = []
    chart_data = []

    for i in range(5, -1, -1):
        # Calculate target month
        year = today.year
        month = today.month - i
        while month <= 0:
            month += 12
            year -= 1
        
        start_dt = date(year, month, 1)
        if month == 12:
            end_dt = date(year + 1, 1, 1)
        else:
            end_dt = date(year, month + 1, 1)

        m_sum = Payment.objects.filter(
            payment_date__gte=start_dt,
            payment_date__lt=end_dt,
            is_reversed=False
        ).aggregate(Sum('amount'))['amount__sum'] or Decimal('0.00')

        chart_labels.append(start_dt.strftime('%b %Y'))
        chart_data.append(float(m_sum))

    # Recent 10 payments
    recent_payments = Payment.objects.select_related('challan__student__program', 'received_by').order_by('-created_at')[:8]

    # Program-wise dues breakdown
    programs = Program.objects.filter(is_active=True)
    prog_labels = []
    prog_dues = []
    for p in programs:
        p_ch = Challan.objects.filter(student__program=p, status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE'])
        b = p_ch.aggregate(Sum('total_payable'))['total_payable__sum'] or Decimal('0')
        r = p_ch.aggregate(Sum('paid_amount'))['paid_amount__sum'] or Decimal('0')
        due = max(Decimal('0'), b - r)
        if due > 0:
            prog_labels.append(p.code)
            prog_dues.append(float(due))

    context = {
        'collected_today': collected_today,
        'collected_month': collected_month,
        'pending_dues': pending_dues,
        'overdue_count': overdue_count,
        'chart_labels': chart_labels,
        'chart_data': chart_data,
        'prog_labels': prog_labels,
        'prog_dues': prog_dues,
        'recent_payments': recent_payments,
    }
    return render(request, 'fees/dashboard.html', context)


# ==============================================================================
# CHALLAN MANAGEMENT VIEWS
# ==============================================================================

@clerk_or_above_required
def challan_list_view(request):
    """
    Search and filter fee challans by roll number, program, semester, term, status.
    """
    query = request.GET.get('q', '').strip()
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    term_id = request.GET.get('term', '')
    status = request.GET.get('status', '')

    challans = Challan.objects.select_related('student__program', 'term').all().order_by('-created_at')

    if query:
        challans = challans.filter(
            Q(challan_no__icontains=query) |
            Q(student__roll_no__icontains=query) |
            Q(student__name__icontains=query) |
            Q(student__cnic__icontains=query)
        )

    if program_id:
        challans = challans.filter(student__program_id=program_id)
    if semester:
        challans = challans.filter(student__semester=semester)
    if term_id:
        challans = challans.filter(term_id=term_id)
    if status:
        challans = challans.filter(status=status)

    paginator = Paginator(challans, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    programs = Program.objects.filter(is_active=True)
    terms = Term.objects.all().order_by('-start_date')

    context = {
        'page_obj': page_obj,
        'programs': programs,
        'terms': terms,
        'status_choices': Challan.STATUS_CHOICES,
        'query': query,
        'program_id': program_id,
        'semester': semester,
        'term_id': term_id,
        'status': status,
        'total_count': challans.count(),
    }
    return render(request, 'fees/challan_list.html', context)


@accountant_required
def challan_generate_single_view(request):
    """
    Generate an individual challan for a student.
    """
    if request.method == 'POST':
        form = SingleChallanGenerateForm(request.POST)
        if form.is_valid():
            student = form.cleaned_data['student']
            term = form.cleaned_data['term']
            due_date = form.cleaned_data['due_date']
            try:
                challan = create_single_challan(student, term, due_date, user=request.user)
                log_audit(
                    request,
                    action='CREATE',
                    model_name='Challan',
                    object_id=challan.pk,
                    detail=f"Generated challan {challan.challan_no} for {student.roll_no} ({term.name})"
                )
                messages.success(request, f"Challan {challan.challan_no} successfully generated.")
                return redirect('fees:challan_detail', pk=challan.pk)
            except Exception as e:
                messages.error(request, str(e))
    else:
        current_term = Term.objects.filter(is_current=True).first()
        initial_data = {}
        if current_term:
            initial_data['term'] = current_term
            initial_data['due_date'] = timezone.now().date() + timedelta(days=15)
        form = SingleChallanGenerateForm(initial=initial_data)

    return render(request, 'fees/challan_generate_single.html', {'form': form})


@accountant_required
def challan_generate_bulk_view(request):
    """
    High-performance bulk challan generation for a whole class (100+ students).
    Skips students with live challans and reports a summary of created vs skipped.
    """
    summary = None
    if request.method == 'POST':
        form = BulkChallanGenerateForm(request.POST)
        if form.is_valid():
            program = form.cleaned_data['program']
            semester = form.cleaned_data['semester']
            term = form.cleaned_data['term']
            due_date = form.cleaned_data['due_date']

            result = bulk_generate_challans(program, semester, term, due_date, user=request.user)
            if 'error' in result:
                messages.error(request, result['error'])
            else:
                summary = result
                log_audit(
                    request,
                    action='BULK_CHALLAN',
                    model_name='Challan',
                    detail=(
                        f"Bulk generation for {program.code} Sem {semester} ({term.name}): "
                        f"{result['created_count']} created, {result['skipped_count']} skipped."
                    )
                )
                messages.success(
                    request,
                    f"Generated {result['created_count']} challans. {result['skipped_count']} students skipped (already had live challans)."
                )
    else:
        current_term = Term.objects.filter(is_current=True).first()
        initial_data = {}
        if current_term:
            initial_data['term'] = current_term
            initial_data['due_date'] = timezone.now().date() + timedelta(days=15)
        form = BulkChallanGenerateForm(initial=initial_data)

    return render(request, 'fees/challan_generate_bulk.html', {'form': form, 'summary': summary})


@clerk_or_above_required
def challan_detail_view(request, pk):
    """
    Detailed inspection of a Challan, frozen fee heads, payments, installment status.
    """
    challan = get_object_or_404(
        Challan.objects.select_related('student__program', 'term', 'concession', 'created_by'),
        pk=pk
    )
    items = challan.items.select_related('fee_head').all()
    payments = challan.payments.select_related('received_by', 'reversed_by').order_by('-payment_date')
    waivers = challan.fine_waivers.select_related('approved_by').order_by('-created_at')

    installment_plan = getattr(challan, 'installment_plan', None)
    installments = installment_plan.installments.all() if installment_plan else []

    context = {
        'challan': challan,
        'items': items,
        'payments': payments,
        'waivers': waivers,
        'installment_plan': installment_plan,
        'installments': installments,
    }
    return render(request, 'fees/challan_detail.html', context)


def challan_pdf_view(request, pk):
    """
    Generates and downloads official A4 3-copy counterfoil PDF for single challan.
    Accessible to Staff (Principal, Accountant, Clerk) or the student who owns the challan.
    """
    challan = get_object_or_404(
        Challan.objects.select_related('student__program', 'term', 'concession'),
        pk=pk
    )
    if is_student(request.user):
        if not hasattr(request.user, 'student') or challan.student != request.user.student:
            raise PermissionDenied("You do not have permission to view another student's challan.")
    elif not is_staff_member(request.user):
        raise PermissionDenied("You do not have permission to access this resource.")

    pdf_bytes = generate_challan_pdf(challan)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    filename = f"Challan_{challan.challan_no}_{challan.student.roll_no}.pdf"
    response['Content-Disposition'] = f'inline; filename="{filename}"'
    return response


@clerk_or_above_required
def challan_batch_pdf_view(request):
    """
    Batch prints multiple challans into a single multi-page PDF document.
    Filtered by program, semester, term.
    """
    program_id = request.GET.get('program')
    semester = request.GET.get('semester')
    term_id = request.GET.get('term')

    challans = Challan.objects.select_related('student__program', 'term', 'concession').filter(
        status__in=['UNPAID', 'PARTIALLY_PAID', 'OVERDUE']
    )

    if program_id:
        challans = challans.filter(student__program_id=program_id)
    if semester:
        challans = challans.filter(student__semester=semester)
    if term_id:
        challans = challans.filter(term_id=term_id)

    challans_list = list(challans[:200])  # Cap at 200 per PDF batch for safety
    if not challans_list:
        messages.warning(request, "No eligible unpaid challans found for the selected criteria.")
        return redirect('fees:challan_list')

    pdf_bytes = generate_batch_challans_pdf(challans_list)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="Batch_Class_Challans.pdf"'
    return response


# ==============================================================================
# PAYMENT RECORDING & REVERSALS
# ==============================================================================

@clerk_or_above_required
def payment_record_view(request):
    """
    Payment entry screen with search by Challan No or Roll No.
    Row-level locking via select_for_update() prevents overpayments during concurrent entry.
    """
    selected_challan = None
    search_query = request.GET.get('search', '').strip() or request.POST.get('challan_search', '').strip()

    if search_query:
        selected_challan = Challan.objects.filter(
            Q(challan_no=search_query) | Q(student__roll_no=search_query)
        ).exclude(status='CANCELLED').first()

    if request.method == 'POST':
        form = PaymentRecordForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data['amount']
            payment_date = form.cleaned_data['payment_date']
            payment_method = form.cleaned_data['payment_method']
            ref_no = form.cleaned_data['reference_no']
            inst_id = form.cleaned_data.get('installment_id')

            if not selected_challan:
                messages.error(request, f"Could not find valid active challan for '{search_query}'.")
            else:
                try:
                    payment = record_payment_safe(
                        challan_id=selected_challan.id,
                        amount=amount,
                        payment_date=payment_date,
                        payment_method=payment_method,
                        reference_no=ref_no,
                        user=request.user,
                        installment_id=inst_id
                    )
                    log_audit(
                        request,
                        action='PAYMENT',
                        model_name='Payment',
                        object_id=payment.pk,
                        detail=f"Recorded payment {payment.receipt_no} of Rs. {payment.amount:,.2f} for {selected_challan.challan_no}"
                    )
                    messages.success(
                        request,
                        f"Payment of Rs. {payment.amount:,.2f} successfully recorded. Receipt #{payment.receipt_no} generated."
                    )
                    return redirect('fees:payment_receipt_pdf', pk=payment.pk)
                except Exception as e:
                    messages.error(request, str(e))
    else:
        initial_data = {
            'payment_date': timezone.now().date(),
            'payment_method': 'BANK',
            'challan_search': search_query,
        }
        if selected_challan:
            initial_data['amount'] = selected_challan.balance_due
        form = PaymentRecordForm(initial=initial_data)

    context = {
        'form': form,
        'selected_challan': selected_challan,
        'search_query': search_query,
    }
    return render(request, 'fees/payment_record.html', context)


@accountant_required
def payment_reverse_view(request, pk):
    """
    Reverses an existing payment transaction.
    RESTRICTED TO ACCOUNTANT ONLY.
    Mandatory reason required.
    Does not delete record; updates flag and recalculates challan balance.
    """
    payment = get_object_or_404(Payment.objects.select_related('challan__student'), pk=pk)

    if payment.is_reversed:
        messages.warning(request, "This payment is already marked as reversed.")
        return redirect('fees:challan_detail', pk=payment.challan.pk)

    if request.method == 'POST':
        form = PaymentReversalForm(request.POST)
        if form.is_valid():
            reason = form.cleaned_data['reversal_reason']
            try:
                reversed_p = reverse_payment_safe(payment.id, reason, request.user)
                log_audit(
                    request,
                    action='REVERSE',
                    model_name='Payment',
                    object_id=payment.pk,
                    detail=f"Reversed payment {payment.receipt_no} (Rs. {payment.amount:,.2f}). Reason: {reason}",
                    old_values={'is_reversed': False},
                    new_values={'is_reversed': True, 'reversal_reason': reason}
                )
                messages.warning(request, f"Payment #{payment.receipt_no} has been reversed. Reason: {reason}")
                return redirect('fees:challan_detail', pk=payment.challan.pk)
            except Exception as e:
                messages.error(request, str(e))
    else:
        form = PaymentReversalForm()

    return render(request, 'fees/payment_confirm_reversal.html', {'payment': payment, 'form': form})


def payment_receipt_pdf_view(request, pk):
    """
    Generates and downloads official Payment Receipt PDF.
    Accessible to Staff or the student who owns the payment.
    """
    payment = get_object_or_404(
        Payment.objects.select_related('challan__student__program', 'received_by', 'reversed_by'),
        pk=pk
    )

    # Security check for student role: can only view their own receipts!
    if request.user.groups.filter(name=ROLE_STUDENT).exists() and not request.user.is_superuser:
        if not hasattr(request.user, 'student') or payment.challan.student != request.user.student:
            raise Http404("You do not have permission to view this receipt.")

    pdf_bytes = generate_receipt_pdf(payment)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="Receipt_{payment.receipt_no}.pdf"'
    return response


# ==============================================================================
# CONCESSION WORKFLOW
# ==============================================================================

@clerk_or_above_required
def concession_list_view(request):
    """
    List of fee concessions with approval status and program/semester filters.
    """
    status = request.GET.get('status', '')
    term_id = request.GET.get('term', '')
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')

    concessions = Concession.objects.select_related('student__program', 'valid_term', 'approved_by').all().order_by('-created_at')

    if status:
        concessions = concessions.filter(status=status)
    if term_id:
        concessions = concessions.filter(valid_term_id=term_id)
    if program_id:
        concessions = concessions.filter(student__program_id=program_id)
    if semester:
        concessions = concessions.filter(student__semester=semester)

    paginator = Paginator(concessions, 25)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_obj': page_obj,
        'terms': Term.objects.all(),
        'programs': Program.objects.filter(is_active=True),
        'status': status,
        'term_id': term_id,
        'program_id': program_id,
        'semester': semester,
    }
    return render(request, 'fees/concession_list.html', context)


@accountant_or_principal_required
def concession_create_view(request):
    """
    Submit a new student concession application for Principal approval.
    """
    if request.method == 'POST':
        form = ConcessionForm(request.POST, request.FILES)
        if form.is_valid():
            concession = form.save(commit=False)
            concession.status = 'PENDING'
            concession.save()
            log_audit(
                request,
                action='CREATE',
                model_name='Concession',
                object_id=concession.pk,
                detail=f"Applied concession {concession.get_concession_type_display()} for {concession.student.roll_no}"
            )
            messages.success(request, f"Concession submitted for Principal approval.")
            return redirect('fees:concession_list')
    else:
        form = ConcessionForm()

    return render(request, 'fees/concession_form.html', {'form': form, 'title': 'Apply Fee Concession'})


@principal_required
def concession_review_view(request, pk):
    """
    Principal approval / rejection of concessions.
    RESTRICTED TO PRINCIPAL ONLY.
    """
    concession = get_object_or_404(
        Concession.objects.select_related('student__program', 'valid_term'),
        pk=pk
    )

    if request.method == 'POST':
        form = ConcessionApprovalForm(request.POST)
        if form.is_valid():
            decision = form.cleaned_data['decision']
            remarks = form.cleaned_data.get('remarks', '')

            concession.status = 'APPROVED' if decision == 'APPROVE' else 'REJECTED'
            concession.approved_by = request.user
            concession.approval_date = timezone.now()
            if remarks:
                concession.remarks = f"{concession.remarks}\n[Principal Note]: {remarks}".strip()
            concession.save()

            action_name = "CONCESSION_APPROVE" if decision == 'APPROVE' else "CONCESSION_REJECT"
            log_audit(
                request,
                action=action_name,
                model_name='Concession',
                object_id=concession.pk,
                detail=f"Principal {request.user.username} {concession.status.lower()} concession for {concession.student.roll_no}. Notes: {remarks}"
            )
            messages.success(request, f"Concession for {concession.student.roll_no} {concession.status.lower()}.")
            return redirect('fees:concession_list')
    else:
        form = ConcessionApprovalForm()

    return render(request, 'fees/concession_review.html', {'concession': concession, 'form': form})


# ==============================================================================
# FINE WAIVERS & INSTALLMENTS (Principal Approvals)
# ==============================================================================

@principal_required
def fine_waiver_create_view(request, challan_id):
    """
    Principal fine waiver entry view.
    """
    challan = get_object_or_404(Challan, id=challan_id)
    if challan.fine_amount <= Decimal('0.00'):
        messages.info(request, "This challan has no accumulated late fine to waive.")
        return redirect('fees:challan_detail', pk=challan.id)

    if request.method == 'POST':
        form = FineWaiverForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data['amount']
            reason = form.cleaned_data['reason']
            try:
                waiver = waive_fine_safe(challan.id, amount, reason, request.user)
                log_audit(
                    request,
                    action='WAIVER_APPROVE',
                    model_name='FineWaiver',
                    object_id=waiver.pk,
                    detail=f"Principal waived Rs. {amount:,.2f} fine on {challan.challan_no}. Reason: {reason}"
                )
                messages.success(request, f"Fine of Rs. {amount:,.2f} successfully waived.")
                return redirect('fees:challan_detail', pk=challan.id)
            except Exception as e:
                messages.error(request, str(e))
    else:
        form = FineWaiverForm(initial={'amount': challan.fine_amount})

    return render(request, 'fees/fine_waiver_form.html', {'challan': challan, 'form': form})


@accountant_required
def installment_plan_create_view(request, challan_id):
    """
    Splits a challan into 2 to 4 installment slices.
    Submitted for Principal approval.
    """
    challan = get_object_or_404(Challan, id=challan_id)

    if hasattr(challan, 'installment_plan'):
        messages.warning(request, "An installment plan already exists for this challan.")
        return redirect('fees:challan_detail', pk=challan.id)

    if challan.status == 'PAID':
        messages.warning(request, "Cannot create installment plan for a fully paid challan.")
        return redirect('fees:challan_detail', pk=challan.id)

    if request.method == 'POST':
        form = InstallmentPlanCreateForm(request.POST)
        if form.is_valid():
            parts = int(form.cleaned_data['total_installments'])
            dates = []
            amounts = []
            for i in range(1, parts + 1):
                d = form.cleaned_data.get(f'due_date_{i}')
                a = form.cleaned_data.get(f'amount_{i}')
                if not d or a is None:
                    messages.error(request, f"Please specify date and amount for installment #{i}.")
                    return render(request, 'fees/installment_form.html', {'challan': challan, 'form': form})
                dates.append(d)
                amounts.append(Decimal(str(a)))

            sum_amounts = sum(amounts)
            if sum_amounts != challan.balance_due and sum_amounts != challan.total_payable:
                messages.error(
                    request,
                    f"Sum of installments (Rs. {sum_amounts:,.2f}) must equal the challan amount (Rs. {challan.total_payable:,.2f})."
                )
                return render(request, 'fees/installment_form.html', {'challan': challan, 'form': form})

            # Create plan
            plan = InstallmentPlan.objects.create(
                challan=challan,
                total_installments=parts,
                is_approved=False
            )
            for idx in range(parts):
                Installment.objects.create(
                    plan=plan,
                    installment_number=idx + 1,
                    amount=amounts[idx],
                    due_date=dates[idx],
                    paid_amount=Decimal('0.00'),
                    status='UNPAID'
                )

            challan.has_installments = True
            challan.save(update_fields=['has_installments'])

            log_audit(
                request,
                action='CREATE',
                model_name='InstallmentPlan',
                object_id=plan.pk,
                detail=f"Created {parts}-part installment plan for {challan.challan_no}. Pending Principal approval."
            )
            messages.success(request, "Installment plan created. Awaiting Principal approval.")
            return redirect('fees:challan_detail', pk=challan.id)
    else:
        # Default split 50/50
        half = (challan.total_payable / 2).quantize(Decimal('0.01'))
        other_half = challan.total_payable - half
        initial_data = {
            'total_installments': 2,
            'due_date_1': challan.due_date,
            'amount_1': half,
            'due_date_2': challan.due_date + timedelta(days=30),
            'amount_2': other_half,
        }
        form = InstallmentPlanCreateForm(initial=initial_data)

    return render(request, 'fees/installment_form.html', {'challan': challan, 'form': form})


@principal_required
def installment_plan_approve_view(request, plan_id):
    """
    Principal approval for installment plan.
    """
    plan = get_object_or_404(InstallmentPlan.objects.select_related('challan'), id=plan_id)
    plan.is_approved = True
    plan.approved_by = request.user
    plan.approval_date = timezone.now()
    plan.save()

    log_audit(
        request,
        action='INSTALLMENT_APPROVE',
        model_name='InstallmentPlan',
        object_id=plan.pk,
        detail=f"Principal approved {plan.total_installments}-part installment plan for {plan.challan.challan_no}"
    )
    messages.success(request, f"Installment plan for {plan.challan.challan_no} approved.")
    return redirect('fees:challan_detail', pk=plan.challan.id)


# ==============================================================================
# BANK RECONCILIATION
# ==============================================================================

@accountant_required
def bank_statement_list_view(request):
    statements = BankStatementImport.objects.select_related('imported_by').all().order_by('-import_date')
    return render(request, 'fees/bank_reconciliation_list.html', {'statements': statements})


@accountant_required
def bank_statement_upload_view(request):
    """
    Upload and process bank daily statement CSV.
    """
    if request.method == 'POST':
        form = BankStatementUploadForm(request.POST, request.FILES)
        if form.is_valid():
            bank_name = form.cleaned_data['bank_name']
            file_obj = request.FILES['statement_file']
            auto_pay = form.cleaned_data.get('auto_record_exact_matches', True)

            try:
                content = file_obj.read().decode('utf-8-sig')
            except UnicodeDecodeError:
                file_obj.seek(0)
                content = file_obj.read().decode('latin-1')

            statement_import = BankStatementImport.objects.create(
                file=file_obj,
                bank_name=bank_name,
                imported_by=request.user
            )

            res = reconcile_bank_statement(statement_import, content, auto_pay=auto_pay)

            log_audit(
                request,
                action='RECONCILE',
                model_name='BankStatementImport',
                object_id=statement_import.pk,
                detail=f"Imported bank statement ({bank_name}): {res['matched_lines']}/{res['total_lines']} matched."
            )
            messages.success(
                request,
                f"Bank statement imported: {res['matched_lines']} exact matches auto-reconciled. {res['unmatched_lines']} require review."
            )
            return redirect('fees:bank_statement_detail', pk=statement_import.pk)
    else:
        form = BankStatementUploadForm()

    return render(request, 'fees/bank_reconciliation_upload.html', {'form': form})


@accountant_or_principal_required
def bank_statement_detail_view(request, pk):
    """
    View reconciled vs unmatched lines with filter.
    """
    statement = get_object_or_404(BankStatementImport.objects.select_related('imported_by'), pk=pk)
    status_filter = request.GET.get('status', '')

    lines = statement.lines.select_related('matched_challan__student', 'matched_payment').all()
    if status_filter:
        lines = lines.filter(match_status=status_filter)

    paginator = Paginator(lines, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'statement': statement,
        'page_obj': page_obj,
        'status_filter': status_filter,
    }
    return render(request, 'fees/bank_reconciliation_detail.html', context)


# ==============================================================================
# DEFAULTERS & DUES
# ==============================================================================

@clerk_or_above_required
def defaulters_list_view(request):
    """
    Defaulters list with filters: program, semester, min overdue days.
    """
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    min_days = request.GET.get('min_days', '0')

    data = get_defaulters_data(program_id=program_id, semester=semester, min_overdue_days=min_days)

    programs = Program.objects.filter(is_active=True)
    context = {
        'programs': programs,
        'program_id': program_id,
        'semester': semester,
        'min_days': min_days,
        'data': data,
    }
    return render(request, 'fees/defaulters_list.html', context)


@accountant_or_principal_required
def defaulters_export_excel_view(request):
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    min_days = request.GET.get('min_days', '0')

    data = get_defaulters_data(program_id=program_id, semester=semester, min_overdue_days=min_days)
    excel_bytes = get_styled_workbook(
        title="FEE DEFAULTERS & OUTSTANDING DUES REPORT",
        subtitle=f"Generated on {timezone.now().strftime('%d-%b-%Y %H:%M')}",
        headers=data['headers'],
        data_rows=data['rows'],
        totals_row=data['totals_row']
    )
    response = HttpResponse(
        excel_bytes,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="Fee_Defaulters_Report.xlsx"'
    return response


@accountant_or_principal_required
def defaulters_export_pdf_view(request):
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    min_days = request.GET.get('min_days', '0')

    data = get_defaulters_data(program_id=program_id, semester=semester, min_overdue_days=min_days)
    pdf_bytes = generate_report_pdf(
        title="FEE DEFAULTERS & OUTSTANDING DUES REPORT",
        subtitle=f"Generated on {timezone.now().strftime('%d-%b-%Y %H:%M')}",
        headers=data['headers'],
        rows=data['rows'],
        summary_text=f"Total Defaulters: {data['count']} students | Total Outstanding Balance: Rs. {data['total_defaulted']:,.2f}"
    )
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="Fee_Defaulters_Report.pdf"'
    return response


# ==============================================================================
# STUDENT PORTAL (Strictly Isolated to Logged-in Student)
# ==============================================================================

@student_required
def student_portal_view(request):
    """
    Dedicated Student Portal.
    Displays:
    - Current active term challan & fee breakdown
    - Direct Challan PDF download
    - Full previous records: previous challans, all semesters history, payment ledger,
      scholarships/concessions, and installment schedules
    - Lifetime clearance statement and downloadable official Ledger Statement PDF
    Security: Strictly filters by request.user.student.
    """
    student = getattr(request.user, 'student', None)
    if not student:
        raise Http404("No student profile linked to this user account.")

    current_term = Term.objects.filter(is_current=True).first()
    active_challan = None
    if current_term:
        active_challan = student.challans.filter(term=current_term).exclude(status='CANCELLED').prefetch_related('items__fee_head').first()

    all_challans = list(student.challans.select_related('term').prefetch_related('items__fee_head', 'payments').order_by('-term__start_date', '-created_at'))
    
    # Previous challans (excluding active_challan)
    previous_challans = [ch for ch in all_challans if not (active_challan and ch.id == active_challan.id)]

    payments = Payment.objects.filter(challan__student=student).select_related('challan__term', 'received_by').order_by('-payment_date', '-created_at')
    valid_payments = [p for p in payments if not p.is_reversed]

    concessions = student.concessions.select_related('valid_term', 'approved_by').order_by('-created_at')

    # Lifetime aggregates
    total_billed_lifetime = sum((ch.total_payable for ch in all_challans if ch.status != 'CANCELLED'), Decimal('0.00'))
    total_paid_lifetime = sum((p.amount for p in valid_payments), Decimal('0.00'))
    total_balance_lifetime = max(Decimal('0.00'), total_billed_lifetime - total_paid_lifetime)
    total_concessions_lifetime = sum((ch.concession_amount for ch in all_challans if ch.status != 'CANCELLED'), Decimal('0.00'))

    is_cleared = (total_balance_lifetime == Decimal('0.00') and total_billed_lifetime > Decimal('0.00'))

    # Installment plans
    installment_plans = InstallmentPlan.objects.filter(challan__student=student).select_related('challan__term').prefetch_related('installments').order_by('-created_at')

    context = {
        'student': student,
        'current_term': current_term,
        'active_challan': active_challan,
        'previous_challans': previous_challans,
        'all_challans': all_challans,
        'payments': payments,
        'concessions': concessions,
        'installment_plans': installment_plans,
        'total_billed_lifetime': total_billed_lifetime,
        'total_paid_lifetime': total_paid_lifetime,
        'total_balance_lifetime': total_balance_lifetime,
        'total_concessions_lifetime': total_concessions_lifetime,
        'is_cleared': is_cleared,
    }
    return render(request, 'student_portal/portal.html', context)


def student_statement_pdf_view(request):
    """
    Generates and downloads official Student Fee Ledger & Clearance Statement PDF.
    Accessible to the logged-in student (for their own record) or Staff members.
    """
    if is_student(request.user):
        student = getattr(request.user, 'student', None)
        if not student:
            raise Http404("No student profile linked to this user account.")
    elif is_staff_member(request.user):
        student_id = request.GET.get('student_id')
        if student_id:
            student = get_object_or_404(Student, id=student_id)
        else:
            raise Http404("Student ID is required.")
    else:
        raise PermissionDenied("You do not have permission to access this statement.")

    pdf_bytes = generate_student_statement_pdf(student)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    filename = f"Fee_Statement_{student.roll_no}.pdf"
    response['Content-Disposition'] = f'inline; filename="{filename}"'
    return response


# ==============================================================================
# COMPREHENSIVE REPORTS (Principal & Accountant)
# ==============================================================================

@accountant_or_principal_required
def report_daily_collection_view(request):
    rep_date = request.GET.get('date', timezone.now().strftime('%Y-%m-%d'))
    method = request.GET.get('method', '')
    export = request.GET.get('export', '')

    data = get_daily_collection_data(report_date=rep_date, payment_method=method)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="DAILY FEE COLLECTION REPORT",
            subtitle=f"Date: {data['date'].strftime('%d-%b-%Y')}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="Daily_Collection_{rep_date}.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="DAILY FEE COLLECTION REPORT",
            subtitle=f"Date: {data['date'].strftime('%d-%b-%Y')}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text=f"Total Net Collection: Rs. {data['total_net']:,.2f} (Cash: Rs. {data['cash_net']:,.2f}, Bank: Rs. {data['bank_net']:,.2f}, Online: Rs. {data['online_net']:,.2f})"
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="Daily_Collection_{rep_date}.pdf"'
        return response

    context = {
        'data': data,
        'rep_date': rep_date,
        'method': method,
        'method_choices': Payment.METHOD_CHOICES,
    }
    return render(request, 'fees/reports/daily_collection.html', context)


@accountant_or_principal_required
def report_monthly_collection_view(request):
    year = request.GET.get('year', str(timezone.now().year))
    month = request.GET.get('month', str(timezone.now().month))
    export = request.GET.get('export', '')

    data = get_monthly_collection_data(year=year, month=month)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="MONTHLY FEE COLLECTION REPORT",
            subtitle=f"Month: {data['month_name']}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="Monthly_Collection_{year}_{month}.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="MONTHLY FEE COLLECTION REPORT",
            subtitle=f"Month: {data['month_name']}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text=f"Total Month Collection: Rs. {data['total_amount']:,.2f} across {data['total_transactions']} transactions."
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="Monthly_Collection_{year}_{month}.pdf"'
        return response

    context = {
        'data': data,
        'year': int(year),
        'month': int(month),
        'years': range(timezone.now().year - 3, timezone.now().year + 2),
        'months': [(i, datetime(2000, i, 1).strftime('%B')) for i in range(1, 13)],
    }
    return render(request, 'fees/reports/monthly_collection.html', context)


@accountant_or_principal_required
def report_program_semester_view(request):
    term_id = request.GET.get('term', '')
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    export = request.GET.get('export', '')

    data = get_program_semester_collection_data(term_id=term_id, program_id=program_id, semester=semester)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="PROGRAM & SEMESTER-WISE COLLECTION REPORT",
            subtitle=f"Term: {data['term'].name if data['term'] else 'All Terms'}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="Program_Semester_Collection.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="PROGRAM & SEMESTER-WISE COLLECTION REPORT",
            subtitle=f"Term: {data['term'].name if data['term'] else 'All Terms'}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text=f"Billed: Rs. {data['overall_billed']:,.2f} | Collected: Rs. {data['overall_paid']:,.2f} | Recovery: {data['overall_recovery']:.1f}%"
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="Program_Semester_Collection.pdf"'
        return response

    context = {
        'data': data,
        'terms': Term.objects.all(),
        'programs': Program.objects.filter(is_active=True),
        'term_id': term_id,
        'program_id': program_id,
        'semester': semester,
    }
    return render(request, 'fees/reports/program_semester_collection.html', context)


@accountant_or_principal_required
def report_headwise_income_view(request):
    term_id = request.GET.get('term', '')
    export = request.GET.get('export', '')

    data = get_headwise_income_data(term_id=term_id)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="HEAD-WISE FEE INCOME REPORT",
            subtitle=f"Term: {data['term'].name if data['term'] else 'All Terms'}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="Headwise_Income_Report.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="HEAD-WISE FEE INCOME REPORT",
            subtitle=f"Term: {data['term'].name if data['term'] else 'All Terms'}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text=f"Grand Total Billed across Heads: Rs. {data['grand_total']:,.2f}"
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="Headwise_Income_Report.pdf"'
        return response

    context = {
        'data': data,
        'terms': Term.objects.all(),
        'term_id': term_id,
    }
    return render(request, 'fees/reports/headwise_income.html', context)


@accountant_or_principal_required
def report_concession_view(request):
    term_id = request.GET.get('term', '')
    status = request.GET.get('status', '')
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    export = request.GET.get('export', '')

    data = get_concession_report_data(term_id=term_id, status_filter=status, program_id=program_id, semester=semester)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="STUDENT FEE CONCESSIONS & SCHOLARSHIPS REPORT",
            subtitle=f"Generated on {timezone.now().strftime('%d-%b-%Y')}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename="Concession_Report.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="STUDENT FEE CONCESSIONS & SCHOLARSHIPS REPORT",
            subtitle=f"Generated on {timezone.now().strftime('%d-%b-%Y')}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text="Concessions granted with Principal approval."
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = 'inline; filename="Concession_Report.pdf"'
        return response

    context = {
        'data': data,
        'terms': Term.objects.all(),
        'programs': Program.objects.filter(is_active=True),
        'term_id': term_id,
        'status': status,
        'program_id': program_id,
        'semester': semester,
    }
    return render(request, 'fees/reports/concession_report.html', context)


@accountant_or_principal_required
def report_day_end_closing_view(request):
    closing_date = request.GET.get('date', timezone.now().strftime('%Y-%m-%d'))
    export = request.GET.get('export', '')

    data = get_day_end_closing_data(closing_date=closing_date)

    if export == 'excel':
        excel_bytes = get_styled_workbook(
            title="DAY-END CASH & BANK RECONCILIATION CLOSING REPORT",
            subtitle=f"Closing Date: {data['date'].strftime('%d-%b-%Y')}",
            headers=data['headers'],
            data_rows=data['rows'],
            totals_row=data['totals_row']
        )
        response = HttpResponse(excel_bytes, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="Day_End_Closing_{closing_date}.xlsx"'
        return response
    elif export == 'pdf':
        pdf_bytes = generate_report_pdf(
            title="DAY-END CASH & BANK RECONCILIATION CLOSING REPORT",
            subtitle=f"Closing Date: {data['date'].strftime('%d-%b-%Y')}",
            headers=data['headers'],
            rows=data['rows'],
            summary_text=f"Total Drawer Cash: Rs. {data['cash_total']:,.2f} | Total Bank: Rs. {data['bank_total']:,.2f} | Net Total: Rs. {data['grand_total']:,.2f}"
        )
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="Day_End_Closing_{closing_date}.pdf"'
        return response

    context = {
        'data': data,
        'closing_date': closing_date,
    }
    return render(request, 'fees/reports/day_end_closing.html', context)


# ==============================================================================
# FEE STRUCTURE CONFIGURATION (Accountant & Principal)
# ==============================================================================

@accountant_or_principal_required
def fee_structure_list_view(request):
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')

    structures = FeeStructure.objects.select_related('program', 'fee_head').all().order_by('program', 'semester', 'fee_head')
    if program_id:
        structures = structures.filter(program_id=program_id)
    if semester:
        structures = structures.filter(semester=semester)

    programs = Program.objects.filter(is_active=True)

    context = {
        'structures': structures,
        'programs': programs,
        'program_id': program_id,
        'semester': semester,
    }
    return render(request, 'fees/fee_structure_list.html', context)


@accountant_required
def fee_structure_create_view(request):
    if request.method == 'POST':
        form = FeeStructureForm(request.POST)
        if form.is_valid():
            fs = form.save()
            log_audit(
                request,
                action='CREATE',
                model_name='FeeStructure',
                object_id=fs.pk,
                detail=f"Configured fee structure for {fs.program.code} Sem {fs.semester}: {fs.fee_head.name} = Rs. {fs.amount:,.2f}"
            )
            messages.success(request, f"Fee structure entry saved successfully.")
            return redirect('fees:fee_structure_list')
    else:
        form = FeeStructureForm()

    return render(request, 'fees/fee_structure_form.html', {'form': form, 'title': 'Add Fee Structure Entry'})


@accountant_required
def fee_structure_edit_view(request, pk):
    fs = get_object_or_404(FeeStructure, pk=pk)
    if request.method == 'POST':
        form = FeeStructureForm(request.POST, instance=fs)
        if form.is_valid():
            old_amount = fs.amount
            updated_fs = form.save()
            log_audit(
                request,
                action='UPDATE',
                model_name='FeeStructure',
                object_id=fs.pk,
                detail=f"Updated fee amount for {fs.program.code} Sem {fs.semester} - {fs.fee_head.name}",
                old_values={'amount': str(old_amount)},
                new_values={'amount': str(updated_fs.amount)}
            )
            messages.success(request, "Fee structure entry updated successfully.")
            return redirect('fees:fee_structure_list')
    else:
        form = FeeStructureForm(instance=fs)

    return render(request, 'fees/fee_structure_form.html', {'form': form, 'title': 'Edit Fee Structure Entry'})


@accountant_or_principal_required
def college_bank_config_view(request):
    config = CollegeBankConfig.objects.filter(is_active=True).first()
    if request.method == 'POST':
        form = CollegeBankConfigForm(request.POST, instance=config)
        if form.is_valid():
            form.save()
            log_audit(request, action='UPDATE', model_name='CollegeBankConfig', detail="Updated College Bank details printed on challans.")
            messages.success(request, "College Bank account settings updated.")
            return redirect('fees:bank_config')
    else:
        form = CollegeBankConfigForm(instance=config)

    return render(request, 'fees/bank_config.html', {'form': form})
