<<<<<<< HEAD
# HisabTrack

HisabTrack is a multi-user personal and family finance web application built with Django, Django REST Framework, PostgreSQL, server-rendered templates, Bootstrap, and a responsive custom design.

## Included

- Private personal workspaces and shared family workspaces with owner, admin, member, and viewer roles.
- Email-verified registration using only a name, email, and password (usernames are generated automatically); sign in with either email or username. Includes verification-email resend, session-based browser authentication with CSRF, password reset, Axes login lockout, configurable API/JWT throttling, and JWT access/refresh authentication.
- Accounts with opening balances; income and expenses recorded as immutable ledger entries; atomic account transfers and append-only reversal corrections.
- Workspace-scoped categories, monthly budgets, savings goals, filtered/paginated transaction history with CSV/PDF export, family role management, expiring emailed invitations, and audit events.
- Responsive dashboard with account balances, cash-flow charts, recent activity, and spending breakdown.
- PostgreSQL/Docker Compose deployment with Caddy-managed HTTPS, health checks, GitHub Actions CI, and optional VPS deploy workflow.
- AES-256 encrypted PostgreSQL backup and restore scripts for VPS operations.

## Run Locally (Windows)

Python 3.12+ is recommended. Python 3.14 also works. Django 5.2 LTS is used. A local install uses SQLite by default.

```powershell
py -3.12 -m venv .venv
\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Create a regular user at `/signup/`, or use the admin at `/admin/`.

Local development uses the console email backend by default: verification links are printed in the terminal running Django, not sent to an inbox. To deliver mail with Gmail, enable 2-Step Verification, create an App Password in Google Account security settings, then set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST_USER` to that Gmail address, `EMAIL_HOST_PASSWORD` to the generated App Password (not the normal account password), and `DEFAULT_FROM_EMAIL` to the same address in `.env`. Keep `.env` private. The Gmail SMTP host, port, and TLS settings are prefilled in `.env.example`. Example placeholder credentials in development automatically fall back to console email.

To load demonstration records:

```powershell
python manage.py seed_demo
```

The demo user defaults to `demo` / `DemoPass-2026-change-me`. Change these values using `--username` and `--password` before sharing a demo environment.

## Run with Docker

Install and start Docker Desktop, then from the project root:

```powershell
Copy-Item .env.example .env
```

Set a long random `DJANGO_SECRET_KEY`, a unique `POSTGRES_PASSWORD`, and `POSTGRES_HOST=db` in `.env`. For local Docker, leave `DJANGO_DEBUG=1` and set `DOMAIN=localhost`.

```powershell
docker compose up --build -d
docker compose exec web python manage.py createsuperuser
```

Open `https://localhost/` (Caddy creates a local certificate; the browser may ask you to trust it) or `http://localhost/`. For local-only HTTP, use Django directly.

Stop services with `docker compose down`. Persistent PostgreSQL data remains in the named volume. `docker compose down -v` deletes that data and should only be used when you intend to erase it.

