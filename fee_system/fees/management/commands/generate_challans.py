"""
Management command to generate fee challans for a program/semester/term.
"""
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from core.models import Program, Term
from fees.services import bulk_generate_challans


class Command(BaseCommand):
    help = "Generates class fee challans in bulk from the command line."

    def add_arguments(self, parser):
        parser.add_argument('--program', type=str, required=True, help='Program code (e.g. BSCS)')
        parser.add_argument('--semester', type=int, required=True, help='Semester number (1-8)')
        parser.add_argument('--term', type=str, required=False, help='Term name (e.g. "Fall 2026")')
        parser.add_argument('--due-days', type=int, default=15, help='Days from today until due date')

    def handle(self, *args, **options):
        prog_code = options['program'].upper()
        sem = options['semester']
        term_name = options.get('term')
        due_days = options.get('due_days', 15)

        program = Program.objects.filter(code=prog_code).first()
        if not program:
            raise CommandError(f"Program with code '{prog_code}' not found.")

        if term_name:
            term = Term.objects.filter(name__iexact=term_name).first()
            if not term:
                raise CommandError(f"Term '{term_name}' not found.")
        else:
            term = Term.objects.filter(is_current=True).first()
            if not term:
                raise CommandError("No current term found. Please specify --term.")

        due_date = timezone.now().date() + timedelta(days=due_days)

        self.stdout.write(f"Generating challans for {program.name} Semester {sem} ({term.name}), Due: {due_date}...")
        result = bulk_generate_challans(program, sem, term, due_date)

        if 'error' in result:
            self.stderr.write(self.style.ERROR(result['error']))
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Done! Created: {result['created_count']}, Skipped (live challan exists): {result['skipped_count']}"
                )
            )
