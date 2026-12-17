"""TC-05 — FR-5 Manage question bank & reports (Delete/Admin) — NFR-3 security, NFR-4 integrity."""
import sqlite3

import pytest

from src.admin import manage, reports
from src.errors import PermissionDenied, StateError, ValidationError
from src.transactions import attempt_create as ac
from src.transactions import attempt_update as au
from tests.conftest import DRAFT_QUIZ, SDLC_ANSWERS, SDLC_QUIZ

NEW_Q = {"text_question": "Which diagram shows tables and keys?", "option_a": "ER diagram",
         "option_b": "Use case diagram", "option_c": "Gantt chart", "option_d": "Flowchart",
         "correct_option": "A", "topic": "Testing", "difficulty": "Easy"}


def count(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


def test_tc05a_admin_adds_question_and_count_is_updated(conn, admin):
    qid = manage.add_question(conn, admin, DRAFT_QUIZ, NEW_Q)
    assert count(conn, "SELECT COUNT(*) FROM questions WHERE id_question = ?", qid) == 1
    assert count(conn, "SELECT num_questions FROM quizzes WHERE id_quiz = ?", DRAFT_QUIZ) == 2


def test_tc05b_student_is_refused_every_admin_action(conn, student):
    actions = [
        lambda: manage.add_question(conn, student, DRAFT_QUIZ, NEW_Q),
        lambda: manage.delete_question(conn, student, 1),
        lambda: manage.create_quiz(conn, student, {"title_quiz": "Hack"}),
        lambda: manage.set_quiz_status(conn, student, DRAFT_QUIZ, "Published"),
        lambda: manage.delete_quiz(conn, student, DRAFT_QUIZ),
        lambda: reports.quiz_average_report(conn, student),
    ]
    for action in actions:
        with pytest.raises(PermissionDenied):
            action()
    assert count(conn, "SELECT COUNT(*) FROM questions") == 11      # nothing changed


@pytest.mark.parametrize("field,value", [("text_question", "  "), ("correct_option", "E"),
                                         ("option_c", ""), ("difficulty", "Extreme")])
def test_tc05c_invalid_question_data_is_rejected(conn, admin, field, value):
    bad = dict(NEW_Q, **{field: value})
    with pytest.raises(ValidationError):
        manage.add_question(conn, admin, DRAFT_QUIZ, bad)


def test_tc05d_quiz_needs_questions_before_publishing(conn, admin):
    id_quiz = manage.create_quiz(conn, admin, {"title_quiz": "Design Patterns", "topic": "Design",
                                               "difficulty": "Medium", "duration_min": 10})
    with pytest.raises(StateError):
        manage.set_quiz_status(conn, admin, id_quiz, "Published")
    manage.add_question(conn, admin, id_quiz, NEW_Q)
    manage.set_quiz_status(conn, admin, id_quiz, "Published")
    assert count(conn, "SELECT COUNT(*) FROM quizzes WHERE id_quiz = ? AND status = 'Published'", id_quiz) == 1
    with pytest.raises(ValidationError):
        manage.create_quiz(conn, admin, {"title_quiz": "Bad duration", "duration_min": 0})


def test_tc05e_edit_and_delete_question_persist(conn, admin):
    qid = manage.add_question(conn, admin, DRAFT_QUIZ, NEW_Q)
    manage.update_question(conn, admin, qid, dict(NEW_Q, correct_option="B"))
    assert conn.execute("SELECT correct_option FROM questions WHERE id_question = ?", (qid,)).fetchone()[0] == "B"
    manage.delete_question(conn, admin, qid)
    assert count(conn, "SELECT COUNT(*) FROM questions WHERE id_question = ?", qid) == 0
    assert count(conn, "SELECT num_questions FROM quizzes WHERE id_quiz = ?", DRAFT_QUIZ) == 1


def test_tc05f_questions_of_a_taken_quiz_are_locked(conn, admin, student):
    ac.start_attempt(conn, student, SDLC_QUIZ)
    with pytest.raises(StateError):
        manage.delete_question(conn, admin, 1)
    with pytest.raises(StateError):
        manage.delete_quiz(conn, admin, SDLC_QUIZ)
    assert count(conn, "SELECT COUNT(*) FROM questions WHERE id_quiz = ?", SDLC_QUIZ) == 4


def test_tc05g_database_foreign_keys_prevent_orphan_records(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM quizzes WHERE id_quiz = ?", (SDLC_QUIZ,))      # has questions
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO questions (id_quiz, text_question, option_a, option_b, option_c, option_d, "
                     "correct_option) VALUES (999, 'x', 'a', 'b', 'c', 'd', 'A')")  # no such quiz


def test_tc05h_report_reflects_current_records_and_ignores_cancelled(conn, admin, student, student2):
    a1 = ac.start_attempt(conn, student, SDLC_QUIZ)
    for qid, opt in SDLC_ANSWERS.items():
        ac.save_answer(conn, student, a1, qid, opt)
    ac.submit_attempt(conn, student, a1)                                        # 100 %
    a2 = ac.start_attempt(conn, student2, SDLC_QUIZ)
    ac.save_answer(conn, student2, a2, 1, "B")
    ac.submit_attempt(conn, student2, a2)                                       # 25 %
    sdlc = lambda: next(r for r in reports.quiz_average_report(conn, admin) if r["id_quiz"] == SDLC_QUIZ)
    assert (sdlc()["attempts"], sdlc()["average"]) == (2, 62.5)
    au.admin_set_status(conn, admin, a2, "Cancelled")
    assert (sdlc()["attempts"], sdlc()["average"]) == (1, 100.0)
    stats = reports.dashboard_stats(conn, admin)
    assert (stats["questions"], stats["published"], stats["submitted"]) == (11, 3, 1)


def test_tc05i_web_admin_adds_question_with_feedback(client):
    client.post("/login", data={"username": "admin", "password": "Admin@123"})
    r = client.post("/admin/questions", data=dict(NEW_Q, id_quiz=DRAFT_QUIZ), follow_redirects=True)
    assert b"Question saved to the bank." in r.data
    r = client.post("/admin/questions", data=dict(NEW_Q, id_quiz=DRAFT_QUIZ, correct_option="X"), follow_redirects=True)
    assert b"The correct answer must be A, B, C or D." in r.data
