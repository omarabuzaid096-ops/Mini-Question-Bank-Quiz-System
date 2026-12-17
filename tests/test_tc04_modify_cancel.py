"""TC-04 — FR-4 Modify or cancel an attempt (Update) — NFR-4 reliability."""
import sqlite3

import pytest

from src.admin.reports import quiz_average_report
from src.errors import NotFound, PermissionDenied, StateError, ValidationError
from src.transactions import attempt_create as ac
from src.transactions import attempt_update as au
from tests.conftest import SDLC_ANSWERS, SDLC_QUIZ


def submitted_attempt(conn, student, answers=SDLC_ANSWERS):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    for qid, opt in answers.items():
        ac.save_answer(conn, student, id_attempt, qid, opt)
    ac.submit_attempt(conn, student, id_attempt)
    return id_attempt


def test_tc04a_answers_can_be_changed_or_cleared_before_submission(conn, student):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    ac.save_answer(conn, student, id_attempt, 1, "A")
    au.modify_answer(conn, student, id_attempt, 1, "B")               # change
    au.modify_answer(conn, student, id_attempt, 2, "A")
    au.modify_answer(conn, student, id_attempt, 2, None)              # clear
    stored = conn.execute("SELECT answers FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()[0]
    assert stored == '{"1": "B"}'


def test_tc04b_cancel_marks_attempt_cancelled_and_not_counted(conn, student, admin):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    au.cancel_attempt(conn, student, id_attempt)
    row = conn.execute("SELECT status, score FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()
    assert (row["status"], row["score"]) == ("Cancelled", None)
    sdlc = next(r for r in quiz_average_report(conn, admin) if r["id_quiz"] == SDLC_QUIZ)
    assert sdlc["attempts"] == 0


def test_tc04c_submitted_attempt_cannot_be_modified_or_cancelled(conn, student):
    id_attempt = submitted_attempt(conn, student)
    with pytest.raises(StateError):
        au.modify_answer(conn, student, id_attempt, 1, "D")
    with pytest.raises(StateError):
        au.cancel_attempt(conn, student, id_attempt)


def test_tc04d_reattempt_request_approved_cancels_old_attempt_and_allows_new_one(conn, student, admin):
    old = submitted_attempt(conn, student)
    au.request_reattempt(conn, student, old)
    assert conn.execute("SELECT status FROM attempts WHERE id_attempt = ?", (old,)).fetchone()[0] == "Reattempt_Req"
    au.approve_reattempt(conn, admin, old)
    assert conn.execute("SELECT status FROM attempts WHERE id_attempt = ?", (old,)).fetchone()[0] == "Cancelled"
    new = ac.start_attempt(conn, student, SDLC_QUIZ)                  # allowed again
    assert new != old


def test_tc04e_rejected_request_keeps_original_score(conn, student, admin):
    id_attempt = submitted_attempt(conn, student)
    au.request_reattempt(conn, student, id_attempt)
    au.reject_reattempt(conn, admin, id_attempt)
    row = conn.execute("SELECT status, score FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()
    assert (row["status"], row["score"]) == ("Submitted", 100.0)
    with pytest.raises(StateError):
        ac.start_attempt(conn, student, SDLC_QUIZ)                    # still one counted attempt


def test_tc04f_students_cannot_approve_or_touch_other_students_attempts(conn, student, student2):
    id_attempt = submitted_attempt(conn, student)
    au.request_reattempt(conn, student, id_attempt)
    with pytest.raises(PermissionDenied):
        au.approve_reattempt(conn, student, id_attempt)               # Admin-only action
    with pytest.raises(NotFound):
        au.request_reattempt(conn, student2, id_attempt)              # not the owner


def test_tc04g_admin_can_complete_or_cancel_an_attempt(conn, student, admin):
    id_attempt = ac.start_attempt(conn, student, SDLC_QUIZ)
    ac.save_answer(conn, student, id_attempt, 1, "B")
    result = au.admin_set_status(conn, admin, id_attempt, "Submitted")  # "completed"
    assert result["score"] == 25.0
    au.admin_set_status(conn, admin, id_attempt, "Cancelled")
    assert conn.execute("SELECT status FROM attempts WHERE id_attempt = ?", (id_attempt,)).fetchone()[0] == "Cancelled"
    with pytest.raises(ValidationError):
        au.admin_set_status(conn, admin, id_attempt, "Deleted")


def test_tc04h_database_blocks_two_counted_attempts_even_without_the_app(conn, student):
    ac.start_attempt(conn, student, SDLC_QUIZ)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO attempts (id_user, id_quiz, date_attempt, status) VALUES (?, ?, '2026-12-01 10:00:00', 'Submitted')",
            (student["id_user"], SDLC_QUIZ),
        )


def test_tc04i_web_cancel_shows_confirmation_banner(client):
    client.post("/login", data={"username": "student1", "password": "Student@123"})
    client.post("/quizzes/1/start")
    r = client.post("/attempts/1/cancel", follow_redirects=True)
    assert b"Attempt cancelled. It will not count in your results." in r.data
    assert b"(not counted)" in r.data
