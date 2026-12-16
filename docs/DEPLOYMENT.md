# Wait Ko Bolo NO (WKBN) — Production Readiness & Deployment Guide

> **Wait Less. Live More.**
> Repository: `https://github.com/rishavkr2002/Wait-Ko-Bolo-NO` (`main`)

---

## 1. Project Architecture

Wait Ko Bolo NO (WKBN) is a multi-tenant Virtual Queue Management System split cleanly into two deployable units:

- **Backend (`backend/`)**: Python / Django 6 + Django REST Framework API providing:
  - Token & session authentication (`core/auth_views.py`)
  - Multi-organization isolation, service counters & staff role RBAC (`core/permissions.py`)
  - Concurrency-safe token issuing and status state machine (`core/views.py`)
  - ORM-aggregated analytics + CSV/PDF export engine (`core/analytics.py`, `core/pdf_export.py`)
  - Commit-safe notification orchestration, SMTP/SMS adapters, and atomic worker loop (`core/notifications.py`, `core/management/commands/process_notifications.py`)
- **Frontend (`frontend/`)**: React 19 + Vite SPA delivering the public SaaS landing page, protected business workspace, live guest join `/q/<slug>`, UUID token tracker `/track/<uuid>`, and reception TV display board `/display/<org_slug>`.

---

## 2. Backend Setup (Local Development)

```bash
cd "backend"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Verify installation:
```bash
python manage.py check
python manage.py test
```

---

## 3. Frontend Setup

```bash
cd "frontend"
npm install
cp .env.example .env.local
npm run dev
```

For production static assets:
```bash
npm run lint
npm run build
# Output written cleanly to frontend/dist/
```

---

## 4. Environment Variables

Never commit `.env`, `.env.local`, real secrets, or API keys.

### Backend (`backend/.env` — see `backend/.env.example`)
| Variable | Purpose | Production Requirement |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Cryptographic signing key | Required, unique, >= 32 random chars (never dev fallback) |
| `DJANGO_DEBUG` | Debug mode | Must be `False` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames | Set exact domain(s), e.g. Render domain (automatically includes `RENDER_EXTERNAL_HOSTNAME` when `RENDER=True`) |
| `DATABASE_URL` | Managed PostgreSQL URL (`postgres://...`) | Preferred on Render (`sslmode=require` supported automatically) |
| `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Alternative manual PostgreSQL settings | Used if `DATABASE_URL` is unset |
| `WKBN_MEDIA_STORAGE` | `local` (dev) or `s3` (cloud) | Set `s3` in production so logos persist outside ephemeral containers |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_REGION_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_S3_CUSTOM_DOMAIN` | S3-compatible object storage (AWS S3 / Cloudflare R2 / Spaces) | Required when `WKBN_MEDIA_STORAGE=s3` |
| `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE` | HTTPS enforcement | Default `True` automatically when `DJANGO_DEBUG=False` |
| `DJANGO_SECURE_HSTS_SECONDS`, `DJANGO_SECURE_HSTS_PRELOAD` | HSTS header | `31536000` default in prod (`PRELOAD` opt-in after verifying HTTPS) |
| `DJANGO_USE_PROXY_HEADERS`, `DRF_NUM_PROXIES` | Proxy SSL + client IP extraction | `True` and proxy hop count (e.g. `1`) behind Nginx/ALB |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | Allowed browser origins | Exact `https://` frontend domain(s) |
| `FRONTEND_PUBLIC_URL` | Canonical frontend URL for QR codes & tracking links | e.g. `https://wkbn.example.com` |
| `DJANGO_STATIC_ROOT`, `DJANGO_MEDIA_ROOT` | Static & uploaded file storage | Dedicated directories served by reverse proxy/object store |
| `WKBN_NOTIFICATION_ASYNC_WORKER` | `True` to offload email/SMS to worker | Recommended `True` when running `process_notifications` |
| `WKBN_EMAIL_*` | SMTP server host, port, user, password, TLS, sender | Configure real SMTP relay |
| `WKBN_SMS_*`, `WKBN_TWILIO_*` | Twilio / JSON webhook SMS credentials | Server-side only; never exposed to browser |

### Frontend (`frontend/.env.local` — see `frontend/.env.example`)
- `VITE_API_BASE_URL`: Full `https://` backend origin when deployed on Vercel (leave empty in local Vite proxy dev). Never put secrets in `VITE_*` variables.
- `VITE_PUBLIC_APP_URL`: Optional canonical frontend origin for QR code URLs (defaults to `window.location.origin`).

---

## 5. Database Setup

- **Development:** SQLite (`backend/db.sqlite3`) with `timeout: 20` works cleanly out-of-the-box.
- **Production:** Configure `DB_ENGINE=postgresql` (install `psycopg[binary]` in the production virtualenv) with TLS/private networking.

