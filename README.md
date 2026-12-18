# POCA & NOVA Render Demo

A Django web app for reviewing the PO/CA, NOVA and Case Desk workflow on a computer or mobile browser. It starts with fictional records. Use fictional data for all testing.

## Deploy on Render

1. Extract the ZIP. Create a new GitHub repository, preferably private, and push the contents of the extracted folder. The repository root should contain `render.yaml`, `manage.py` and `requirements.txt`.
2. In Render, choose **New → Blueprint**, connect the repository and choose its branch. Render reads `render.yaml` and proposes a Free web service and a Free PostgreSQL database in Singapore.
3. Set `DEMO_PASSWORD` to a private password of at least 12 characters when prompted. It is the initial password for all demo usernames. The blueprint generates `SECRET_KEY` and passes the database connection internally.
4. Apply the Blueprint and open the web service URL once the first deployment is Live. Check `/healthz/` for a database connectivity check.

Render allows one active Free Postgres database per workspace. If the workspace already has one, use a workspace with a free slot for this Blueprint. Free Postgres expires after 30 days and a Free web service can sleep after 15 minutes without traffic. PostgreSQL retains demo changes across web-service restarts while the database is active.

The startup script runs migrations and seeds the accounts and data on the first start. Later starts preserve existing changes. Changing `DEMO_PASSWORD` after initialization does not change existing passwords. An Admin can change them individually under Administration → Users.

## Demo accounts

| Role | Usernames |
| --- | --- |
| Administrators | `admin1`, `admin2`, `admin3` |
| Director | `director` |
| Circle users | `acc`, `ahtc`, `amlc`, `cbc`, `ccc` |
| Case Desk | `desk1`, `desk2` |

## Try the workflow

1. Sign in as `acc`. Select **Submit PO / CA**, choose a sample FIR and enter a fictional name. The record appears in **My Requests** as Pending.
2. Sign in as `director`. Open **Approval Queue** to view the submission. The PO / CA Register shows approved records.
3. Sign in as `admin1`. Open the pending record, choose **Approve** and save. The record now appears in the approved register and dashboard totals. You can also test **Return for correction** using another submission.
4. Sign in as `desk1` or `desk2`. Create or open a FIR case. Pick a circle and optionally an officer from that circle, save the assignment and add a follow-up entry. Both actions appear in the case history.
5. Browse **NOVA Alerts** and filter Net or Duplicate alerts. Admins can manage the underlying NOVA entries from **Administration**.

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

Django Administration opens at `/admin/` for authorized staff. The web app
continues to open at `/`.

## Demo scope

This release includes the responsive web app, manual NOVA entries through Django Administration and synthetic seed data. Excel migration, native mobile builds, and Oracle production deployment are future work. MFA is deferred to the Oracle rollout.

## Excel-style workspace release

The new Workbook navigation contains DATA POCA (40 columns), MISC DATA (23), NOVA ALERTS (28), IB-FIA DATA (12), Commitments (14), NB / Data Integration, and live summaries. The column labels are based on the two December 9 source workbooks. No personal records from those files are bundled. The existing PO/CA approval and case workflow is preserved as a **separate** register; its historical rows are not automatically merged with the new workbook. Production integration/migration needs an explicit verified mapping.

- Admin can edit all workspace rows, circle users can edit their assigned circle, Director and Case Desk have read-only workspace access. NB is visible to Admin and Director only. Existing separate workflow permissions remain unchanged.
- Add, edit and soft-delete rows; paste tab-separated ranges; search across fields, filter and sort columns, hide columns, copy filtered records, CSV export; explicit batch Save. Formula/derived fields are locked. Calculations update after Save. Each change records actor, action and revision; conflicting revisions reject the transaction.
- Manual FIR numbers are accepted. Server rejects malformed dates, invalid choices, computed column updates and cross-circle edits.
- No automatic import of confidential workbooks. No external intelligence/service integration, Excel VBA, arbitrary formula entry, pivot designer, native XLSX import/export, cross-workbook reconciliation, formatting editor or full Excel parity. The historical `ppt` tab contains no tabular rows and is not reproduced.

### Calculation decisions to verify before production

