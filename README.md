# POCA-Nova Checklist

A Django web app for reviewing the PO/CA, NOVA and Case Desk workflow on a computer or mobile browser. It starts with fictional records. Use fictional data for all testing.

## Deploy on Render

1. Extract the ZIP. Create a new GitHub repository, preferably private, and push the contents of the extracted folder. The repository root should contain `render.yaml`, `manage.py` and `requirements.txt`.
2. In Render, choose **New → Blueprint**, connect the repository and choose its branch. Render reads `render.yaml` and proposes a Free web service and a Free PostgreSQL database in Singapore.
3. Set `DEMO_PASSWORD` to a private password of at least 12 characters when prompted. It is the initial password for all demo usernames. The blueprint generates `SECRET_KEY` and passes the database connection internally.
4. Apply the Blueprint and open the web service URL once the first deployment is Live. Check `/healthz/` for a database connectivity check.

Render allows one active Free Postgres database per workspace. If the workspace already has one, use a workspace with a free slot for this Blueprint. Free Postgres expires after 30 days and a Free web service can sleep after 15 minutes without traffic. PostgreSQL retains demo changes across web-service restarts while the database is active.

The startup script runs migrations. It seeds fictional accounts and records only when `SEED_DEMO=1`. Changing `DEMO_PASSWORD` after initialization does not change existing passwords. An Admin can change them individually under Administration → Users.

## Demo accounts

| Role | Usernames |
| --- | --- |
| Administrators | `admin1`, `admin2`, `admin3` |
| Director | `director` |
| Circle users | `acc`, `ahtc`, `amlc`, `cbc`, `ccc` |
| Case Desk | `desk1`, `desk2` |

## Try the workflow

1. Sign in as `acc`. Select **Submit PO / CA**, choose a sample FIR and enter a fictional name. The record appears in **My Requests** as Pending.
2. Sign in as `admin1` and open **Approval queue**. Open the pending record, choose **Approve** and save. You can also test **Return for correction** using another submission.
3. Sign in as `director` to view the aggregate **Arrest report** and apply a circle or date range.
4. Sign in as `desk1` or `desk2`. Create or open a FIR case. Pick a circle and optionally an officer from that circle, save the assignment and add a follow-up entry. Both actions appear in the case history.
5. Sign in as an Admin or Circle User to add an alert in **NOVA alerts**. Choose **Arrest details** when there is an arrest to report.

## Local preview

Use Python 3.12.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash start.sh
```

Open http://127.0.0.1:8000. Local mode uses SQLite and the initial password `PocaLocalDemo2026!` unless `DEMO_PASSWORD` is set.

## Install the web app

Open the site's HTTPS URL on your phone or desktop. In Chrome or Edge, choose
**Install app** where supported. On iPhone, open the site in Safari and use
**Share → Add to Home Screen**. The installed app uses the same sign-in and
requires a connection to the server.

Django Administration opens at `/admin/` for Admin accounts. The web app
continues to open at `/`.

## Demo scope

This release includes the responsive web app, encrypted workbook registers, manual NOVA entries, CMS Case Search (read-only test adapter), and synthetic seed data. Importing the original office Excel workbook and Oracle production deployment remain separate controlled tasks. MFA is deferred to the Oracle rollout.

## Role dashboards

| Role | Available screens |
| --- | --- |
| Director | Read-only dashboard, reports and read-only registers. If a circle is assigned, register rows are limited to that circle; otherwise all circles are visible |
| Case Desk | FIR list, assignments and follow-up entries, plus read-only registers. If a circle is assigned, only that circle's workbook rows are visible |
| Circle User | Only the assigned circle's FIR cases and register rows, plus the user's own PO / CA submissions |
| Admin | All registers and FIR cases, approval queue, NB integration and Django Administration; may edit all registers |

PO / CA, NOVA, IB–FIA, miscellaneous, commitments and NB records open as lists with individual entry forms. Authorized users can remove entries from active lists and reports. Removed entries and their audit history are retained in the database. The replacement uses the existing encrypted register data and retains audit entries and revision checking. Existing PO / CA submissions continue to use the approval queue.

Circle cards show PO and CA counts for at-large records, arrests, missing CNICs, and net NOVA alerts. Selecting a circle updates the report scope. Selecting a status opens that circle’s report. The Director can also open a single report from the sidebar or a chart. Circle and date filters carry across report views. Export buttons download the selected report, or all five reports from Overview. The Director's report uses arrest dates for arrests, alert dates for NOVA net alerts, and current status for at-large totals. If a date filter is applied, undated arrests are excluded and counted separately on the report. The report uses the PO / CA and NOVA registers and includes approved submissions without a matching PO / CA register entry. The data-entry forms have optional arrest details for source, type, outcome, remand, airport hit, bail and challan. Historical details are counted when recorded.

Exports apply the current view's access and filters. Workbook access is enforced server-side in HTML lists, API responses, summaries and exports: assigned-circle accounts cannot retrieve other circles by changing URL parameters or API requests. Director and Case Desk register access is read-only; Circle Users can edit only their assigned circle; Admin can edit all circles. This update has no new database migration.

## External CMS search (temporary AMS test adapter)

The CMS Case Search page is a separate read-only integration point. Configure `CMS_API_BASE_URL`, `CMS_API_TOKEN` and optionally `CMS_SEARCH_PATH` in the service environment. The default path is `/api/appointments/`. Use only the separate AMS Render test instance for this adapter; do not point it at Oracle production because the AMS appointments GET view can trigger overdue appointment settlement. The adapter sends GET requests only and does not write to AMS or CMS. Admin editing is not enabled until an official authorized CMS write API is supplied.

For local validation, set the encryption key and run `python manage.py check` and `python manage.py test registry`.

### Personal account settings (AMS-style)

The top-right account menu is available to every existing application role, including superusers. It opens the profile and password change pages or signs out. Users may upload/remove their own JPEG/PNG/WebP picture (5 MB input limit, resized to 512 px maximum, re-encoded without image metadata). The image is served only to the authenticated account itself and stored in the database so it survives Render's ephemeral filesystem. Dark, Light and Slate teal settings are persisted per account and updated without reloading the page. Password changes require the existing password, matching new passwords and the configured minimum length, and retain the current authenticated session. None of these endpoints alter role or circle assignments.

For an existing installation, install the updated requirements, run `python manage.py migrate` (migration `0003_account_settings` creates a separate table), and run `python manage.py collectstatic --noinput`. No reseeding is necessary. To test the changes run `python manage.py test registry.test_account registry.test_workspace registry.test_exports`.

## Required database encryption key (new in this release)

Before any migration, start, or test, install requirements and provide a **persistent, privately backed-up Fernet key**. Never use the AMS key for POCA or put it in Git, screenshots, or the project ZIP. The key is not stored in the database or generated at each boot. For a new POCA encryption installation only, generate the key once on your own machine:

```bash
python -m pip install -r requirements.txt
umask 077
if [ ! -e "$HOME/.poca-encryption-key" ]; then
  python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())' > "$HOME/.poca-encryption-key"
