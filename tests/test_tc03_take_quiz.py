"""TC-03 — FR-3 Take & submit a quiz (Create) — NFR-4 reliability, NFR-5 time constraint."""
from datetime import timedelta

import pytest

from src.errors import PermissionDenied, StateError, ValidationError
from src.transactions import attempt_create as ac
from src.transactions.common import utc_now
from tests.conftest import DRAFT_QUIZ, SDLC_ANSWERS, SDLC_QUIZ


def answer_all(conn, student, id_attempt, answers, now=None):
    for qid, opt in answers.items():
        ac.save_answer(conn, student, id_attempt, qid, opt, now=now)


def test_tc03a_start_creates_attempt_linked_to_student_and_quiz(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    row = conn.execute("SELECT * FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()
    assert (row["id_user"], row["id_quiz"], row["status"], row["score"]) == (student["id_user"], SDLC_QUIZ, "In_Progress", None)


def test_tc03b_unpublished_or_missing_quiz_is_blocked(conn, student):
    with pytest.raises(StateError):
        ac.start_attempt(conn, student, DRAFT_QUIZ)
    with pytest.raises(StateError):
        ac.start_attempt(conn, student, 999)


def test_tc03c_second_attempt_on_same_quiz_is_blocked(conn, student):
    ac.start_attempt(conn, student, SDLC_QUIZ)
    with pytest.raises(StateError):
        ac.start_attempt(conn, student, SDLC_QUIZ)


def test_tc03d_submit_grades_automatically(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    answers = dict(SDLC_ANSWERS)
    answers[4] = "A"                                        # one wrong answer
    answer_all(conn, student, id_attempt, answers)
    result = ac.submit_attempt(conn, student, id_attempt)
    assert (result["correct"], result["total"], result["score"]) == (3, 4, 75.0)
    row = conn.execute("SELECT status, score FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()
    assert (row["status"], row["score"]) == ("Submitted", 75.0)


def test_tc03e_invalid_answers_are_rejected(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    with pytest.raises(ValidationError):
        ac.save_answer(conn, student, id_attempt, 1, "E")            # not A-D
    with pytest.raises(ValidationError):
        ac.save_answer(conn, student, id_attempt, 6, "A")            # question of another quiz


def test_tc03f_same_attempt_cannot_be_scored_twice(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    answer_all(conn, student, id_attempt, SDLC_ANSWERS)
    ac.submit_attempt(conn, student, id_attempt)
    with pytest.raises(StateError):
        ac.submit_attempt(conn, student, id_attempt)
    assert conn.execute("SELECT score FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()[0] == 100.0


def test_tc03g_admin_cannot_take_a_quiz(conn, admin):
    with pytest.raises(PermissionDenied):
        ac.start_attempt(conn, admin, SDLC_QUIZ)


def test_tc03h_timer_expiry_auto_submits_saved_answers(conn, student):
    start = utc_now()
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ, now=start)
    ac.save_answer(conn, student, id_attempt, 1, "B", now=start + timedelta(minutes=5))
    late = start + timedelta(minutes=16)                             # quiz lasts 15 minutes
    with pytest.raises(StateError, match="Time is up"):
        ac.save_answer(conn, student, id_attempt, 2, "A", now=late)
    row = conn.execute("SELECT status, score, answers FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()
    assert row["status"] == "Submitted" and row["score"] == 25.0      # only the saved answer counted
    assert row["answers"] == '{"1": "B"}'


def test_tc03i_correct_answers_are_not_sent_to_the_student(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    view = ac.get_attempt_view(conn, student, id_attempt)
    assert len(view["questions"]) == 4
    assert all("correct_option" not in q for q in view["questions"])
    assert 0 < view["seconds_left"] <= 15 * 60


def test_tc03j_web_submit_warns_about_unanswered_then_confirms(client):
    client.post("/login", data={"username": "student1", "password": "Student@123"})
    client.post("/quizzes/1/start")
    client.post("/attempts/1/answer", data={"id_question": 1, "q": 1, "option": "B", "action": "save"})
    r = client.post("/attempts/1/submit", follow_redirects=True)
    assert b"not answered yet" in r.data                             # warning banner first
    r = client.post("/attempts/1/submit", data={"confirm": 1}, follow_redirects=True)
    assert b"your score: 1 / 4 (25.0%)" in r.data                    # confirmation with score
