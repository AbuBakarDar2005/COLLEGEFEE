# Govt. Islamia Graduate College, Civil Lines, Lahore
## BS Department — Fee Management System

A secure, enterprise-grade, concurrency-safe **Fee Management System** built with **Django 5.x / Python 3.12+**, tailored for the BS Programs Department of **Govt. Islamia Graduate College, Civil Lines, Lahore, Pakistan**.

---

## 🏛️ Institution Overview & Scale
- **Institution:** Govt. Islamia Graduate College, Civil Lines, Lahore (Established 1907)
- **Department:** BS Programs Department (4-Year BS Degrees)
- **Target Scale:** 500+ Students, 5+ BS Programs (*BS Computer Science, BS English, BS Mathematics, BS Chemistry, BS Physics*), Semesters 1 to 8.
- **Currency:** Pakistani Rupee (PKR / Rs.)
- **Bank Details:** Bank of Punjab (BOP), Central Model Branch, Lahore

---

## 🚀 Key Features

1. **Student Management & Bulk CSV Import:**
   - Search by College Roll No, Student Name, CNIC, and filter by Program / Semester.
   - Pakistani CNIC validation (`35202-1234567-1`) and mobile format checking.
   - Bulk CSV Import with validation and line-by-line error reports.
   - Automatic generation of Student Portal user logins.

2. **Fee Structures with Historical Freeze:**
   - Head-wise amounts configured by Program and Semester (Tuition, Admission, Exam, Library, Sports, Lab, ID Card, etc.).
   - **Historical Integrity:** Updating fee structure rates *never* mutates previously issued challans; challans snapshot line items into `ChallanItem`.

3. **High-Performance Bulk Challan Generation:**
   - Generates fee challans for a whole class (100+ students) in under 2 seconds using atomic `bulk_create`.
   - Skips students who already have an active live challan.
   - Database constraint ensures **strictly one live challan per student per term**.
   - Automatically applies Principal-approved concessions.

4. **A4 3-Copy Counterfoil Challan PDF:**
   - Standard Pakistani layout with 3 side-by-side counterfoils: **Bank Copy**, **College Copy**, and **Student Copy**, with dashed cutting lines.
   - College header, unique challan number, configurable college bank details (NBP Civil Lines), itemized heads, concessions, late fine, total in numbers and words.
   - Embedded **Code128 Barcode** and dynamic **QR Code** for instant bank counter verification.
   - Batch class printing into a single combined PDF.

5. **Concurrency-Safe Payment Recording:**
   - Real-time search by Challan No or Roll No.
   - Prevents overpayment even when two staff members enter payments at the exact same millisecond using **database row-locking (`select_for_update()`)** inside atomic transactions.
   - Partial payment support.
   - Generates official Payment Receipt PDF with a unique receipt number (`REC-YYYYMMDD-XXXX`).

6. **Accountant-Only Payment Reversal:**
   - Clerks and unauthorized staff cannot reverse transactions.
   - Mandatory reversal reason recorded in the tamper-evident `AuditLog`.
   - Payments are **never hard-deleted**; reversed payments remain visible with a strikethrough and audit badge, and challan dues are restored.

7. **Late Fines & Principal Waivers:**
   - Daily management command (`python manage.py apply_late_fines`) adds fines once grace days expire.
   - Principal fine waiver workflow with recorded reasons.

8. **Installment Plans:**
   - Split challans into 2 to 4 parts with separate due dates and tracking.
   - Requires Principal authorization.

9. **Bank Statement Reconciliation Engine:**
   - Upload daily CSV bank statement.
   - Auto-extracts challan numbers and amounts from raw narrations.
   - Auto-reconciles exact matches and lists mismatches/unmatched lines for manual review.

10. **Student Portal & Previous Records Archive (Strictly Isolated):**
    - Dedicated read-only portal for students with lifetime financial tracking.
    - **Previous Record Access:** Students can inspect all previous semesters' fee records:
      - **Lifetime Overview:** KPI cards showing Lifetime Billed, Lifetime Paid, Net Outstanding Balance, and Official Fee Clearance Status.
      - **Official Fee Clearance & Ledger Statement PDF:** Complete multi-table academic ledger statement containing all past challans, payment history, and verification QR code.
      - **Previous Challans Archive:** Filter and browse all past semester challans with full line-item breakdown modals and downloadable 3-copy Counterfoil Challan PDFs.
      - **Complete Payment Ledger & Receipts:** Complete chronological payment record across all semesters with downloadable official payment receipts.
      - **Scholarships & Concessions History:** Track past and current fee concessions (Zakat, Merit, HEC Need-based).
      - **Installment Plans:** View active and historical installment schedules with due dates.
    - **Security & Privacy:** Students can **never** view or access any other student's information or receipts (enforced via DB query filtering and view authorization checks).