fi
chmod 600 "$HOME/.poca-encryption-key"
export ENCRYPTION_KEY="$(cat "$HOME/.poca-encryption-key")"
```

For an already encrypted installation, restore the original key instead of generating a new one. Back it up separately from the database in approved secure storage. Loss of the key means loss of readable encrypted data. Do not change it in the environment as a rotation procedure: key rotation requires a dedicated offline data re-encryption and blind-index rebuild, not implemented here.

Stop the app and take a protected database backup **before** applying migration `0004_encrypt_confidential_data`. On local SQLite, copy the database only after all writers have stopped (use SQLite's backup API if WAL is in use); on PostgreSQL, take a verified pg_dump backup. Migration 0004 transforms existing records, including deleted workbook rows and existing profile pictures, preserving IDs and permissions. It is intentionally irreversible; rollback requires restoring the old application and the pre-migration database together. Run in a maintenance window; test on a copy before applying to real records. Old backups, PostgreSQL WAL, old SQLite pages, replicas, logs and previously exported reports may still contain plaintext; protect or securely retire them per office policy. Migration does not guarantee physical erasure of old plaintext.

```bash
python manage.py migrate
python manage.py verify_encryption
python manage.py check
python manage.py collectstatic --noinput
python manage.py runserver 127.0.0.1:8000
```

On Render, set `ENCRYPTION_KEY` in the service's Environment to the same original key before deployment. Do not replace the Django `SECRET_KEY` with this key. Existing accounts do not need reseeding. Startup now checks encryption and only creates fictional demo accounts when `SEED_DEMO=1` is explicitly configured. For a brand new local demo, use `python manage.py seed_demo` and optionally `python manage.py seed_workspace_demo` after migration and verification.

Coverage: every SheetRow.values payload (including all input cells in all workbook registers), legacy case FIR/title, officer name, PO/CA name/notes, case history text, review reasons, NOVA alert number/follow-up, and uploaded profile photo. Uses Fernet authenticated encryption (AES-128-CBC with HMAC-SHA256). HMAC blind indexes retain exact duplicate constraints for FIR within a circle and alert number globally; identical identifiers can be correlated through those indexes. IDs, roles, circle scopes, status/category/approval metadata, dates and timestamps in legacy tables, boolean flags, revision/audit metadata, usernames and other Django auth/session data are not encrypted by this layer. Django passwords remain password hashes, never reversible ciphertext. This is field encryption, not whole-database/disk encryption. Exports remain readable for authorized users. Search on legacy encrypted text now filters the permitted rows in Python; encrypted names/FIRs are not directly sortable/searchable in SQL. Dropdowns use circle then ID order. Existing reports sort decrypted values. This may be slower on very large legacy registers. Do not use raw SQL or bulk operations to modify encrypted identifiers; use ordinary model save with the same key.

Runtime verification: `python manage.py test registry.test_encryption registry.test_account registry.test_workspace registry.test_exports`. This ZIP was syntax-checked and cryptography primitives checked, but the packaging environment did not have Django and could not install it. Full Django migrations and PostgreSQL/SQLite integration tests must be run locally on a copy before production.
