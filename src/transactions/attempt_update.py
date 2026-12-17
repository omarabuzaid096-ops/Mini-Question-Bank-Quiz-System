"""FR-4 — Modify or cancel an attempt (Update).

Student side (UI-4): change answers before the final submission, cancel an
attempt in progress, or ask the instructor for a re-attempt after submitting.
Instructor side (UI-5): set an attempt's status (completed / cancelled) and
approve or reject re-attempt requests. Cancelled attempts never count in
results (Stage 1 FR-4 acceptance criterion).
"""
from src.auth.login import require_role
from src.errors import StateError, ValidationError
from src.transactions import common


# ----------------------------------------------------------------- student side
def list_my_attempts(conn, user):
    require_role(user, "User")
    rows = conn.execute(
        "SELECT a.id_attempt, a.id_quiz, q.title_quiz, a.date_attempt, a.status, a.score, "
        "       q.num_questions "
        "  FROM attempts a JOIN quizzes q ON q.id_quiz = a.id_quiz "
        " WHERE a.id_user = ? ORDER BY a.id_attempt DESC",
        (user["id_user"],),
    ).fetchall()
    return [dict(r) for r in rows]


def modify_answer(conn, user, id_attempt, id_question, option, now=None):
    """Change (or clear, with option=None) an answer before final submission."""
    require_role(user, "User")
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    if common.auto_submit_if_expired(conn, attempt, now):
        raise StateError("Time is up — your attempt was submitted automatically with the answers saved so far.")
    common.require_in_progress(attempt)
    common.check_question_in_quiz(conn, id_question, attempt["id_quiz"])
    answers = dict(attempt["answers"])
    if option is None or option == "":
        answers.pop(str(id_question), None)
    else:
        answers[str(id_question)] = common.check_option(option)
    common.write_answers(conn, attempt, answers)
    return answers


def cancel_attempt(conn, user, id_attempt):
    """Cancel an attempt that is still in progress; it is never counted."""
    require_role(user, "User")
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    common.require_in_progress(attempt)
    with conn:
        conn.execute(
            "UPDATE attempts SET status = 'Cancelled', score = NULL "
            " WHERE id_attempt = ? AND status = 'In_Progress'",
            (id_attempt,),
        )


def request_reattempt(conn, user, id_attempt):
    """After submitting, ask the instructor for another try (UI-4 → UI-5)."""
    require_role(user, "User")
    attempt = common.load_attempt(conn, id_attempt, user["id_user"])
    if attempt["status"] != "Submitted":
        raise StateError("A re-attempt can only be requested for a submitted attempt.")
    with conn:
        conn.execute(
            "UPDATE attempts SET status = 'Reattempt_Req' WHERE id_attempt = ? AND status = 'Submitted'",
            (id_attempt,),
        )


# -------------------------------------------------------------- instructor side
ADMIN_STATUSES = ("Submitted", "Cancelled")  # "completed" / "cancelled" in Stage 1 FR-4


def list_attempts_for_admin(conn, admin, status=None):
    require_role(admin, "Admin")
    sql = ("SELECT a.id_attempt, u.name_full, u.username, q.title_quiz, a.date_attempt, a.status, a.score "
           "  FROM attempts a JOIN users u ON u.id_user = a.id_user JOIN quizzes q ON q.id_quiz = a.id_quiz")
    params = []
    if status:
        sql += " WHERE a.status = ?"
        params.append(status)
    sql += " ORDER BY a.id_attempt DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def admin_set_status(conn, admin, id_attempt, new_status, now=None):
    """Mark an attempt completed (grades it if still in progress) or cancelled."""
    require_role(admin, "Admin")
    if new_status not in ADMIN_STATUSES:
        raise ValidationError("Status must be Submitted (completed) or Cancelled.")
    attempt = common.load_attempt(conn, id_attempt)
    if attempt["status"] == new_status:
        raise StateError("The attempt already has this status.")
    if new_status == "Submitted":
        if attempt["status"] != "In_Progress":
            raise StateError("Only an attempt in progress can be marked completed.")
        return common.finalize(conn, attempt)
    with conn:
        conn.execute("UPDATE attempts SET status = 'Cancelled', score = NULL WHERE id_attempt = ?", (id_attempt,))
    return None


def approve_reattempt(conn, admin, id_attempt):
    """Approve: the old attempt becomes Cancelled (not counted), so the student may start again."""
    require_role(admin, "Admin")
    attempt = common.load_attempt(conn, id_attempt)
    if attempt["status"] != "Reattempt_Req":
        raise StateError("There is no pending re-attempt request for this attempt.")
    with conn:
        conn.execute(
            "UPDATE attempts SET status = 'Cancelled', score = NULL "
            " WHERE id_attempt = ? AND status = 'Reattempt_Req'",
            (id_attempt,),
        )


def reject_reattempt(conn, admin, id_attempt):
    """Reject: the attempt goes back to Submitted and keeps its score."""
    require_role(admin, "Admin")
    attempt = common.load_attempt(conn, id_attempt)
    if attempt["status"] != "Reattempt_Req":
        raise StateError("There is no pending re-attempt request for this attempt.")
    with conn:
        conn.execute(
            "UPDATE attempts SET status = 'Submitted' WHERE id_attempt = ? AND status = 'Reattempt_Req'",
            (id_attempt,),
        )
