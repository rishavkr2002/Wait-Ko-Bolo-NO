# Wait Ko Bolo NO (WKBN)

**Wait Less. Live More.**

Wait Ko Bolo NO (**WKBN**) is a Virtual Queue Management System built for clinics, banks, campuses, government offices, and service centers. It helps businesses replace crowded physical waiting lines with organized digital queues—so customers spend less time waiting in lobbies while staff manage counters smoothly from one place.

> **Current Setup Note:** WKBN currently runs locally on your machine using secure and organized local data storage. It is not currently hosted online or connected to an online SQL database.

---

## Why Wait Ko Bolo NO?

WKBN combines reliable platform infrastructure with a clean, browser-based workspace so both customers and staff get real-time platform updates without extra lobby hardware:

- **Manage customer queues from one place:** Create, pause, resume, and organize separate queues with custom ticket prefixes, capacity limits, and service-time benchmarks.
- **QR code check-in & digital queue tickets:** Let customers join queues by scanning a QR code or opening a queue link—no account or app download required.
- **Live waiting status & display boards:** Customers track people ahead and approximate wait times from their phone, while reception screens display now-serving updates live.
- **Reliable platform infrastructure & seamless updates:** All business, counter, queue, and ticket operations stay synchronized automatically across staff desks, tracking pages, and display boards.
- **Secure account access & customer privacy:** Protect business operations with role-based staff permissions and keep customer contact details private on public tracking pages and lobby screens.

---

## Platform Capabilities

### For Customers
- **Join via QR Code or Link:** Scan a counter or queue QR code to enter a queue in seconds without signing up.
- **Digital Queue Tickets:** Receive a sequential ticket number (for example, `WKBN-001`) with a personal tracking link that can be copied or shared.
- **Track Waiting Status Live:** See how many people are ahead, which ticket is currently being served, approximate wait time, and live status alerts when called or skipped.
- **Notification Preferences:** Choose whether to receive Email or SMS updates for approaching turns, called tickets, and queue status changes.

### For Businesses & Staff
- **Business Onboarding & Settings:** Create and switch between organizations, manage business profiles and logos, control walk-in availability, and set default service durations.
- **Multiple Service Counters:** Set up physical or virtual counters, link queues to counters, and balance customer flow across active desks.
- **Ticket Operations:** Call the next waiting customer in one click, or skip, recall, and complete customer tickets cleanly.
- **Staff Access & Permissions:** Add team members with **Owner**, **Queue Manager**, or **Counter Staff** permissions and assign staff to specific counters.
- **Business Performance Insights:** Review live queue snapshots, completion rates, average wait and service durations, busiest hours and weekdays, and counter or staff breakdowns.
- **Downloadable Reports:** Export token history, queue performance, counter performance, staff performance, and period summaries as **CSV** or **PDF** files.
- **Customer Notification Management:** Monitor in-app alerts, review notification delivery history, retry eligible messages, and configure organization alert rules. *(External Email and SMS sending only activates when your own email/SMS service credentials are configured; otherwise in-app alerts and delivery records stay active.)*

---

## Folder Structure

```text
Wait Ko Bolo NO/
├── backend/                     # Platform server, business rules, and local data storage
│   ├── config/                  # Local configuration and routing
│   ├── core/                    # Queue operations, accounts, analytics, notifications, and tests
│   ├── scripts/                 # Local data backup and restore helpers
│   ├── .env.example             # Sample local configuration file
│   ├── db.sqlite3               # Local database file (created on setup, not committed)
│   └── manage.py
├── frontend/                    # Web interface (landing page, workspace, public pages)
│   ├── src/
│   │   ├── api/                 # Communication layer between web interface and platform server
│   │   ├── components/          # Landing page, business workspace, analytics, and customer screens
│   │   └── utils/               # Page navigation and QR link helpers
│   └── .env.example             # Sample web interface configuration file
├── docs/                        # Reference guides
├── start-local.sh               # One-command macOS launcher for local use
└── README.md
```

---

## Local Requirements

- **macOS** (Apple Silicon or Intel)
- **Python 3.12+**
- **Node.js 20+** and **npm 10+**

---

## First-Time Local Setup (Mac)

1. **Open the project folder:**

   ```bash
   cd "/Users/rishavkuma/Documents/STUDENTMANAGEMENT/Wait Ko Bolo NO"
   ```

2. **Create local configuration files** (keeps any existing `.env` or local data intact):

   ```bash
   cp -n backend/.env.example backend/.env
   cp -n frontend/.env.example frontend/.env
   ```

   Confirm `frontend/.env` points to your local platform server:

   ```env
   VITE_API_BASE_URL=http://127.0.0.1:8000
   ```

3. **Set up the platform server and local storage:**

   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   ```

4. **Set up the web interface:**

   ```bash
   cd ../frontend
   npm install
   ```

---

## Running WKBN Locally

### Option A — One-Command Launcher (Recommended)

From the `Wait Ko Bolo NO/` root folder:

```bash
./start-local.sh
```

This checks your local environment, starts both the platform server (`http://127.0.0.1:8000`) and the web interface (`http://127.0.0.1:5173`), and stops both cleanly when you press `Ctrl+C`.

### Option B — Start Manually in Separate Terminals

**Terminal 1 (Platform Server):**
```bash
cd backend
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

**Terminal 2 (Web Interface):**
```bash
cd frontend
npm run dev -- --host 127.0.0.1
```

---

## Local Access Links

- **WKBN Web App & Landing Page:** `http://127.0.0.1:5173` *(or `http://127.0.0.1:5174` if port `5173` is already busy)*
- **Customer Queue Join Page:** `http://127.0.0.1:5173/q/<queue-handle>`
- **Customer Ticket Tracking Page:** `http://127.0.0.1:5173/track/<tracking-code>`
- **Reception Display Board:** `http://127.0.0.1:5173/display/<business-handle>`
- **Platform Health Check:** `http://127.0.0.1:8000/api/health/`

---

## Local Backups & Verification

**Create a local backup** (backs up your local database and uploaded business logos):
```bash
./backend/scripts/backup_sqlite.sh ./backend/backups
```

**Run platform server checks and tests:**
```bash
cd backend
.venv/bin/python manage.py check
.venv/bin/python manage.py test
```

**Run web interface checks and production bundle verification:**
```bash
cd frontend
npm run lint
npm run build
```

---

## Troubleshooting

- **Web interface shows "System Offline":** Make sure the platform server is running (`./start-local.sh` or `runserver` on `127.0.0.1:8000`) and `frontend/.env` has `VITE_API_BASE_URL=http://127.0.0.1:8000`.
- **Port `5173` is already in use:** The web server automatically switches to `http://127.0.0.1:5174`, which is already allowed in the local configuration.
- **Email or SMS notifications are not sent externally:** By default in local mode, no external Email or SMS service is connected. In-app alerts, customer preferences, and notification logs continue to work locally.
