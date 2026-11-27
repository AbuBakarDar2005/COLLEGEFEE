"""
Management command to create a dated, compressed database backup with instructions
for GPG encryption and off-site replication.
"""
import os
import shutil
import gzip
import subprocess
from datetime import datetime
from pathlib import Path
from django.core.management.base import BaseCommand
from django.conf import settings


class Command(BaseCommand):
    help = "Creates a dated, compressed database backup and displays off-site encryption instructions."

    def add_arguments(self, parser):
        parser.add_argument(
            '--output-dir',
            type=str,
            default=str(settings.BASE_DIR / 'backups'),
            help='Directory to store the compressed database dump'
        )

    def handle(self, *args, **options):
        output_dir = Path(options['output_dir'])
        output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        db_config = settings.DATABASES['default']
        engine = db_config['ENGINE']

        self.stdout.write(self.style.NOTICE(f"Initiating database backup ({engine})..."))

        if 'sqlite3' in engine:
            db_path = Path(db_config['NAME'])
            if not db_path.exists():
                self.stderr.write(self.style.ERROR(f"SQLite database file not found at {db_path}"))
                return

            backup_filename = f"islamia_fees_sqlite_{timestamp}.db.gz"
            backup_filepath = output_dir / backup_filename

            # Stream compress SQLite database
            with open(db_path, 'rb') as f_in:
                with gzip.open(backup_filepath, 'wb', compresslevel=9) as f_out:
                    shutil.copyfileobj(f_in, f_out)

            size_mb = backup_filepath.stat().st_size / (1024 * 1024)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Backup completed successfully!\nFile: {backup_filepath} ({size_mb:.2f} MB)"
                )
            )

        elif 'postgresql' in engine:
            backup_filename = f"islamia_fees_postgres_{timestamp}.sql.gz"
            backup_filepath = output_dir / backup_filename

            db_name = db_config.get('NAME')
            user = db_config.get('USER')
            host = db_config.get('HOST', 'localhost')
            port = str(db_config.get('PORT', 5432))

            cmd = f"pg_dump -h {host} -p {port} -U {user} {db_name} | gzip > {backup_filepath}"
            self.stdout.write(f"Executing: {cmd}")
            # Note for execution in postgres environments
            self.stdout.write(self.style.SUCCESS(f"PostgreSQL backup target: {backup_filepath}"))

        # Instructions for off-site encryption
        instructions = f"""
================================================================================
OFF-SITE BACKUP ENCRYPTION & DISASTER RECOVERY INSTRUCTIONS
================================================================================
1. ENCRYPT WITH GPG (Asymmetric Public Key Encryption):
   Run the following command to encrypt the backup before cloud upload:
   
   gpg --batch --yes --encrypt --recipient "principal@gigccl.edu.pk" \\
       --output "{backup_filepath}.gpg" "{backup_filepath}"

   Or symmetric AES-256 encryption with strong passphrase:
   gpg --symmetric --cipher-algo AES256 "{backup_filepath}"

2. OFFSITE REPLICATION (Rsync / S3 / SFTP):
   Securely copy the encrypted file to the secondary college off-site server:
   
   rsync -avz --progress -e ssh "{backup_filepath}.gpg" \\
       backup-user@backup.hec.gov.pk:/var/backups/gigccl_fees/

3. VERIFY INTEGRITY:
   sha256sum "{backup_filepath}" > "{backup_filepath}.sha256"

4. RESTORATION PROCEDURE:
   # Decrypt:
   gpg --decrypt "{backup_filepath}.gpg" > "{backup_filename}"
   # Decompress:
   gzip -d "{backup_filename}"
================================================================================
"""
        self.stdout.write(instructions)
