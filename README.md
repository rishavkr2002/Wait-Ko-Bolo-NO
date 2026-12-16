# Wait Ko Bolo NO (WKBN)

**Wait Less. Live More.**

Wait Ko Bolo NO (**WKBN**) is a Virtual Queue Management System designed to eliminate physical waiting lines. Customers can join service queues remotely, receive instant digital tokens, and track their live position in real time, while organizations manage counters and service flow from a unified platform.

---

## Tech Stack

- **Backend:** Python, Django, Django REST Framework, django-cors-headers, SQLite (initial)
- **Frontend:** React.js, Vite, JavaScript, CSS

---

## Project Structure

```text
Wait Ko Bolo NO/
├── backend/                 # Django + DRF API
│   ├── config/              # Django project settings & URL routing
│   ├── core/                # Core queue management models, serializers, views, tests
│   ├── .env.example         # Backend environment variable template
│   ├── manage.py
│   └── requirements.txt
├── frontend/                # React + Vite web application
│   ├── src/
│   │   ├── api/             # Backend API client
│   │   ├── App.jsx          # Main WKBN workspace UI
│   │   ├── App.css
│   │   └── index.css
│   ├── .env.example         # Frontend environment variable template
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

---

## Getting Started

### 1. Backend Setup (Django REST Framework)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

The backend API runs at `http://127.0.0.1:8000`.

### 2. Frontend Setup (React + Vite)

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

The frontend app runs at `http://localhost:5173`.

---

## Initial API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health/` | Service & database health check |
| `GET`, `POST` | `/api/organizations/` | List or create service organizations |
| `GET`, `POST` | `/api/queues/` | List or create virtual queues |
| `GET` | `/api/queues/<id>/` | Retrieve queue details & active tokens |
| `POST` | `/api/queues/<id>/join/` | Atomically generate and issue a queue token |
| `POST` | `/api/queues/<id>/call-next/` | Advance queue to the next waiting token |
| `GET` | `/api/tokens/<identifier>/` | Track live position and wait estimate by token ID or code |

---

## Quality & Verification Commands

**Backend checks & tests:**
```bash
cd backend
.venv/bin/python manage.py check
.venv/bin/python manage.py test
```

**Frontend lint & production build:**
```bash
cd frontend
npm run lint
npm run build
```

---

## Roadmap

The foundation is built incrementally to support:
1. User authentication & role-based access
2. Business / organization accounts
3. Queue creation & counter configuration
4. Automatic atomic token generation
5. Customer queue joining & live tracking
6. Admin / staff dashboard & customer management
7. Analytics & automated notifications
