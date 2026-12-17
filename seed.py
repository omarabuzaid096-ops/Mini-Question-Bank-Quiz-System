"""Create the database from schema.sql and fill it with demo data.

Run from the project root:   python -m database.seed
(run.py also calls this automatically the first time if the database is missing)

Demo accounts (passwords are stored hashed):
    Admin    admin     / Admin@123
    Student  student1  / Student@123
    Student  student2  / Student@123
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.admin import manage  # noqa: E402
from src.auth.login import create_user, get_user  # noqa: E402
from src.db import DEFAULT_DB, connect, init_schema  # noqa: E402

DEMO_QUIZZES = [
    {
        "quiz": {"title_quiz": "SDLC Models Basics", "topic": "SDLC", "difficulty": "Easy", "duration_min": 15},
        "publish": True,
        "questions": [
            ("Which SDLC model delivers the system in small weekly increments?",
             "Waterfall", "Incremental", "Big Bang", "Code-and-Fix", "B"),
            ("In the Waterfall model, testing starts after…",
             "Implementation is finished", "Requirements are gathered", "The first prototype", "Deployment", "A"),
            ("Which model is best when requirements are expected to change often?",
             "Waterfall", "V-Model", "Agile / Incremental", "Big Bang", "C"),
            ("What does SDLC stand for?",
             "Software Design Life Cycle", "System Development Logic Chain",
             "Software Development Life Cycle", "Software Delivery Load Check", "C"),
        ],
    },
    {
        "quiz": {"title_quiz": "Requirements Engineering", "topic": "Requirements", "difficulty": "Medium", "duration_min": 20},
        "publish": True,
        "questions": [
            ("“The system shall respond within 3 seconds” is a…",
             "Functional requirement", "Non-functional requirement", "Use case", "Test case", "B"),
            ("Which document lists the functional requirements FR-1 to FR-5?",
             "Mini-SRS", "ER diagram", "README", "Commit log", "A"),
            ("An acceptance criterion describes…",
             "How to deploy", "How to verify a requirement is met", "The database engine", "The team roles", "B"),
        ],
    },
    {
        "quiz": {"title_quiz": "UML Use Case Diagrams", "topic": "Modeling", "difficulty": "Hard", "duration_min": 15},
        "publish": True,
        "questions": [
            ("An «include» relationship means the base use case…",
             "Always uses the included one", "Sometimes uses it", "Replaces it", "Is optional", "A"),
            ("Actors are drawn…",
             "Inside the system boundary", "Outside the system boundary", "As database tables", "As classes", "B"),
            ("An «extend» arrow points from…",
             "The base case to the extension", "The extension to the base case", "Actor to actor", "Table to table", "B"),
        ],
    },
    {
        "quiz": {"title_quiz": "Software Testing Basics", "topic": "Testing", "difficulty": "Medium", "duration_min": 10},
        "publish": False,  # stays Draft: students must not see it
        "questions": [
            ("A unit test checks…", "One small part of the code", "The whole network", "Only the UI colours", "The server room", "A"),
        ],
    },
]


def seed(path=None):
    conn = connect(path)
    init_schema(conn)
    admin_id = create_user(conn, "Quiz Instructor", "admin", "Admin@123", "Admin")
    create_user(conn, "Sara Ahmad", "student1", "Student@123", "User")
    create_user(conn, "Omar Khaled", "student2", "Student@123", "User")
    admin = get_user(conn, admin_id)
    for item in DEMO_QUIZZES:
        q = item["quiz"]
        id_quiz = manage.create_quiz(conn, admin, q)
        for text, a, b, c, d, correct in item["questions"]:
            manage.add_question(conn, admin, id_quiz, {
                "text_question": text, "option_a": a, "option_b": b, "option_c": c, "option_d": d,
                "correct_option": correct, "topic": q["topic"], "difficulty": q["difficulty"],
            })
        if item["publish"]:
            manage.set_quiz_status(conn, admin, id_quiz, "Published")
    conn.close()


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DB
    seed(target)
    print("Database created with demo data:", target)
