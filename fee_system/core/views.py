"""
Views for the core application (Authentication, Dashboard redirection, Student management,
Academic Programs, Terms, and Audit Logs).
"""
import csv
import io
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User, Group
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.db import transaction
from django.utils import timezone
from django.http import HttpResponse

from core.models import Student, Program, Term, AuditLog
from core.forms import (
    LoginForm, StudentForm, StudentEditForm,
    StudentCSVImportForm, ProgramForm, TermForm
)
from core.permissions import (
    ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT,
    role_required, principal_required, accountant_required,
    clerk_or_above_required, is_student, get_user_role
)
from core.audit import log_audit


def login_view(request):
    """
    User login view supporting Staff (Principal, Accountant, Clerk) and Students.
    Fully integrated with django-axes for brute-force protection.
    """
    if request.user.is_authenticated:
        return redirect('core:dashboard')

    form = LoginForm(request, data=request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            log_audit(
                request,
                action='LOGIN',
                model_name='User',
                object_id=user.pk,
                detail=f"User {user.username} logged in successfully."
            )
            messages.success(request, f"Welcome back, {user.first_name or user.username}!")
            next_url = request.GET.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('core:dashboard')
        else:
            messages.error(request, "Invalid username/roll number or password.")

    return render(request, 'core/login.html', {'form': form})


def logout_view(request):
    """
    User logout view.
    """
    if request.user.is_authenticated:
        log_audit(
            request,
            action='LOGOUT',
            model_name='User',
            object_id=request.user.pk,
            detail=f"User {request.user.username} logged out."
        )
        logout(request)
        messages.info(request, "You have been logged out safely.")
    return redirect('core:login')


def dashboard_view(request):
    """
    Primary routing dashboard based on logged-in user's role.
    Students -> Student Portal
    Staff -> Fees Dashboard
    """
    if not request.user.is_authenticated:
        return redirect('core:login')

    if is_student(request.user):
        return redirect('fees:student_portal')
    else:
        return redirect('fees:dashboard')


def public_home_view(request):
    """
    Public College Website Homepage.
    Presents:
    - Official College Overview & Welcome Banner
    - BS Academic Programs Offered
    - Public Challan & Dues Online Verification Tool
    - Designated Bank Accounts (NBP) & Payment Guidelines
    - Quick Access to Student & Staff Portals
    """
    if request.user.is_authenticated:
        if is_student(request.user):
            return redirect('fees:student_portal')
        else:
            return redirect('fees:dashboard')

    from fees.models import CollegeBankConfig, FeeStructure
    programs = Program.objects.filter(is_active=True)
    current_term = Term.objects.filter(is_current=True).first()
    bank_config = CollegeBankConfig.objects.filter(is_active=True).first()
    fee_structures = FeeStructure.objects.filter(semester=1).select_related('program', 'fee_head')[:10]

    context = {
        'programs': programs,
        'current_term': current_term,
        'bank_config': bank_config,
        'fee_structures': fee_structures,
    }
    return render(request, 'core/public_home.html', context)


def public_challan_verify_view(request):
    """
    Public Challan Authenticity and Status Verification Tool.
    Used by students, parents, and bank branch staff to confirm authenticity and remaining dues.
    """
    from fees.models import Challan, CollegeBankConfig
    query = request.GET.get('q', '').strip()
    challan = None
    not_found = False

    if query:
        challan = Challan.objects.filter(
            Q(challan_no__iexact=query) | Q(student__roll_no__iexact=query)
        ).select_related('student__program', 'term', 'student').first()
        if not challan:
            not_found = True

    bank_config = CollegeBankConfig.objects.filter(is_active=True).first()

    context = {
        'query': query,
        'challan': challan,
        'not_found': not_found,
        'bank_config': bank_config,
    }
    return render(request, 'core/public_verify.html', context)


def health_check_view(request):
    """
    Production health check endpoint for Docker, Nginx, Kubernetes, and Cloud Load Balancers.
    """
    from django.http import JsonResponse
    from django.db import connection
    db_healthy = True
    try:
        connection.cursor().execute("SELECT 1")
    except Exception:
        db_healthy = False

    status_code = 200 if db_healthy else 503
    return JsonResponse({
        'status': 'healthy' if db_healthy else 'unhealthy',
        'database': 'connected' if db_healthy else 'error',
        'service': 'gigccl-bs-fee-system',
        'timestamp': timezone.now().isoformat(),
    }, status=status_code)


# ==============================================================================
# STUDENT MANAGEMENT VIEWS
# ==============================================================================

@clerk_or_above_required
def student_list_view(request):
    """
    List students with search by roll number, name, CNIC, and program/semester filters.
    """
    query = request.GET.get('q', '').strip()
    program_id = request.GET.get('program', '')
    semester = request.GET.get('semester', '')
    status = request.GET.get('status', 'active')

    students = Student.objects.select_related('program', 'user').all()

    if status == 'active':
        students = students.filter(is_active=True)
    elif status == 'inactive':
        students = students.filter(is_active=False)

    if query:
        students = students.filter(
            Q(roll_no__icontains=query) |
            Q(name__icontains=query) |
            Q(father_name__icontains=query) |
            Q(cnic__icontains=query) |
            Q(phone__icontains=query)
        )

    if program_id:
        students = students.filter(program_id=program_id)

    if semester:
        students = students.filter(semester=semester)

    paginator = Paginator(students, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    programs = Program.objects.filter(is_active=True)

    context = {
        'page_obj': page_obj,
        'programs': programs,
        'query': query,
        'program_id': program_id,
        'semester': semester,
        'status': status,
        'total_count': students.count(),
    }
    return render(request, 'core/student_list.html', context)


@clerk_or_above_required
def student_create_view(request):
    """
    Create a new student record and optionally auto-generate portal login account.
    """
    if request.method == 'POST':
        form = StudentForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                student = form.save(commit=False)
                
                # Check for portal user creation
                create_portal_user = form.cleaned_data.get('create_portal_user')
                initial_pwd = form.cleaned_data.get('initial_password') or 'Islamia@2026'

                if create_portal_user:
                    username = student.roll_no.strip()
                    user, created = User.objects.get_or_create(
                        username=username,
                        defaults={
                            'first_name': student.name,
                            'email': student.email or f"{username.lower()}@gigccl.edu.pk",
                        }
                    )
                    user.set_password(initial_pwd)
                    user.save()

                    # Add to Student Group
                    student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
                    user.groups.add(student_group)
                    student.user = user

                student.save()

                log_audit(
                    request,
                    action='CREATE',
                    model_name='Student',
                    object_id=student.pk,
                    detail=f"Created student {student.roll_no} - {student.name}"
                )
                messages.success(request, f"Student {student.name} ({student.roll_no}) added successfully.")
                return redirect('core:student_detail', pk=student.pk)
    else:
        form = StudentForm()

    return render(request, 'core/student_form.html', {'form': form, 'title': 'Add New Student'})


@clerk_or_above_required
def student_detail_view(request, pk):
    """
    Detailed profile of a student including challans, payments, concessions and installments.
    """
    student = get_object_or_404(Student.objects.select_related('program', 'user'), pk=pk)
    challans = student.challans.select_related('term').order_by('-created_at')
    concessions = student.concessions.select_related('valid_term', 'approved_by').order_by('-valid_term__start_date')
    
    context = {
        'student': student,
        'challans': challans,
        'concessions': concessions,
    }
    return render(request, 'core/student_detail.html', context)


@clerk_or_above_required
def student_edit_view(request, pk):
    """
    Edit existing student profile.
    """
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        form = StudentEditForm(request.POST, instance=student)
        if form.is_valid():
            updated_student = form.save()
            log_audit(
                request,
                action='UPDATE',
                model_name='Student',
                object_id=student.pk,
                detail=f"Updated details for student {student.roll_no} - {student.name}"
            )
            messages.success(request, f"Student {student.roll_no} updated successfully.")
            return redirect('core:student_detail', pk=student.pk)
    else:
        form = StudentEditForm(instance=student)

    return render(request, 'core/student_form.html', {
        'form': form,
        'student': student,
        'title': f'Edit Student: {student.roll_no}'
    })


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def student_deactivate_view(request, pk):
    """
    Toggle student active/inactive status.
    """
    student = get_object_or_404(Student, pk=pk)
    if request.method == 'POST':
        student.is_active = not student.is_active
        student.save()
        action_name = "activated" if student.is_active else "deactivated"
        log_audit(
            request,
            action='UPDATE',
            model_name='Student',
            object_id=student.pk,
            detail=f"{action_name.capitalize()} student {student.roll_no}."
        )
        messages.info(request, f"Student {student.roll_no} has been {action_name}.")
        return redirect('core:student_detail', pk=student.pk)

    return render(request, 'core/student_confirm_deactivate.html', {'student': student})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def student_import_csv_view(request):
    """
    Bulk import students from CSV with comprehensive validation and line-by-line error reports.
    """
    error_report = []
    success_count = 0
    skipped_count = 0

    if request.method == 'POST':
        form = StudentCSVImportForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = request.FILES['csv_file']
            create_accounts = form.cleaned_data.get('create_portal_accounts', True)
            
            try:
                decoded_file = csv_file.read().decode('utf-8-sig')
            except UnicodeDecodeError:
                csv_file.seek(0)
                decoded_file = csv_file.read().decode('latin-1')

            io_string = io.StringIO(decoded_file)
            reader = csv.DictReader(io_string)

            # Validate header
            required_fields = {'roll_no', 'name', 'father_name', 'cnic', 'phone', 'guardian_phone', 'program_code', 'semester'}
            fieldnames = [f.strip().lower() for f in (reader.fieldnames or [])]
            missing_fields = required_fields - set(fieldnames)

            if missing_fields:
                messages.error(request, f"CSV is missing required headers: {', '.join(missing_fields)}")
                return render(request, 'core/student_import.html', {'form': form})

            student_group, _ = Group.objects.get_or_create(name=ROLE_STUDENT)
            programs_map = {p.code.upper(): p for p in Program.objects.all()}

            row_num = 1
            for raw_row in reader:
                row_num += 1
                row = {k.strip().lower(): v.strip() for k, v in raw_row.items() if k}
                
                roll_no = row.get('roll_no', '')
                name = row.get('name', '')
                father_name = row.get('father_name', '')
                cnic = row.get('cnic', '')
                phone = row.get('phone', '')
                guardian_phone = row.get('guardian_phone', '')
                program_code = row.get('program_code', '').upper()
                semester_str = row.get('semester', '1')
                section = row.get('section', 'A') or 'A'
                email = row.get('email', '')

                row_errors = []

                if not roll_no:
                    row_errors.append("Roll number is missing.")
                elif Student.objects.filter(roll_no=roll_no).exists():
                    row_errors.append(f"Student with Roll No '{roll_no}' already exists.")

                if not name:
                    row_errors.append("Student name is missing.")
                if not father_name:
                    row_errors.append("Father's name is missing.")

                # CNIC validation (Pakistani format 35202-1234567-1)
                import re
                if not cnic:
                    row_errors.append("CNIC is missing.")
                elif not re.match(r'^\d{5}-\d{7}-\d{1}$', cnic):
                    row_errors.append(f"Invalid CNIC format '{cnic}'. Must be 35202-1234567-1.")

                # Program validation
                program = programs_map.get(program_code)
                if not program:
                    row_errors.append(f"Program code '{program_code}' not found in database.")

                # Semester validation
                try:
                    semester = int(semester_str)
                    if not (1 <= semester <= 8):
                        row_errors.append(f"Semester '{semester}' out of range (1-8).")
                except ValueError:
                    row_errors.append(f"Invalid semester number '{semester_str}'.")

                if row_errors:
                    error_report.append({
                        'row': row_num,
                        'roll_no': roll_no or 'N/A',
                        'name': name or 'N/A',
                        'errors': row_errors
                    })
                    skipped_count += 1
                    continue

                # Valid row - proceed to create
                try:
                    with transaction.atomic():
                        user = None
                        if create_accounts:
                            user, _ = User.objects.get_or_create(
                                username=roll_no,
                                defaults={
                                    'first_name': name,
                                    'email': email or f"{roll_no.lower()}@gigccl.edu.pk"
                                }
                            )
                            user.set_password('Islamia@2026')
                            user.save()
                            user.groups.add(student_group)

                        Student.objects.create(
                            roll_no=roll_no,
                            name=name,
                            father_name=father_name,
                            cnic=cnic,
                            phone=phone,
                            guardian_phone=guardian_phone,
                            email=email,
                            program=program,
                            semester=semester,
                            section=section,
                            user=user,
                            is_active=True
                        )
                        success_count += 1
                except Exception as ex:
                    error_report.append({
                        'row': row_num,
                        'roll_no': roll_no,
                        'name': name,
                        'errors': [f"Database error: {str(ex)}"]
                    })
                    skipped_count += 1

            log_audit(
                request,
                action='IMPORT',
                model_name='Student',
                detail=f"CSV Bulk Import: {success_count} students added, {skipped_count} skipped/failed."
            )
            messages.info(
                request,
                f"Import completed: {success_count} students successfully created. {skipped_count} skipped with errors."
            )
    else:
        form = StudentCSVImportForm()

    return render(request, 'core/student_import.html', {
        'form': form,
        'error_report': error_report,
        'success_count': success_count,
        'skipped_count': skipped_count,
    })


# ==============================================================================
# PROGRAM & TERM MANAGEMENT
# ==============================================================================

@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def program_list_view(request):
    programs = Program.objects.all().order_by('name')
    return render(request, 'core/program_list.html', {'programs': programs})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def program_create_view(request):
    if request.method == 'POST':
        form = ProgramForm(request.POST)
        if form.is_valid():
            prog = form.save()
            log_audit(request, 'CREATE', 'Program', prog.pk, f"Created program {prog.name} ({prog.code})")
            messages.success(request, f"Program {prog.name} added successfully.")
            return redirect('core:program_list')
    else:
        form = ProgramForm()
    return render(request, 'core/program_form.html', {'form': form, 'title': 'Add New Program'})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def program_edit_view(request, pk):
    prog = get_object_or_404(Program, pk=pk)
    if request.method == 'POST':
        form = ProgramForm(request.POST, instance=prog)
        if form.is_valid():
            form.save()
            log_audit(request, 'UPDATE', 'Program', prog.pk, f"Updated program {prog.name}")
            messages.success(request, f"Program {prog.name} updated successfully.")
            return redirect('core:program_list')
    else:
        form = ProgramForm(instance=prog)
    return render(request, 'core/program_form.html', {'form': form, 'title': f'Edit Program: {prog.name}'})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def term_list_view(request):
    terms = Term.objects.all().order_by('-start_date')
    return render(request, 'core/term_list.html', {'terms': terms})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def term_create_view(request):
    if request.method == 'POST':
        form = TermForm(request.POST)
        if form.is_valid():
            term = form.save()
            log_audit(request, 'CREATE', 'Term', term.pk, f"Created term {term.name}")
            messages.success(request, f"Term {term.name} created successfully.")
            return redirect('core:term_list')
    else:
        form = TermForm()
    return render(request, 'core/term_form.html', {'form': form, 'title': 'Create Academic Term'})


@role_required(ROLE_PRINCIPAL, ROLE_ACCOUNTANT)
def term_set_current_view(request, pk):
    term = get_object_or_404(Term, pk=pk)
    term.is_current = True
    term.save()
    log_audit(request, 'UPDATE', 'Term', term.pk, f"Set term {term.name} as current active term.")
    messages.success(request, f"Term {term.name} is now marked as the current term.")
    return redirect('core:term_list')


# ==============================================================================
# AUDIT LOG VIEW (Principal Only)
# ==============================================================================

@principal_required
def audit_log_view(request):
    """
    View complete system audit logs with filters for action, user, and date range.
    Principal access only.
    """
    action = request.GET.get('action', '')
    user_id = request.GET.get('user', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    query = request.GET.get('q', '').strip()

    logs = AuditLog.objects.select_related('user').all()

    if action:
        logs = logs.filter(action=action)
    if user_id:
        logs = logs.filter(user_id=user_id)
    if date_from:
        logs = logs.filter(timestamp__date__gte=date_from)
    if date_to:
        logs = logs.filter(timestamp__date__lte=date_to)
    if query:
        logs = logs.filter(
            Q(detail__icontains=query) |
            Q(model_name__icontains=query) |
            Q(object_id__icontains=query)
        )

    paginator = Paginator(logs, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    users = User.objects.filter(is_active=True).order_by('username')
    action_choices = AuditLog.ACTION_CHOICES

    context = {
        'page_obj': page_obj,
        'users': users,
        'action_choices': action_choices,
        'action': action,
        'user_id': user_id,
        'date_from': date_from,
        'date_to': date_to,
        'query': query,
    }
    return render(request, 'core/audit_log.html', context)


# ==============================================================================
# ERROR HANDLERS
# ==============================================================================

def custom_permission_denied_view(request, exception=None):
    """Custom 403 Forbidden handler."""
    return render(request, '403.html', status=403)


def custom_not_found_view(request, exception=None):
    """Custom 404 Not Found handler."""
    return render(request, '404.html', status=404)


def custom_server_error_view(request):
    """Custom 500 Server Error handler."""
    return render(request, '500.html', status=500)
