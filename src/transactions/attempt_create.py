"""FR-3 — Take & submit a quiz (Create).

A signed-in student starts a new attempt on a *published* quiz, answers its
questions and submits; the attempt is graded automatically on submission and
the score is shown with a confirmation (Stage 1 FR-3 acceptance criterion).
"""
from src.auth.login import require_role
from src.errors import StateError
from src.transactions import common


def start_attempt(conn, user, id_quiz, now=None):
    """Create an In_Progress attempt and return its id.

    Blocked when the quiz is not published, has no questions, or the student
    already has a counted (not cancelled) attempt on it.
    """
    require_role(user, "User")
    quiz = conn.execute("SELECT * FROM quizzes WHERE id_quiz = ?", (id_quiz,)).fetchone()
    if quiz is None or quiz["status"] != "Published":
        raise StateError("This quiz is not available.")
    if quiz["num_questions"] == 0:
        raise StateError("This quiz has no questions yet.")
    existing = conn.execute(
        "SELECT id_attempt, status FROM attempts "
        " WHERE id_user = ? AND id_quiz = ? AND status <> 'Cancelled'",
        (user["id_user"], id_quiz),
    ).fetchone()
    if existing is not None:
        if existing["status"] == "In_Progress":
            raise StateError("You already have an attempt in progress on this quiz — resume it from My Attempts.")
        raise StateError("You have already taken this quiz. Request a re-attempt from My Attempts.")
    cur = conn.execute(
        "INSERT INTO attempts (id_user, id_quiz, date_attempt, answers, status) "
        "VALUES (?, ?, ?, '{}', 'In_Progress')",
        (user["id_user"], id_quiz, common.to_text(now or common.utc_now())),
    )
    conn.commit()
    return cur.lastrowid


def get_attempt_view(conn, user, id_attempt, now=None):
    """Everything UI-3 shows. The correct answers are never included (NFR-3).

    Opening an attempt whose time is over submits it automatically first (NFR-5).
    """
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    auto = common.auto_submit_if_expired(conn, attempt, now)
    questions = [
        dict(r)
        for r in conn.execute(
            "SELECT id_question, text_question, option_a, option_b, option_c, option_d "
            "  FROM questions WHERE id_quiz = ? ORDER BY id_question",
            (attempt["id_quiz"],),
        ).fetchall()
    ]
    return {
        "attempt": attempt,
        "questions": questions,
        "seconds_left": common.seconds_left(attempt, now) if attempt["status"] == "In_Progress" else 0,
        "unanswered": [q["id_question"] for q in questions if str(q["id_question"]) not in attempt["answers"]],
        "auto_submitted": auto,
    }


def save_answer(conn, user, id_attempt, id_question, option, now=None):
    """Save one answer while the attempt is in progress and the timer is running."""
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    if common.auto_submit_if_expired(conn, attempt, now):
        raise StateError("Time is up — your attempt was submitted automatically with the answers saved so far.")
    common.require_in_progress(attempt)
    option = common.check_option(option)
    common.check_question_in_quiz(conn, id_question, attempt["id_quiz"])
    answers = dict(attempt["answers"])
    answers[str(id_question)] = option
    common.write_answers(conn, attempt, answers)
    return answers


def submit_attempt(conn, user, id_attempt, now=None):
    """Grade and submit; returns {"correct", "total", "score", "unanswered", "auto"}."""
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    auto = common.auto_submit_if_expired(conn, attempt, now)
    if auto:
        auto.update(unanswered=None, auto=True)
        return auto
    common.require_in_progress(attempt)
    total = attempt["num_questions"]
    unanswered = total - len(attempt["answers"])
    result = common.finalize(conn, attempt)
    result.update(unanswered=max(0, unanswered), auto=False)
    return result