Backend implements CNIC status, duplicate flags, row numbering, date-derived years, court deletion/removal consistency, NOVA duplicate/net/arrest counts, POCA circle counts, and IB-FIA requisition counts. Unlike the source formulas' inconsistent fixed row ranges, calculations use all permitted rows. NOVA missing identifiers are treated as separate alerts; arrest deduplication is per circle (not global). At-large uses explicit current status and absence of arrest/deletion/removal flags; arrest totals use YES; available CNIC includes nonblank/non-NIL values even when invalid (status flags invalid numbers separately). IB-FIA officer totals use all saved rows, not the workbook's short fixed range. These are design decisions, not certified report equivalence. The NB page is a data integration date register; it does not apply dates as automatic summary cutoffs. Summaries are independent of grid search filters. Reconcile totals with approved business rules before using real data.

### Test locally

Run `python manage.py migrate`, `python manage.py check`, `python manage.py test registry`, `python manage.py collectstatic --noinput`. The original startup script seeds fictional legacy demo accounts. To populate the new workbook with fictional examples, run `python manage.py seed_workspace_demo` explicitly after demo accounts exist. It never overwrites existing workspace rows. Do not run demo seed on a production system. Use unique passwords, reviewed access controls, secure infrastructure, backups and deployment tests before real sensitive records are added. No confidential source workbook is bundled.

## PDF and Excel exports

Every user-facing workbook register, live summary, dashboard, register list,
approval list, case detail and PO/CA record detail has Export PDF and Export Excel.
Install the updated `requirements.txt` before running the app. No migration is
required for this update. Exports are generated on the server and use the same
role and circle checks as the corresponding screens. Workspace exports include
all saved matching rows and all columns (not just the current page), honor
search/column filters and selected sort, and default to circle then record ID.
Summary exports reflect all permitted saved rows, not grid filters. Save or
discard edits first. Excel is real XLSX with frozen headers, filters and textual
identifiers (including leading zeros); user-entered formulas are exported as
literal text. PDF uses A3 landscape, repeat headers and numbered column groups
for wide sheets; match report row numbers between groups. The underlying
workbook calculations and approval workflows are unchanged. Long Excel text is
preserved in cells even when row height is capped. PDF font coverage depends
on installed fonts; Urdu/Arabic shaping has not been validated. Reports contain
confidential data; handle downloads according to authorized office procedures.

### Personal account settings (AMS-style)

The top-right account menu is available to every existing application role, including superusers. It opens the profile and password change pages or signs out. Users may upload/remove their own JPEG/PNG/WebP picture (5 MB input limit, resized to 512 px maximum, re-encoded without image metadata). The image is served only to the authenticated account itself and stored in the database so it survives Render's ephemeral filesystem. Dark, Light and Slate teal settings are persisted per account and updated without reloading the workbook. Password changes require the existing password, matching new passwords and the configured minimum length, and retain the current authenticated session. None of these endpoints alter role or circle assignments.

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

## External CMS Case Search (temporary AMS test adapter)

The navigation adds **CMS Case Search** without changing the existing POCA/NOVA
workflows. The current adapter is deliberately **GET-only** and is intended to
connect only to the isolated AMS Render test service while the official CMS API
is being arranged. Do not point it at AMS Oracle production: the AMS appointment
list GET currently runs lifecycle settlement logic and can update overdue test
appointments as part of the request. This integration must never be used to
modify AMS or CMS records.

Configure these Render service environment variables only after confirming the
AMS Render test instance is separate from production:

- `CMS_API_BASE_URL`: base URL of the isolated AMS Render test service (HTTPS).
- `CMS_API_TOKEN`: a test-service JWT access token; store it as a secret and do
  not put it in Git, chat, screenshots or the ZIP.
- `CMS_SEARCH_PATH`: `/api/appointments/` for the temporary AMS adapter.

Search uses the AMS API `search` and `page` query parameters. The adapter exposes
only a fixed allowlist of appointment fields and caps each page at 25 rows. All
POCA authenticated roles can search/view according to their existing POCA
access; only Admin sees the CMS-administration notice. No edit controls or
write requests are implemented against AMS. A future official CMS connection
must use the CMS-authorized API and enforce server-side field allowlists,
CMS-side permissions, confirmation and audit history before Admin editing is
turned on. No database migration is required for this module.
