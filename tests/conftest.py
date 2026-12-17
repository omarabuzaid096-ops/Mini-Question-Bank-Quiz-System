"""Shared test fixtures: every test gets a fresh database built from
database/schema.sql + the demo data in database/seed.py.

Demo data used by the tests:
    quiz 1  "SDLC Models Basics"        Published, 4 questions (ids 1-4), answers B, A, C, C, 15 min
    quiz 2  "Requirements Engineering"  Published, 3 questions
    quiz 3  "UML Use Case Diagrams"     Published, 3 questions, Hard
    quiz 4  "Software Testing Basics"   Draft,     1 question
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.seed import seed  # noqa: E402
from src import db  # noqa: E402
from src.auth.login import get_user  # noqa: E402
from src.web.app import create_app  # noqa: E402

SDLC_QUIZ = 1
DRAFT_QUIZ = 4
SDLC_ANSWERS = {1: "B", 2: "A", 3: "C", 4: "C"}


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "test.db"
    seed(path)
    return path


@pytest.fixture
def conn(db_path):
    c = db.connect(db_path)
    yield c
    c.close()


@pytest.fixture
def admin(conn):
    return get_user(conn, 1)


@pytest.fixture
def student(conn):
    return get_user(conn, 2)


@pytest.fixture
def student2(conn):
    return get_user(conn, 3)


@pytest.fixture
def client(db_path):
    app = create_app(db_path, secret_key="test")
    app.config["TESTING"] = True
    return app.test_client()


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password})
