"""Shared rules for attempts (Tier 2: Attempt & Grading Engine + Timer & Integrity Guard).

Used by FR-3 (attempt_create.py) and FR-4 (attempt_update.py).
"""
import json
from datetime import datetime, timedelta, timezone

from src.errors import NotFound, StateError, ValidationError

OPTIONS = ("A", "B", "C", "D")
TIME_FMT = "%Y-%m-%d %H:%M:%S"


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def to_text(dt):
    return dt.strftime(TIME_FMT)


def from_text(text):
    return datetime.strptime(text, TIME_FMT)


def load_attempt(conn, id_attempt, id_user=None):
    """Attempt joined with its quiz; when ``id_user`` is given it must be the owner."""
    row = conn.execute(
        "SELECT a.*, q.title_quiz, q.duration_min, q.num_questions "
        "  FROM attempts a JOIN quizzes q ON q.id_quiz = a.id_quiz "
        " WHERE a.id_attempt = ?",
        (id_attempt,),
    ).fetchone()
    if row is None or (id_user is not None and row["id_user"] != id_user):
        raise NotFound("Attempt not found.")
    attempt = dict(row)
    attempt["answers"] = json.loads(attempt["answers"])
    return attempt


def deadline_of(attempt):
    return from_text(attempt["date_attempt"]) + timedelta(minutes=attempt["duration_min"])


def seconds_left(attempt, now=None):
    return max(0, int((deadline_of(attempt) - (now or utc_now())).total_seconds()))


def require_in_progress(attempt):
    if attempt["status"] != "In_Progress":
        raise StateError("This attempt is already %s and can no longer be changed."
                         % attempt["status"].replace("_", " ").lower())


def check_option(option):
    option = (option or "").strip().upper()
    if option not in OPTIONS:
        raise ValidationError("Choose one of the options A, B, C or D.")
    return option


def check_question_in_quiz(conn, id_question, id_quiz):
    row = conn.execute(
        "SELECT 1 FROM questions WHERE id_question = ? AND id_quiz = ?", (id_question, id_quiz)
    ).fetchone()
    if row is None:
        raise ValidationError("This question does not belong to the quiz.")


def write_answers(conn, attempt, answers):
    conn.execute(
        "UPDATE attempts SET answers = ? WHERE id_attempt = ? AND status = 'In_Progress'",
        (json.dumps(answers, sort_keys=True), attempt["id_attempt"]),
    )
    conn.commit()
    attempt["answers"] = answers


def grade(conn, attempt):
    """Compare saved answers with correct_option; return (correct, total, score %)."""
    rows = conn.execute(
        "SELECT id_question, correct_option FROM questions WHERE id_quiz = ?", (attempt["id_quiz"],)
    ).fetchall()
    total = len(rows)
    correct = sum(1 for r in rows if attempt["answers"].get(str(r["id_question"])) == r["correct_option"])
    score = round(correct * 100.0 / total, 2) if total else 0.0
    return correct, total, score


def finalize(conn, attempt):
    """Grade and mark the attempt Submitted in ONE atomic transaction (NFR-4).

    The UPDATE only matches an attempt that is still In_Progress, so the same
    attempt can never be scored twice (double click, two tabs, timer + button).
    """
    correct, total, score = grade(conn, attempt)
    with conn:  # commit on success, roll back on any error
        cur = conn.execute(
            "UPDATE attempts SET status = 'Submitted', score = ?, answers = ? "
            " WHERE id_attempt = ? AND status = 'In_Progress'",
            (score, json.dumps(attempt["answers"], sort_keys=True), attempt["id_attempt"]),
        )
        if cur.rowcount != 1:
            raise StateError("This attempt has already been submitted.")
    attempt.update(status="Submitted", score=score)
    return {"correct": correct, "total": total, "score": score}


def auto_submit_if_expired(conn, attempt, now=None):
    """NFR-5: when the timer has run out, submit with the answers saved so far.

    Returns the grading result if it auto-submitted, otherwise None.
    """
    if attempt["status"] == "In_Progress" and seconds_left(attempt, now) == 0:
        return finalize(conn, attempt)
    return None