---

## 6. Migration Procedure

Always back up the database before applying migrations in production:
```bash
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate
```
Never delete or squash historical migrations already applied to production without a coordinated maintenance window.

---

## 7. Static & Uploaded Media Configuration

Collect Django admin/DRF static files into `DJANGO_STATIC_ROOT`:
```bash
python manage.py collectstatic --noinput
```

Serve `/static/` and `/media/` via Nginx/Caddy (or CDN/S3) with strict MIME & SVG sandboxing headers:
```nginx
location /media/ {
    alias /var/www/wkbn/media/;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Content-Security-Policy "default-src 'none'; style-src 'unsafe-inline'" always;
}
```
Note: All uploaded logos pass extension, size (`<= 2 MB`), raster magic-byte verification, and strict XML SVG sanitization, and are stored under non-guessable UUID filenames (`organization_logos/<uuid>.<ext>`).

---

## 8. Notification Provider Configuration

- **Email (`SMTPEmailProvider`)**: Configured strictly via `WKBN_EMAIL_HOST`, `WKBN_EMAIL_PORT`, `WKBN_EMAIL_HOST_USER`, `WKBN_EMAIL_HOST_PASSWORD`, `WKBN_EMAIL_USE_TLS`, `WKBN_EMAIL_FROM`.
- **SMS (`TwilioSMSProvider` / `WebhookSMSProvider`)**: Configured via `WKBN_SMS_PROVIDER=twilio|webhook` and credentials. E.164 international format (`+...`) is validated and masked (`***3210`) in logs and public payloads.
- Missing credentials transparently leave external notifications in `NOT_CONFIGURED` status rather than falsely reporting delivery.

---

## 9. Background Worker Setup

For non-blocking production email/SMS delivery with atomic worker claims, stale-lock recovery, and exponential backoff:
```bash
export WKBN_NOTIFICATION_ASYNC_WORKER=True
python manage.py process_notifications --interval 5 --limit 50 --stale-seconds 300
```
Run under `systemd` or Supervisor alongside the WSGI/ASGI web server. Multiple workers can run concurrently safely because `_claim_event_for_processing` performs an atomic status transition.

---

## 10. Production Database Recommendations (SQLite -> PostgreSQL)

SQLite serializes write locks across processes; under multi-worker Gunicorn/Uvicorn + async notification workers, high concurrent `call-next` and public joins will hit lock contention.
- Use managed PostgreSQL (e.g., RDS, Cloud SQL, Neon, or self-hosted PG 15+) in production.
- **Migration path:** Export schema-clean fixture from SQLite (`python manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.Permission > backup.json`), point `DB_ENGINE=postgresql`, run `python manage.py migrate`, and load (`python manage.py loaddata backup.json`) followed by `manage.py check`.

---

## 11. Backup and Restore

### SQLite Development / Single-Node Hot Backup
- Create consistent database + media backup (verifies `PRAGMA integrity_check`):
  ```bash
  ./backend/scripts/backup_sqlite.sh ./backend/backups
  ```
- Restore safely (refuses to overwrite existing DB without `--confirm` and saves a timestamped safety copy):
  ```bash
  ./backend/scripts/restore_sqlite.sh ./backend/backups/wkbn_backup_YYYYMMDD_HHMMSS --confirm
  ```

### PostgreSQL Production Backup & Restore
- Logical backup: `pg_dump -Fc -h "$DB_HOST" -U "$DB_USER" "$DB_NAME" > wkbn_$(date +%F).dump`
- Restore: `pg_restore -c --if-exists -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" wkbn_YYYY-MM-DD.dump`
- Always archive `DJANGO_MEDIA_ROOT` separately on the same schedule.

---

## 12. Security Checklist & Rate Limiting

DRF rate limits configured (customizable via `WKBN_THROTTLE_*` env vars):
- `auth_register`: `10/minute` (`RegisterView`)
- `auth_login`: `15/minute` (`LoginView`)
- `public_join`: `60/minute` (`PublicQueueJoinView`, `JoinQueueView`)
- `public_track`: `240/minute` (`PublicQueueDetailView`, `PublicTokenTrackingView`, `PublicDisplayBoardView`)
- `public_preferences`: `30/minute` (`PublicTokenPreferencesView` `PATCH`)
- `notification_retry`: `30/minute` (`RetryNotificationEventView`)
- `sensitive_write`: `120/minute` (org/counter/staff/queue/settings writes)

**Proxy IP Notice:** Behind Nginx/Cloudflare/ALB, set `DJANGO_USE_PROXY_HEADERS=True` and `DRF_NUM_PROXIES=1` (matching proxy hop count) so DRF `AnonRateThrottle` throttles real client IPs instead of the load balancer's IP.

