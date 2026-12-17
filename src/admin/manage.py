"""FR-5 — Manage the question bank and quizzes (Admin only, Manage/Delete).

Every function calls ``require_role(user, "Admin")`` first, so a student
session is refused here in the logic tier, not only hidden in the screen
(NFR-3 / IMP-3). Changes are validated before they reach the database and
keep Quizzes.num_questions equal to the real number of questions (NFR-4).
"""
from src.auth.login import require_role
from src.catalog.search import DIFFICULTIES
from src.errors import NotFound, StateError, ValidationError
from src.transactions.common import OPTIONS

QUIZ_STATUSES = ("Draft", "Published", "Closed")


# ------------------------------------------------------------------ validation
def _text(value, field, max_len, required=True):
    value = (value or "").strip()
    if required and not value:
        raise ValidationError("%s is required." % field)
    if len(value) > max_len:
        raise ValidationError("%s must be %d characters or fewer." % (field, max_len))
    return value or None


def _difficulty(value):
    value = (value or "Easy").strip()
    if value not in DIFFICULTIES:
        raise ValidationError("Difficulty must be Easy, Medium or Hard.")
    return value


def _duration(value):
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Duration must be a whole number of minutes.")
    if not 1 <= minutes <= 180:
        raise ValidationError("Duration must be between 1 and 180 minutes.")
    return minutes


def _question_fields(data):
    fields = {
        "text_question": _text(data.get("text_question"), "Question text", 1000),
        "option_a": _text(data.get("option_a"), "Option A", 255),
        "option_b": _text(data.get("option_b"), "Option B", 255),
        "option_c": _text(data.get("option_c"), "Option C", 255),
        "option_d": _text(data.get("option_d"), "Option D", 255),
        "topic": _text(data.get("topic"), "Topic", 80, required=False),
        "difficulty": _difficulty(data.get("difficulty")),
    }
    correct = (data.get("correct_option") or "").strip().upper()
    if correct not in OPTIONS:
        raise ValidationError("The correct answer must be A, B, C or D.")
    fields["correct_option"] = correct
    return fields


def _get_quiz(conn, id_quiz):
    row = conn.execute("SELECT * FROM quizzes WHERE id_quiz = ?", (id_quiz,)).fetchone()
    if row is None:
        raise NotFound("Quiz not found.")
    return dict(row)


def _counted_attempts(conn, id_quiz):
    return conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE id_quiz = ? AND status <> 'Cancelled'", (id_quiz,)
    ).fetchone()[0]


def _sync_count(conn, id_quiz):
    conn.execute(
        "UPDATE quizzes SET num_questions = (SELECT COUNT(*) FROM questions WHERE id_quiz = ?) "
        " WHERE id_quiz = ?",
        (id_quiz, id_quiz),
    )