11. **Comprehensive Financial Reports:**
    - Daily Collection Report (Cash vs Bank vs Online)
    - Monthly Collection Report (Day-by-day breakdown)
    - Program-wise & Semester-wise Collection with recovery percentages
    - Head-wise Fee Income Report
    - Concession & Scholarship Audit Report
    - Fee Defaulters & Outstanding Dues Report
    - Day-End Cash Counter & Bank Closing Report
    - **All reports export to both Excel (.xlsx via openpyxl) and PDF (via ReportLab)!**

12. **SMS / WhatsApp Notification Stub:**
    - Clean design stub in `fees.notifications.send_fee_reminder` ready for Pakistani Telco Gateway / WhatsApp Cloud API integration.

13. **Disaster Recovery & Database Backups:**
    - `python manage.py backup_db`: creates dated, compressed dumps with GPG encryption and off-site replication instructions.

---

## 🔒 Security Architecture

| Security Domain | Implementation Details |
|---|---|
| **Password Hashing** | `Argon2PasswordHasher` (via `argon2-cffi`) as primary hasher |
| **Password Policy** | Minimum 10 characters required with complexity validators |
| **Brute-Force Protection** | `django-axes` locks account after **5 failed attempts for 30 minutes** |
| **Session Policy** | Session expires after **4 hours** (`14,400s`); `HttpOnly`, `SameSite=Lax` |
| **Production SSL** | `SECURE_HSTS_SECONDS`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `X_FRAME_OPTIONS=DENY` |
| **Role-Based Access Control** | Strictly enforced on every view using `@role_required` and `RoleRequiredMixin` |
| **Audit Logging** | Tamper-evident `AuditLog` capturing user, action, IP, old/new values, and timestamps |

## 🌐 Live Website & Production Deployment

The system is fully packaged as a public college website with production-grade containerization and Elliptic Curve Cryptography (ECC) SSL:

1. **Public College Web Portal & Homepage (`/`):**
   - Official institutional portal for Govt. Islamia Graduate College, Civil Lines, Lahore.
   - Highlights 4-Year BS Programs (CS, English, Mathematics, Chemistry, Physics), fee schedule breakdown, and department announcements.
   - Direct action buttons to verify challans and sign in to the administrative/student portals.

2. **Online Fee Challan & Dues Verification (`/verify/`):**
   - Public tool allowing students, parents, and bank tellers to verify challan authenticity, outstanding balance, and payment status by entering either the **Challan Number** (e.g. `CH-FALL2026-BSCS1-0001`) or **Student Roll Number** (e.g. `BSCS-26-001`).

3. **Production Docker & Nginx Reverse Proxy Stack:**
   - Multi-container architecture with **Gunicorn 21.x** (multi-threaded `gthread` workers), **PostgreSQL 16**, and **Nginx Reverse Proxy**.
   - Includes **ECC SSL Certificates** (`ECDSA P-256 / secp256r1`) pre-generated in `nginx/ssl/` and `ecc_ssl/` for optimal TLS handshake performance and modern forward secrecy.
   - System health check endpoint at `/health/` for load balancers and container orchestrators.

4. **1-Click Launch Scripts:**
   - **`start_website.bat`**: Double-click Windows launcher that runs migrations, collects static assets, populates demo data, starts the server, and automatically opens `http://127.0.0.1:8000/` in the default browser.
   - **`start_docker.bat` / `start_docker.sh`**: 1-click Docker Compose launcher that builds and runs the full Postgres + Gunicorn + Nginx ECC SSL stack.

---

## 👥 User Roles & Demo Credentials

The database can be seeded out-of-the-box with `python manage.py seed_data`:

| Role | Username | Password | Permissions |
|---|---|---|---|
| **Principal** | `principal` | `Principal@Islamia2026` | View everything, all financial reports, approve concessions & waivers, approve installments, view system audit log. |
| **Accountant** | `accountant` | `Accountant@Islamia2026` | Generate single/bulk challans, record payments, reverse payments, manage fee structures, all financial reports, bank reconciliation. |
| **Clerk** | `clerk` | `Clerk@Islamia2026` | Search students, print challans, record payments. *Cannot reverse payments or change fees.* |
| **Student (BSCS)** | `BSCS-26-001` | `Islamia@2026` | Dedicated Student Portal: view own dues, download challan PDF, view payment history and receipts. |
| **Student (BSENG)** | `BSENG-26-013` | `Islamia@2026` | Student Portal for BS English. |