---

## 13. Cloud Hosting Deployment & Rollback Procedure

### Recommended Target Architecture
- **Frontend:** Vercel (`frontend/` root directory, Vite build via [frontend/vercel.json](file:///Users/rishavkuma/Documents/STUDENTMANAGEMENT/Wait%20Ko%20Bolo%20NO/frontend/vercel.json) with SPA fallback rewrite for `/q/*`, `/track/*`, `/display/*`)
- **Backend API & Worker:** Render Web Service (`gunicorn config.wsgi:application`) + Render Background Worker (`python manage.py process_notifications`) defined in [render.yaml](file:///Users/rishavkuma/Documents/STUDENTMANAGEMENT/Wait%20Ko%20Bolo%20NO/render.yaml) and [backend/build.sh](file:///Users/rishavkuma/Documents/STUDENTMANAGEMENT/Wait%20Ko%20Bolo%20NO/backend/build.sh) *(Note: Render background workers require a paid Starter+ plan)*
- **Database:** Render Managed PostgreSQL (`DATABASE_URL`)
- **Persistent Media Storage:** S3-compatible bucket (AWS S3 or Cloudflare R2) with `WKBN_MEDIA_STORAGE=s3`

### Deployment Order
1. Provision Managed PostgreSQL database and obtain `DATABASE_URL`.
2. Provision S3-compatible object storage bucket (configure public-read/CDN policy or `AWS_S3_CUSTOM_DOMAIN`, plus CORS `GET`/`HEAD` if needed).
3. Deploy Render Web Service (`wkbn-api`) running `./build.sh` (installs requirements, runs `collectstatic --noinput` + `migrate --noinput`) and verify `GET /api/health/` returns `200 OK` with `"database": "ok"`.
4. Deploy Render Background Worker (`wkbn-worker`) with the exact same `DATABASE_URL` and SMTP/SMS env vars when external notification delivery is enabled.
5. Deploy Frontend on Vercel (`rootDirectory: frontend`, set `VITE_API_BASE_URL` to the live Render `https://` URL).
6. Update `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_PUBLIC_URL`, and `DJANGO_ALLOWED_HOSTS` on Render with the exact live Vercel + Render domains.

### Rollback Procedure
- **Frontend (Vercel):** Re-promote the previous verified deployment from Vercel Dashboard -> Deployments -> Instant Rollback.
- **Backend (Render):** Trigger manual redeploy of the prior working Git commit; if a schema migration must be rolled back, inspect `python manage.py showmigrations` and reverse only after verifying a database snapshot backup exists.

### Live Deployment Status
- Cloud provisioning on Render / Vercel / S3 is **pending user cloud account login and paid-plan approval** (no live URLs have been provisioned or claimed yet).

---

## 14. Pre-Deployment Checklist

1. [ ] `DJANGO_DEBUG=False` and strong `DJANGO_SECRET_KEY` (>= 32 chars) configured.
2. [ ] `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `FRONTEND_PUBLIC_URL` set to exact HTTPS domains.
3. [ ] `python manage.py check --deploy` passes cleanly (only optional HSTS preload notice if not preloading yet).
4. [ ] `DB_ENGINE=postgresql` configured and automated backups + media archival verified.
5. [ ] `python manage.py migrate` & `collectstatic --noinput` completed.
6. [ ] Frontend built (`npm run lint && npm run build`) with `VITE_API_BASE_URL` pointing to production HTTPS API.
7. [ ] Reverse proxy serves HTTPS with `X-Content-Type-Options: nosniff` and SVG CSP sandbox on `/media/`.
8. [ ] Background worker (`process_notifications`) supervised and monitored if SMTP/SMS configured.
9. [ ] Rate-limit proxy headers (`DJANGO_USE_PROXY_HEADERS=True`, `DRF_NUM_PROXIES`) verified.

---

## 15. Troubleshooting

- **`ImproperlyConfigured: DJANGO_SECRET_KEY...`**: Set a >= 32 char random `DJANGO_SECRET_KEY` whenever `DJANGO_DEBUG=False`.
- **`429 Too Many Requests` behind Nginx for all users**: Set `DRF_NUM_PROXIES=1` and ensure proxy sets `X-Forwarded-For` and `X-Forwarded-Proto: https`.
- **Notifications stay `NOT_CONFIGURED`**: Expected until `WKBN_EMAIL_HOST` or `WKBN_SMS_PROVIDER` + credentials are set in backend `.env`.
- **Uploaded images return 404 in prod**: Configure Nginx/object-store `/media/` alias (`WKBN_SERVE_MEDIA_DIRECTLY=False` is default in production).
