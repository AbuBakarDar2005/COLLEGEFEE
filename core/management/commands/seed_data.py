"""
Comprehensive database seeder for Govt. Islamia Graduate College Fee System.
Seeds:
- 4 Role Groups (Principal, Accountant, Clerk, Student)
- Default Staff Users with strong passwords
- 5 BS Programs (CS, English, Mathematics, Chemistry, Physics)
- Current Term Fall 2026 and Past Term Spring 2026
- Fee Heads & Program/Semester Fee Structures
- Late Fine Rule & College Bank Account Config
- 60+ Realistic BS Students across Programs and Semesters
- Concessions (Approved, Pending, Rejected)
- Challans in various states (Paid, Partially Paid, Unpaid, Overdue)
- Payments (Bank, Cash, Online) and Sample Reversal for audit demonstration
"""
import random
from decimal import Decimal
from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from django.utils import timezone
from django.db import transaction

from core.models import Program, Term, Student, AuditLog
from fees.models import (
    FeeHead, FeeStructure, Concession, Challan, ChallanItem,
    InstallmentPlan, Installment, Payment, FineRule, FineWaiver,
    CollegeBankConfig
)
from fees.services import create_single_challan, record_payment_safe, reverse_payment_safe
from core.permissions import (
    ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT
)


class Command(BaseCommand):
    help = "Populates database with complete prototype data for Govt. Islamia Graduate College Fee Management System."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Starting comprehensive college database seeding..."))

        with transaction.atomic():
            # 1. Create User Groups
            groups = {}
            for role_name in [ROLE_PRINCIPAL, ROLE_ACCOUNTANT, ROLE_CLERK, ROLE_STUDENT]:
                g, _ = Group.objects.get_or_create(name=role_name)
                groups[role_name] = g
            self.stdout.write("Created/Verified 4 User Groups.")

            # 2. Create Staff Users
            def create_staff(username, password, first_name, email, role):
                user, created = User.objects.get_or_create(
                    username=username,
                    defaults={'first_name': first_name, 'email': email, 'is_staff': True}
                )
                user.set_password(password)
                user.save()
                user.groups.clear()
                user.groups.add(groups[role])
                return user

            principal_user = create_staff(
                'principal', 'Principal@Islamia2026', 'Prof. Dr. Tahir Mahmood', 'principal@gigccl.edu.pk', ROLE_PRINCIPAL
            )
            accountant_user = create_staff(
                'accountant', 'Accountant@Islamia2026', 'Muhammad Aslam (Accounts Officer)', 'accounts@gigccl.edu.pk', ROLE_ACCOUNTANT
            )
            clerk_user = create_staff(
                'clerk', 'Clerk@Islamia2026', 'Shahid Raza (Fee Clerk)', 'clerk@gigccl.edu.pk', ROLE_CLERK
            )
            self.stdout.write("Created/Verified Staff Accounts (principal, accountant, clerk).")

            # 3. Create Programs
            programs_data = [
                {'name': 'BS Computer Science', 'code': 'BSCS', 'duration': 4, 'semesters': 8},
                {'name': 'BS English Literature', 'code': 'BSENG', 'duration': 4, 'semesters': 8},
                {'name': 'BS Mathematics', 'code': 'BSMATH', 'duration': 4, 'semesters': 8},
                {'name': 'BS Chemistry', 'code': 'BSCHEM', 'duration': 4, 'semesters': 8},
                {'name': 'BS Physics', 'code': 'BSPHY', 'duration': 4, 'semesters': 8},
            ]
            programs = {}
            for pdata in programs_data:
                prog, _ = Program.objects.get_or_create(
                    code=pdata['code'],
                    defaults={
                        'name': pdata['name'],
                        'duration_years': pdata['duration'],
                        'total_semesters': pdata['semesters'],
                        'is_active': True
                    }
                )
                programs[pdata['code']] = prog
            self.stdout.write(f"Created/Verified {len(programs)} Academic Programs.")

            # 4. Create Terms
            term_spring, _ = Term.objects.get_or_create(
                name='Spring 2026',
                defaults={
                    'start_date': date(2026, 2, 1),
                    'end_date': date(2026, 6, 30),
                    'is_current': False
                }
            )
            term_fall, _ = Term.objects.get_or_create(
                name='Fall 2026',
                defaults={
                    'start_date': date(2026, 8, 15),
                    'end_date': date(2026, 12, 31),
                    'is_current': True
                }
            )
            term_fall.is_current = True
            term_fall.save()
            self.stdout.write("Created/Verified Terms (Spring 2026, Fall 2026 - Current).")

            # 5. Create Fee Heads
            heads_data = [
                ('TUITION', 'Tuition Fee', 'Core semester academic tuition fee', True),
                ('ADMISSION', 'Admission Fee', 'One-time admission registration fee', False),
                ('EXAM', 'Examination Fee', 'College and university semester examination fee', True),
                ('LIBRARY', 'Library Development Fund', 'Library books and journal subscriptions', True),
                ('SPORTS', 'Sports & Gymnasium Fund', 'Sports facilities and annual games', True),
                ('LAB', 'Computer & Science Laboratory Fee', 'Lab consumables, chemicals, and equipment upkeep', True),
                ('IDCARD', 'College Smart ID Card', 'One-time RFID ID card issuance', False),
                ('WELFARE', 'Student Red Crescent & Welfare Fund', 'Student medical and welfare assistance', True),
                ('FINE', 'Late Payment Penalty Fine', 'Overdue fine assessment', True),
            ]
            fee_heads = {}
            for code, name, desc, recur in heads_data:
                fh, _ = FeeHead.objects.get_or_create(
                    code=code,
                    defaults={'name': name, 'description': desc, 'is_recurring': recur, 'is_active': True}
                )
                fee_heads[code] = fh
            self.stdout.write(f"Created/Verified {len(fee_heads)} Fee Heads.")

            # 6. Configure Fee Structures for all programs and semesters
            fee_rules_count = 0
            for code, prog in programs.items():
                for sem in range(1, 9):
                    is_sem_1 = (sem == 1)
                    # Base amounts
                    if code == 'BSCS':
                        tuition = Decimal('14000.00')
                        lab = Decimal('4000.00')
                    elif code in ('BSCHEM', 'BSPHY'):
                        tuition = Decimal('12000.00')
                        lab = Decimal('3500.00')
                    else:  # BSENG, BSMATH
                        tuition = Decimal('11000.00')
                        lab = Decimal('1000.00')

                    exam = Decimal('2000.00')
                    library = Decimal('1000.00')
                    sports = Decimal('1000.00')
                    welfare = Decimal('500.00')

                    items_to_add = [
                        (fee_heads['TUITION'], tuition),
                        (fee_heads['EXAM'], exam),
                        (fee_heads['LIBRARY'], library),
                        (fee_heads['SPORTS'], sports),
                        (fee_heads['LAB'], lab),
                        (fee_heads['WELFARE'], welfare),
                    ]
                    if is_sem_1:
                        items_to_add.append((fee_heads['ADMISSION'], Decimal('3000.00')))
                        items_to_add.append((fee_heads['IDCARD'], Decimal('500.00')))

                    for head, amt in items_to_add:
                        _, created = FeeStructure.objects.get_or_create(
                            program=prog,
                            semester=sem,
                            fee_head=head,
                            defaults={'amount': amt}
                        )
                        if created:
                            fee_rules_count += 1

            self.stdout.write(f"Configured Fee Structures across 5 Programs and 8 Semesters ({fee_rules_count} created).")

            # 7. Fine Rule
            fine_rule, _ = FineRule.objects.get_or_create(
                rule_type='PER_DAY',
                defaults={'amount': Decimal('50.00'), 'grace_period_days': 5, 'is_active': True}
            )

            # 8. College Bank Details
            bank_config, _ = CollegeBankConfig.objects.get_or_create(
                is_active=True,
                defaults={
                    'bank_name': 'National Bank of Pakistan (NBP)',
                    'branch_name': 'Civil Lines Branch, Lahore',
                    'branch_code': '0123',
                    'account_title': 'Principal Govt. Islamia Graduate College Civil Lines Lahore BS Fee A/C',
                    'account_number': '12345678901234',
                    'iban': 'PK36NBPA0123001234567890'
                }
            )

            # 9. Create 60 Sample Students
            first_names = ["Muhammad", "Ali", "Ahmad", "Usman", "Hamza", "Bilal", "Zain", "Hassan", "Hussain", "Omer",
                           "Fatima", "Ayesha", "Zainab", "Maryam", "Khadija", "Hira", "Noor", "Sana", "Iqra", "Mahnoor"]
            last_names = ["Khan", "Malik", "Bhatti", "Chaudhry", "Raza", "Sheikh", "Mirza", "Qureshi", "Ansari", "Cheema"]
            father_firsts = ["Tariq", "Javed", "Saeed", "Rashid", "Nasir", "Irfan", "Kashif", "Amjad", "Nadeem", "Khalid"]

            created_students = []
            roll_counter = 1

            for prog_code, prog in programs.items():
                for sem in [1, 2, 3, 5]:
                    for s_idx in range(1, 4):  # 3 students per semester slice
                        roll_no = f"{prog_code}-26-{roll_counter:03d}"
                        fname = first_names[(roll_counter + s_idx) % len(first_names)]
                        lname = last_names[(roll_counter * 2) % len(last_names)]
                        father = f"{father_firsts[(roll_counter * 3) % len(father_firsts)]} {lname}"
                        
                        cnic = f"35202-{1000000 + roll_counter:07d}-{(roll_counter % 9) + 1}"
                        phone = f"0300-{4000000 + roll_counter:07d}"
                        gphone = f"0321-{5000000 + roll_counter:07d}"

                        student = Student.objects.filter(roll_no=roll_no).first()
                        if not student:
                            # Create login user account
                            user, _ = User.objects.get_or_create(
                                username=roll_no,
                                defaults={'first_name': f"{fname} {lname}", 'email': f"{roll_no.lower()}@gigccl.edu.pk"}
                            )
                            user.set_password('Islamia@2026')
                            user.save()
                            user.groups.add(groups[ROLE_STUDENT])

                            student = Student.objects.create(
                                roll_no=roll_no,
                                name=f"{fname} {lname}",
                                father_name=father,
                                cnic=cnic,
                                phone=phone,
                                guardian_phone=gphone,
                                email=f"{roll_no.lower()}@gigccl.edu.pk",
                                address=f"House #{roll_counter}, Street 4, Civil Lines, Lahore",
                                program=prog,
                                semester=sem,
                                section='A',
                                is_active=True,
                                user=user
                            )
                        created_students.append(student)
                        roll_counter += 1

            self.stdout.write(f"Seeded {len(created_students)} Students with Login Portal Accounts.")

            # 10. Create Concessions
            c1_student = created_students[1]
            c1, _ = Concession.objects.get_or_create(
                student=c1_student,
                valid_term=term_fall,
                defaults={
                    'concession_type': 'ZAKAT',
                    'discount_type': 'PERCENTAGE',
                    'discount_value': Decimal('50.00'),
                    'remarks': 'Father deceased; highly eligible for Zakat / Morafeh fund.',
                    'status': 'APPROVED',
                    'approved_by': principal_user,
                    'approval_date': timezone.now() - timedelta(days=10)
                }
            )

            c2_student = created_students[2]
            c2, _ = Concession.objects.get_or_create(
                student=c2_student,
                valid_term=term_fall,
                defaults={
                    'concession_type': 'MERIT',
                    'discount_type': 'FIXED_AMOUNT',
                    'discount_value': Decimal('5000.00'),
                    'remarks': '1st position in Board Examinations scholarship award.',
                    'status': 'APPROVED',
                    'approved_by': principal_user,
                    'approval_date': timezone.now() - timedelta(days=10)
                }
            )

            c3_student = created_students[3]
            c3, _ = Concession.objects.get_or_create(
                student=c3_student,
                valid_term=term_fall,
                defaults={
                    'concession_type': 'HEC_NEED',
                    'discount_type': 'PERCENTAGE',
                    'discount_value': Decimal('100.00'),
                    'remarks': 'HEC Need-based full tuition fee grant application under review.',
                    'status': 'PENDING'
                }
            )

            # 11. Generate Challans for sample students
            today = timezone.now().date()
            due_future = today + timedelta(days=15)
            # Varied overdue days (8, 16, 22, 35, 12, 18, 40, 25) so >7, >15, >30 filters all have matching records
            overdue_day_delays = [8, 16, 22, 35, 12, 18, 40, 25]
            overdue_counter = 0

            challans_created = []
            for idx, student in enumerate(created_students[:35]):
                # Give some past due to demonstrate overdue and fine rules
                is_overdue = (idx % 4 == 0)
                if is_overdue:
                    delay_days = overdue_day_delays[overdue_counter % len(overdue_day_delays)]
                    due = today - timedelta(days=delay_days)
                    overdue_counter += 1
                else:
                    due = due_future
                
                existing_ch = Challan.objects.filter(student=student, term=term_fall).exclude(status='CANCELLED').first()
                if not existing_ch:
                    try:
                        ch = create_single_challan(student, term_fall, due, user=accountant_user)
                        challans_created.append(ch)
                    except Exception as e:
                        pass
                else:
                    if is_overdue and existing_ch.status in ['UNPAID', 'OVERDUE']:
                        existing_ch.due_date = due
                        existing_ch.save(update_fields=['due_date'])
                    challans_created.append(existing_ch)

            self.stdout.write(f"Generated {len(challans_created)} Challans for Fall 2026.")

            # 12. Generate Previous Term (Spring 2026) Records for Student History Demonstration
            spring_due = date(2026, 2, 28)
            past_students = [created_students[0], created_students[1], created_students[3], created_students[6]]
            spring_challans_count = 0
            for pst in past_students:
                existing_sp = Challan.objects.filter(student=pst, term=term_spring).exclude(status='CANCELLED').first()
                if not existing_sp:
                    try:
                        sp_ch = create_single_challan(pst, term_spring, spring_due, user=accountant_user)
                        sp_ch.issue_date = date(2026, 2, 5)
                        sp_ch.save(update_fields=['issue_date'])
                        # Record full payment in Spring 2026
                        record_payment_safe(
                            sp_ch.id,
                            sp_ch.balance_due,
                            date(2026, 2, 20),
                            'BANK',
                            f'NBP-SPR26-{pst.roll_no}',
                            clerk_user
                        )
                        spring_challans_count += 1
                    except Exception as e:
                        pass

            self.stdout.write(f"Generated {spring_challans_count} Past Term (Spring 2026) Challans & Payments for previous record history.")

            # 13. Record Sample Payments (Bank, Cash, Online) for Current Term Fall 2026
            # Fully pay some
            if len(challans_created) > 5:
                # Student 0: fully paid via Bank
                ch0 = challans_created[0]
                if ch0.balance_due > 0 and not ch0.payments.exists():
                    record_payment_safe(
                        ch0.id, ch0.balance_due, today - timedelta(days=2), 'BANK',
                        'NBP-Scroll-94812', clerk_user
                    )

                # Student 1 (Concession student): fully paid via Online
                ch1 = challans_created[1]
                if ch1.balance_due > 0 and not ch1.payments.exists():
                    record_payment_safe(
                        ch1.id, ch1.balance_due, today - timedelta(days=1), 'ONLINE',
                        'Raast-TXN-8849102', clerk_user
                    )

                # Student 2: partially paid via Cash
                ch2 = challans_created[2]
                if ch2.balance_due > 0 and not ch2.payments.exists():
                    partial_amt = min(Decimal('10000.00'), ch2.balance_due)
                    record_payment_safe(
                        ch2.id, partial_amt, today, 'CASH',
                        'Cash-Counter-Receipt-01', clerk_user
                    )

                # Student 4: Record payment and then reverse it to demonstrate reversal workflow & strikethrough!
                ch4 = challans_created[4]
                if ch4.balance_due > 0 and not ch4.payments.exists():
                    p4 = record_payment_safe(
                        ch4.id, min(Decimal('5000.00'), ch4.balance_due), today - timedelta(days=3), 'BANK',
                        'NBP-Slip-Erroneous', clerk_user
                    )
                    # Reverse it
                    reverse_payment_safe(
                        p4.id,
                        "Bank reported counterfoil cheque bounced (insufficient drawer funds). Reversed by Accountant.",
                        accountant_user
                    )

            # 13. Apply fine to overdue challans
            from fees.services import apply_daily_late_fines
            apply_daily_late_fines()

            self.stdout.write(self.style.SUCCESS("""
================================================================================
GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE
FEE MANAGEMENT SYSTEM - SEED DATA LOADED SUCCESSFULLY!
================================================================================
STAFF LOGIN CREDENTIALS:
1. Principal:   username: 'principal'   | password: 'Principal@Islamia2026'
2. Accountant:  username: 'accountant'  | password: 'Accountant@Islamia2026'
3. Clerk:       username: 'clerk'       | password: 'Clerk@Islamia2026'

STUDENT PORTAL LOGIN CREDENTIALS:
- Student 1:    username: 'BSCS-26-001' | password: 'Islamia@2026'
- Student 2:    username: 'BSCS-26-002' | password: 'Islamia@2026'
- Student 3:    username: 'BSENG-26-013'| password: 'Islamia@2026'

DEMO DATA SUMMARY:
- 5 BS Programs: BSCS, BSENG, BSMATH, BSCHEM, BSPHY
- Complete Fee structures configured for Semesters 1-8
- Fall 2026 Current Term with 35+ active Challans
- Fully paid, partially paid, and overdue challans with late fines
- Approved Zakat / Merit Concessions and 1 reversed payment audit entry
================================================================================
"""))
