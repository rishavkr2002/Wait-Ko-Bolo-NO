# Wait Ko Bolo NO (WKBN)

**Wait Less. Live More.**

Wait Ko Bolo NO (**WKBN**) is a full-stack Virtual Queue Management System built for modern service organizations. Customers join virtual queues without creating an account, receive a QR-ready digital ticket, and track their live position in real time, while businesses run multi-counter operations, staff assignments, analytics exports, and notifications from one unified workspace.

---

## 2. Technology Stack

- **Backend:** Python 3.12+, Django 6.1, Django REST Framework 3.18, `django-cors-headers`, SQLite (local development database)
- **Frontend:** React 19, Vite 8, JavaScript, CSS, `qrcode`
- **Documentation & Tooling:** `oxlint` (frontend linting), Django `APITestCase` / `TransactionTestCase` suite (48 automated tests), SQLite hot-backup scripts

---

## 3. Core Features

- **Authentication & Multi-Tenant RBAC:** Registration, login, token revocation on logout, and strict organization isolation with Owner, Queue Manager, and Counter Staff permissions.
- **Business Onboarding & Profiles:** Organization creation, switcher, settings, and hardened logo uploads (extension, size, magic-byte, and XML SVG validation).
- **Advanced Queue & Counter Operations:** Multi-counter support, custom token prefixes, max capacity limits, queue pause/resume, atomic call-next concurrency locking, skip, recall, complete, and live approximate wait estimates.
- **Public Customer Experience:** Unauthenticated `/q/<slug>` join pages, UUID-based `/track/<uuid>` live auto-polling tickets, downloadable QR codes, and reception display boards (`/display/<org_slug>`) free of customer PII.
- **Analytics & Reporting:** Period-filtered business KPIs, daily/weekly/monthly traffic trends, peak-hour & weekday heatmaps, counter/staff/queue breakdowns, and real CSV & PDF exports.
- **Notifications & Preferences:** Workspace notification bell, unread counts, in-app inbox, delivery monitoring & bounded retry worker, explicit customer email/SMS consent preferences, and honest `NOT_CONFIGURED` reporting when external SMTP/SMS credentials are absent.

---

## 4. Folder Structure

```text
Wait Ko Bolo NO/
├── backend/                     # Django + DRF backend API
│   ├── config/                  # Settings, URL routing, WSGI entry point
│   ├── core/                    # Models, serializers, views, analytics, notifications, tests
│   │   ├── management/commands/ # `process_notifications` worker command
│   │   └── migrations/          # Non-destructive Django schema migrations (0001-0008)
│   ├── scripts/                 # SQLite hot-backup & safe restore scripts
│   ├── .env.example             # Backend environment template (placeholders only)
│   ├── db.sqlite3               # Local SQLite database (gitignored)
│   ├── manage.py
│   └── requirements.txt
├── frontend/                    # React 19 + Vite SPA frontend
│   ├── src/
│   │   ├── api/                 # Backend API client (`client.js`)
│   │   ├── components/          # Workspace, analytics, notifications, public pages
│   │   ├── utils/               # SPA route parsing & public URL helpers
│   │   ├── App.jsx
│   │   └── App.css
│   ├── .env.example             # Frontend environment template
│   ├── package.json
│   └── vite.config.js
├── docs/                        # Security audit & reference documentation
├── start-local.sh               # One-command macOS launcher for backend + frontend
└── README.md
```

---

## 5. Prerequisites

- **macOS** (Apple Silicon or Intel)
- **Python 3.12+** (tested on Python 3.14)
- **Node.js 20+** and **npm 10+**
- **Git**

---

## 6. Mac Setup Instructions (First Time)

Clone the repository and navigate to the project directory:

```bash
cd "/Users/rishavkuma/Documents/STUDENTMANAGEMENT/Wait Ko Bolo NO"
```

Create local environment files from the templates if they do not already exist (never overwrite an existing `.env` or `db.sqlite3`):

```bash
cp -n backend/.env.example backend/.env
cp -n frontend/.env.example frontend/.env
```

Ensure `frontend/.env` points to the local backend:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

---

## 7. Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
```

---

## 8. Frontend Setup

```bash
cd frontend
npm install
```

---

## 9. Environment Configuration

- **`backend/.env`**: Copy from `backend/.env.example`. Uses `DJANGO_DEBUG=True`, SQLite (`DB_ENGINE=sqlite3`), local media storage (`WKBN_MEDIA_STORAGE=local`), and `CORS_ALLOWED_ORIGINS` allowing Vite on `127.0.0.1:5173` / `localhost:5173` (and `5174` fallback). Never commit `.env` files or secrets.
- **`frontend/.env`**: Set `VITE_API_BASE_URL=http://127.0.0.1:8000` (or leave empty to rely on Vite's `/api` proxy). Never place private keys in `VITE_*` variables.

---

## 10. Database Migrations

Check migration status and apply pending migrations cleanly without deleting local data:

```bash
cd backend
.venv/bin/python manage.py showmigrations core
.venv/bin/python manage.py migrate
```

For safe local backups of SQLite and uploaded logos:

```bash
./backend/scripts/backup_sqlite.sh ./backend/backups
```

---

## 11. How to Start Both Servers

### Option A — Single Command Launcher (Recommended)

From the project root:

```bash
./start-local.sh
```

This verifies the backend virtual environment and `frontend/node_modules`, starts Django (`127.0.0.1:8000`) and Vite (`127.0.0.1:5173`), prints the active URLs, and stops both servers cleanly on `Ctrl+C`.

### Option B — Separate Terminals

**Terminal 1 (Backend):**
```bash
cd backend
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

**Terminal 2 (Frontend):**
```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

*(Optional)* **Terminal 3 (Notification Worker pass in async mode):**
```bash
cd backend
.venv/bin/python manage.py process_notifications --once
```

---

## 12. Local URLs

- **Frontend Application:** `http://127.0.0.1:5173` *(or `http://127.0.0.1:5174` if port `5173` is already in use on your Mac)*
- **Backend API Root:** `http://127.0.0.1:8000`
- **API Health Check:** `http://127.0.0.1:8000/api/health/`
- **Django Admin:** `http://127.0.0.1:8000/admin/`

---

## 13. Testing Commands

**Backend checks & full test suite:**
```bash
cd backend
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test
```

**Frontend lint & production bundle verification:**
```bash
cd frontend
npm run lint
npm run build
```

---

## 14. Common Troubleshooting

- **Port `5173` already in use:** Vite automatically falls back to `http://127.0.0.1:5174`. Both `5173` and `5174` are pre-allowed in `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`. To free `5173`, check what owns it with `lsof -i :5173`.
- **Frontend shows `API Offline`:** Ensure the Django server is running at `http://127.0.0.1:8000` (`curl http://127.0.0.1:8000/api/health/`) and check `frontend/.env` has `VITE_API_BASE_URL=http://127.0.0.1:8000`.
- **CORS error in browser console:** Verify `backend/.env` (`CORS_ALLOWED_ORIGINS`) includes the exact `http://127.0.0.1:<port>` origin shown by Vite.
- **Notifications stay `NOT_CONFIGURED`:** Expected in local development when `WKBN_EMAIL_HOST` and `WKBN_SMS_PROVIDER` credentials are empty. In-app notifications, customer consent preferences, and delivery history logs remain active.
- **`SQLite` table locked during heavy parallel writes:** SQLite serializes writes in development; retry the operation cleanly. Keep local development sessions single-user/normal interactive speed.