---

## 🛠️ Installation & Setup Guide

### 1. Prerequisites
- Python 3.12+ (or 3.15)
- Git (optional)
- PostgreSQL (for production; SQLite is configured out-of-the-box for local prototype)

### 2. Setup Virtual Environment & Install Dependencies
```bash
# Navigate to project directory
cd fee_system

# Create and activate virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install required packages
python -m pip install -r requirements.txt
```

### 3. Run Migrations & Load Prototype Data
```bash
# Run database migrations
python manage.py migrate

# Populate programs, fee structures, students, challans, concessions & staff accounts
python manage.py seed_data
```

### 4. Run Development Server
```bash
python manage.py runserver
```
Visit **http://127.0.0.1:8000/** in your browser.

---

## 🧪 Automated Test Suite

Run the comprehensive automated test suite (43 tests covering public website, health check, verification, security, concurrency, roles, bulk generation, reversals, fines, PDF and Excel):

```bash
python manage.py test tests
```

Output:
```
Ran 43 tests in 13.348s
OK
```

---

## 📂 Project Directory Structure

```
fee_system/
├── config/                     # Django project configuration
│   ├── settings.py             # Security, Argon2, Axes, Sessions, Databases
│   ├── urls.py                 # Root URL configuration & 403/404/500 handlers
│   ├── wsgi.py & asgi.py
├── core/                       # Shared academic & student app
│   ├── models.py               # Program, Term, Student, AuditLog
│   ├── permissions.py          # Role definitions & RBAC decorators
│   ├── middleware.py           # LoginRequiredMiddleware & AuditIPMiddleware
│   ├── context_processors.py   # Global college branding & user roles
│   ├── forms.py                # StudentForm, CSVImportForm, LoginForm
│   ├── views.py                # Student CRUD, CSV Import, Audit Log
│   ├── management/commands/    # seed_data, backup_db
├── fees/                       # Fee management app
│   ├── models.py               # FeeHead, FeeStructure, Concession, Challan, Payment...
│   ├── services.py             # Concurrency-safe payments, bulk generation, reversals
│   ├── pdf.py                  # ReportLab 3-copy A4 Challan, Receipt, Reports
│   ├── reconciliation.py       # Bank CSV statement matching engine
│   ├── reports.py              # Openpyxl Excel and PDF report builders
│   ├── notifications.py        # SMS / WhatsApp notification stub
│   ├── forms.py                # Challan, Payment, Concession, Bank forms
│   ├── views.py                # Dashboard, Payments, Reports, Reversals
│   ├── management/commands/    # apply_late_fines, generate_challans
├── templates/                  # Server-rendered Bootstrap 5 responsive templates
│   ├── base.html               # Responsive navigation down to 360px
│   ├── 403.html, 404.html, 500.html
│   ├── axes/lockout.html       # 5-failed-attempts security lockout page
│   ├── core/                   # Student lists, profile, forms, audit log
│   ├── fees/                   # Challans, Payments, Reconciliations, Config
│   ├── fees/reports/           # 6 financial reports with Excel/PDF buttons
│   └── student_portal/         # Dedicated student-only portal
├── static/                     # CSS, JS, styling
├── tests/                      # 31 unit & integration tests
├── requirements.txt            # Dependency specifications
└── README.md                   # Full documentation
```

---

## 📦 Production Deployment (PostgreSQL + SSL)

1. Set `.env` or environment variables:
   ```env
   DEBUG=False
   SECRET_KEY=your-strong-production-secret-key
   ALLOWED_HOSTS=fees.gigccl.edu.pk,127.0.0.1
   DATABASE_URL=postgres://fee_user:yourpassword@localhost:5432/islamia_fees_db
   SECURE_SSL_REDIRECT=True
   SESSION_COOKIE_SECURE=True
   CSRF_COOKIE_SECURE=True
   ```
2. Collect static files:
   ```bash
   python manage.py collectstatic --noinput
   ```
3. Set up daily cron tasks:
   ```cron
   # Daily late fine assessment at midnight:
   1 0 * * * cd /path/to/fee_system && /path/to/venv/bin/python manage.py apply_late_fines

   # Daily compressed backup at 02:00 AM:
   0 2 * * * cd /path/to/fee_system && /path/to/venv/bin/python manage.py backup_db
   ```
4. Run with Gunicorn / Uvicorn behind Nginx reverse proxy.
