# Mini Question Bank & Quiz System — Stage 3 (MVP)

**Software Engineering (901341) — Idea #18 — Team "number one" — Section S2**
Al al-Bayt University, Prince Al Hussein bin Abdullah College for IT — First Semester 2026–2027

A small web system where an **instructor (Admin)** builds a question bank and publishes quizzes, and **students (User)** search for quizzes, take them with a timer, get an automatic grade, and can modify, cancel or request a re-attempt. This repository is the Stage 3 MVP: the five core CRUD workflows (FR-1 to FR-5) over the 4 tables designed in Stage 2, with unit tests.

## Tech stack (3-Tier)

| Tier | Technology | Folder |
|---|---|---|
| Tier 1 — Presentation (UI) | HTML / CSS / a little JavaScript (timer), Flask Jinja templates | `src/web/` |
| Tier 2 — Business logic | Python 3.10+ | `src/auth`, `src/catalog`, `src/transactions`, `src/admin` |
| Tier 3 — Data | SQLite 3 (4 tables, PK/FK + CHECK constraints) | `database/schema.sql`, `src/db.py` |
| Tests | pytest | `tests/` |

The tiers are kept separate: the web routes contain no SQL, and every role check is done again in Tier 2, so a student session cannot reach Admin actions even with a hand-made request.

## Repository structure

```
quiz-system/
├── README.md
├── requirements.txt          Flask, pytest
├── run.py                    starts the web app (creates the database on first run)
├── pytest.ini
├── database/
│   ├── schema.sql            Tier 3: users, quizzes, questions, attempts (+ indexes, constraints)
│   └── seed.py               builds the database from schema.sql and adds demo data
├── src/
│   ├── db.py                 database connection (foreign keys on, parameterized queries)
│   ├── errors.py             rule errors shown to the user as message banners
│   ├── auth/login.py         FR-1  sign in, password hashing, role guard
│   ├── catalog/search.py     FR-2  browse & search published quizzes
│   ├── transactions/
│   │   ├── common.py         shared attempt rules: grading, timer, one score per attempt
│   │   ├── attempt_create.py FR-3  start, answer, submit (auto-grade)
│   │   └── attempt_update.py FR-4  modify, cancel, re-attempt request / approval
│   ├── admin/
│   │   ├── manage.py         FR-5  question bank & quiz management (Admin only)
│   │   └── reports.py        FR-5  dashboard figures & average score per quiz
│   └── web/                  Tier 1: app.py (routes), templates/ (UI-1…UI-5), static/style.css
└── tests/
    ├── conftest.py           fresh test database for every test
    ├── test_tc01_auth.py     TC-01  FR-1
    ├── test_tc02_search.py   TC-02  FR-2
    ├── test_tc03_take_quiz.py TC-03 FR-3
    ├── test_tc04_modify_cancel.py TC-04 FR-4
    └── test_tc05_admin.py    TC-05  FR-5
```

## Requirements → code → tests

| Requirement | Screen | Code | Tables | Tests |
|---|---|---|---|---|
| FR-1 Sign in & roles | UI-1 | `src/auth/login.py` | users | `test_tc01_auth.py` |
| FR-2 Browse & search (Read) | UI-2 | `src/catalog/search.py` | quizzes, attempts | `test_tc02_search.py` |
| FR-3 Take & submit quiz (Create) | UI-3 | `src/transactions/attempt_create.py` | attempts, questions, quizzes | `test_tc03_take_quiz.py` |
| FR-4 Modify / cancel attempt (Update) | UI-4, UI-5 | `src/transactions/attempt_update.py` | attempts | `test_tc04_modify_cancel.py` |
| FR-5 Manage & reports (Delete/Admin) | UI-5 | `src/admin/manage.py`, `src/admin/reports.py` | users, quizzes, questions, attempts | `test_tc05_admin.py` |

| Quality rule | How the code meets it |
|---|---|
| NFR-1 Usability (IMP-1) | Every action shows a green success, red error or yellow warning banner; unanswered questions are flagged before submitting |
| NFR-2 Performance (IMP-2) | One parameterized query per search, indexes on `quizzes(status, topic, difficulty)`; tested on 5,000 quizzes in under 3 s |
| NFR-3 Security (IMP-3) | Hashed passwords; `require_role` in Tier 2 on every Admin action; correct answers never sent to the student before submission |
| NFR-4 Reliability (IMP-4) | PK/FK/CHECK constraints, `ON DELETE RESTRICT`, a unique index allowing one counted attempt per student per quiz, grading + status change in one transaction |
| NFR-5 Time constraint | Server-side deadline: an expired attempt is submitted automatically with the answers saved so far |

## How to run

You need **Python 3.10 or newer**.

```bash
git clone <this repository URL>
cd <repository folder>
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS / Linux:  source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open **http://127.0.0.1:5000**. The first run creates `database/quiz_system.db` with demo data. To start again from a clean database: `python run.py --reset`.

Demo accounts:

| Role | Username | Password |
|---|---|---|
| Admin (instructor) | `admin` | `Admin@123` |
| Student | `student1` | `Student@123` |
| Student | `student2` | `Student@123` |

## How to run the tests

```bash
python -m pytest -v
```

Each test builds its own temporary database from `database/schema.sql`, so the tests never touch your demo data. The suite covers valid workflows, invalid and edge inputs, and role boundaries (a student trying Admin actions).

## Team

| Member | University ID | Stage 3 role |
|---|---|---|
| عمر صلاح الدين محمود ابو زيد (leader) | 2300902090 | Coordination, FR-1 sign in & roles, README, Moodle submission |
| محمد جهاد احمد قاسم | 2300902049 | Database schema & seed data (Tier 3), FR-5 Admin management & reports |
| صخر ناصر بني خلف | 2200901228 | Web screens UI-1…UI-5 (Tier 1), FR-2 browse & search |
| سائد محمد سلامة بركات | 2300908009 | FR-3 / FR-4 attempts, grading & timer, test cases & unit tests |

Instructor access: this repository is public, or `dromali123-lang` is added as a collaborator (Settings → Collaborators → Add people).
