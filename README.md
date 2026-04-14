# CRM + Splitwise

A combined CRM and expense-splitting web app built with FastAPI and Python.

Manage your contacts, track deals through a sales pipeline, log activities — and split expenses with friends or teammates, just like Splitwise.

---

## Features

### CRM
- **Contacts** — Add, edit, delete contacts with email, phone, company, tags, and notes
- **Deals** — Kanban-style pipeline with stages: Lead → Qualified → Proposal → Negotiation → Won / Lost
- **Activities** — Log calls, emails, meetings, notes, and tasks linked to contacts or deals

### Expense Splitting
- **Groups** — Create groups and invite other users
- **Expenses** — Add expenses with three split modes:
  - **Equal** — split evenly among all members
  - **Unequal** — specify exact amounts per person
  - **Percentage** — specify a percentage per person
- **Settlements** — Simplified debt calculation that minimizes the number of transactions; mark debts as settled

### Auth
- Multi-user with registration and login
- JWT-based sessions (7-day tokens)
- Secure PBKDF2 password hashing

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI (Python) |
| Database | SQLite via SQLAlchemy |
| Auth | JWT (python-jose) + PBKDF2 |
| Frontend | Vanilla JS + Bootstrap 5 (SPA) |
| Server | Uvicorn |

---

## Getting Started

### 1. Clone the repo

```bash
git clone https://github.com/roshanpatelnitrkl-pixel/splitwise.git
cd splitwise
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the server

```bash
python -m uvicorn main:app --reload --port 8000
```

### 4. Open the app

```
http://localhost:8000
```

---

## Project Structure

```
.
├── main.py           # FastAPI app and all API routes
├── models.py         # SQLAlchemy database models
├── schemas.py        # Pydantic request/response schemas
├── auth.py           # JWT token and password hashing utilities
├── database.py       # SQLite database setup
├── requirements.txt  # Python dependencies
├── static/
│   └── style.css     # Custom styles
└── templates/
    └── index.html    # Single-page frontend app
```

---

## API Docs

Interactive Swagger UI available at:

```
http://localhost:8000/docs
```

---

## Default Test Accounts

| Username | Password |
|----------|----------|
| alice | pass123 |
| bob | pass123 |

Or register a new account directly on the app.

---

## License

MIT
