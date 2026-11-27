"""
Management command to apply late fines to overdue challans.
Designed to be run via daily cron / task scheduler at 00:01 every night.
"""
from django.core.management.base import BaseCommand
from fees.services import apply_daily_late_fines


class Command(BaseCommand):
    help = "Applies late fee penalties to all overdue fee challans based on active FineRule."

    def handle(self, *args, **options):
        self.stdout.write("Running daily late fee assessment...")
        result = apply_daily_late_fines()
        if result.get('status') == 'success':
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully updated late fines on {result['applied_count']} overdue challans."
                )
            )
        else:
            self.stdout.write(self.style.WARNING(result.get('status', 'Completed with warnings.')))