## Tests and Checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test accounts --verbosity 2
python manage.py test finance --verbosity 2
```

The test suite covers signup/email activation, login lockout, ledger balance arithmetic, reversal and transfer neutrality, workspace isolation, roles/ownership transfer, invitation email/expiry/acceptance, filters/pagination/CSV/PDF export, and viewer write denial.

## API

- `POST /api/auth/token/` and `/api/auth/token/refresh/` issue/rotate JWTs.
- `POST /api/auth/token/blacklist/` revokes a refresh token.
- `GET/POST /api/accounts/` and `GET/POST /api/transactions/` provide workspace-scoped endpoints.
- `POST /api/transactions/{id}/reverse/` and `/api/transfers/{id}/reverse/` append corrections; include a reason.
- `GET/POST /api/transfers/` provides workspace-scoped transfer management.
- Supply the authorized workspace as `?workspace=<id>`; without it, the API selects the user's first workspace membership.
- `GET /api/reports/summary/?year=2026&workspace=<id>` returns monthly income/expense aggregates.
- `GET /reports/transactions.pdf` downloads a filtered PDF report for the active workspace.
- `GET /health/` reports web/database readiness for the reverse proxy and monitoring.

All API routes require authentication. Viewer membership is read-only. Browser pages use Django sessions and CSRF tokens; JWTs are intended for API clients, not browser local storage.
API throttles can be configured with `API_ANON_RATE`, `API_USER_RATE`, `JWT_TOKEN_RATE`, and `JWT_REFRESH_RATE`.

## VPS Deployment

The included Caddy service obtains and renews TLS certificates automatically when `DOMAIN` points to a public DNS name that resolves to the VPS and ports 80/443 are open. Set `DJANGO_ALLOWED_HOSTS` to that hostname, `DJANGO_DEBUG=0`, and secure secrets in the VPS `.env` file. Do not commit `.env`.

For GitHub Actions deployment, configure repository variable `ENABLE_VPS_DEPLOY=true` and secrets `VPS_HOST`, `VPS_USERNAME`, `VPS_SSH_KEY`, `VPS_APP_PATH`, `VPS_PORT` (optional), and a read-only `GHCR_READ_TOKEN`. Provision the VPS with Docker, this repository's Compose/Caddy files, and a production `.env`. The deployment workflow builds/pushes the image after CI passes and updates Compose services over SSH.

Use `.env.production.example` as the VPS environment checklist. Copy it to `.env` on the server only, replace all `CHANGE_ME` values, and ensure the DNS record and ports 80/443 point to the VPS before starting Caddy. Generate the Django key and database/SMTP passwords with a trusted password manager or cryptographically secure generator; never reuse development values. Set `CSRF_TRUSTED_ORIGINS` to the exact HTTPS origins serving the application. Do not commit or send the production `.env` in chat.

Configure `AXES_FAILURE_LIMIT` and `AXES_COOLOFF_MINUTES` to tune account lockouts. In development (`DJANGO_DEBUG=1`), the console email backend writes verification links to the application terminal and does not deliver to an inbox. Local `.env` values are loaded automatically. For Gmail delivery, enable 2-Step Verification and use a Google App Password for `EMAIL_HOST_PASSWORD`; never use the normal Gmail password. Production defaults to SMTP and refuses to start with the console backend or without `EMAIL_HOST`; use valid SMTP provider settings and check spam/quarantine if messages still do not arrive. Before accepting real financial data, use a secrets manager, configure monitoring/error reporting, review account recovery, and perform an independent security review. Docker/VPS startup must be exercised in staging before production use.

### Encrypted backups

Install Docker Compose, GnuPG, and gzip on the VPS. Set `BACKUP_ENCRYPTION_PASSPHRASE` in a protected shell/cron environment and `BACKUP_DIR` outside the app checkout on a protected volume. Run `scripts/backup_postgres.sh`; it creates compressed AES-256 encrypted dumps and deletes local backups older than `BACKUP_RETENTION_DAYS` (default 30). Copy backups to separate off-site storage. To restore, run `scripts/restore_postgres.sh <backup.sql.gz.gpg>` and type `RESTORE`; this replaces the selected database. First restore into an isolated staging database and verify user/workspace/ledger counts before using the procedure for recovery.

## Architecture and Security Notes

See [`docs/architecture.md`](docs/architecture.md), [`docs/security.md`](docs/security.md), and [`docs/api.md`](docs/api.md). Monetary values use `DecimalField`; financial writes go through atomic service functions. Workspace authorization is enforced server-side. Posted transactions are never hard-deleted or edited; corrections append a reasoned reversal record and remain auditable.
=======
# Professional-Multi-User-Personal-Finance-Management-System
>>>>>>> 7f7ab6b77ac87f9900b1627a5cb32dbd05506caf