# ---------------------------------------------------------------------- quizzes
def list_quizzes(conn, admin):
    require_role(admin, "Admin")
    rows = conn.execute(
        "SELECT q.*, (SELECT COUNT(*) FROM attempts a WHERE a.id_quiz = q.id_quiz "
        "             AND a.status <> 'Cancelled') AS attempts_count, "
        "            (SELECT COUNT(*) FROM attempts a WHERE a.id_quiz = q.id_quiz) AS all_attempts "
        "  FROM quizzes q ORDER BY q.id_quiz DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def create_quiz(conn, admin, data):
    require_role(admin, "Admin")
    cur = conn.execute(
        "INSERT INTO quizzes (id_user, title_quiz, topic, difficulty, duration_min, status) "
        "VALUES (?, ?, ?, ?, ?, 'Draft')",
        (
            admin["id_user"],
            _text(data.get("title_quiz"), "Quiz title", 150),
            _text(data.get("topic"), "Topic", 80, required=False),
            _difficulty(data.get("difficulty")),
            _duration(data.get("duration_min", 15)),
        ),
    )
    conn.commit()
    return cur.lastrowid


def update_quiz(conn, admin, id_quiz, data):
    require_role(admin, "Admin")
    _get_quiz(conn, id_quiz)
    conn.execute(
        "UPDATE quizzes SET title_quiz = ?, topic = ?, difficulty = ?, duration_min = ? WHERE id_quiz = ?",
        (
            _text(data.get("title_quiz"), "Quiz title", 150),
            _text(data.get("topic"), "Topic", 80, required=False),
            _difficulty(data.get("difficulty")),
            _duration(data.get("duration_min", 15)),
            id_quiz,
        ),
    )
    conn.commit()


def set_quiz_status(conn, admin, id_quiz, status):
    """Publish, close or return a quiz to draft. A quiz needs questions to be published."""
    require_role(admin, "Admin")
    if status not in QUIZ_STATUSES:
        raise ValidationError("Status must be Draft, Published or Closed.")
    quiz = _get_quiz(conn, id_quiz)
    if status == "Published" and quiz["num_questions"] == 0:
        raise StateError("Add at least one question before publishing this quiz.")
    conn.execute("UPDATE quizzes SET status = ? WHERE id_quiz = ?", (status, id_quiz))
    conn.commit()


def delete_quiz(conn, admin, id_quiz):
    """Delete a quiz and its questions — refused while it has counted attempts (no orphan results)."""
    require_role(admin, "Admin")
    _get_quiz(conn, id_quiz)
    if conn.execute("SELECT COUNT(*) FROM attempts WHERE id_quiz = ?", (id_quiz,)).fetchone()[0]:
        raise StateError("This quiz has student attempts, so it cannot be deleted. Close it instead.")
    with conn:
        conn.execute("DELETE FROM questions WHERE id_quiz = ?", (id_quiz,))
        conn.execute("DELETE FROM quizzes WHERE id_quiz = ?", (id_quiz,))


# -------------------------------------------------------------------- questions
def list_questions(conn, admin, id_quiz=None):
    require_role(admin, "Admin")
    sql = ("SELECT qu.*, q.title_quiz FROM questions qu JOIN quizzes q ON q.id_quiz = qu.id_quiz")
    params = []
    if id_quiz:
        sql += " WHERE qu.id_quiz = ?"
        params.append(id_quiz)
    sql += " ORDER BY qu.id_question DESC"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def get_question(conn, admin, id_question):
    require_role(admin, "Admin")
    row = conn.execute("SELECT * FROM questions WHERE id_question = ?", (id_question,)).fetchone()
    if row is None:
        raise NotFound("Question not found.")
    return dict(row)


def add_question(conn, admin, id_quiz, data):
    require_role(admin, "Admin")
    _get_quiz(conn, id_quiz)
    if _counted_attempts(conn, id_quiz):
        raise StateError("Students have already taken this quiz, so its questions are locked.")
    f = _question_fields(data)
    with conn:
        cur = conn.execute(
            "INSERT INTO questions (id_quiz, text_question, option_a, option_b, option_c, option_d, "
            "                       correct_option, topic, difficulty) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (id_quiz, f["text_question"], f["option_a"], f["option_b"], f["option_c"], f["option_d"],
             f["correct_option"], f["topic"], f["difficulty"]),
        )
        _sync_count(conn, id_quiz)
    return cur.lastrowid


def update_question(conn, admin, id_question, data):
    require_role(admin, "Admin")
    q = get_question(conn, admin, id_question)
    if _counted_attempts(conn, q["id_quiz"]):
        raise StateError("Students have already taken this quiz, so its questions are locked.")
    f = _question_fields(data)
    conn.execute(
        "UPDATE questions SET text_question = ?, option_a = ?, option_b = ?, option_c = ?, option_d = ?, "
        "       correct_option = ?, topic = ?, difficulty = ? WHERE id_question = ?",
        (f["text_question"], f["option_a"], f["option_b"], f["option_c"], f["option_d"],
         f["correct_option"], f["topic"], f["difficulty"], id_question),
    )
    conn.commit()


def delete_question(conn, admin, id_question):
    require_role(admin, "Admin")
    q = get_question(conn, admin, id_question)
    if _counted_attempts(conn, q["id_quiz"]):
        raise StateError("Students have already taken this quiz, so its questions are locked.")
    with conn:
        conn.execute("DELETE FROM questions WHERE id_question = ?", (id_question,))
        _sync_count(conn, q["id_quiz"])
        # a published quiz left with no questions goes back to draft
        conn.execute(
            "UPDATE quizzes SET status = 'Draft' WHERE id_quiz = ? AND num_questions = 0", (q["id_quiz"],)
        )
