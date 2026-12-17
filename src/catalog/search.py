"""FR-2 — Browse & search quizzes (Tier 2: Quiz Search Service).

Students only ever see *Published* quizzes. Filters are optional and combined;
the query is a single parameterized SELECT on the indexed Quizzes table
(NFR-2 / IMP-2: no loops over rows, no string-built SQL).
"""
from src.errors import ValidationError

DIFFICULTIES = ("Easy", "Medium", "Hard")


def search_quizzes(conn, title=None, topic=None, difficulty=None, id_user=None):
    """Return published quizzes matching the filters, newest first.

    ``id_user`` (optional) adds the student's own attempt status per quiz,
    so the screen can show "Start" or "View result".
    """
    title = (title or "").strip()
    topic = (topic or "").strip()
    difficulty = (difficulty or "").strip()
    if difficulty and difficulty not in DIFFICULTIES:
        raise ValidationError("Difficulty must be Easy, Medium or Hard.")
    if len(title) > 150:
        raise ValidationError("Search text is too long (150 characters maximum).")

    sql = [
        "SELECT q.id_quiz, q.title_quiz, q.topic, q.difficulty, q.num_questions,",
        "       q.duration_min, q.status,",
        "       (SELECT a.status FROM attempts a",
        "         WHERE a.id_quiz = q.id_quiz AND a.id_user = ? AND a.status <> 'Cancelled')",
        "         AS my_status",
        "  FROM quizzes q",
        " WHERE q.status = 'Published'",
    ]
    params = [id_user]
    if title:
        sql.append("   AND q.title_quiz LIKE ? ESCAPE '\\'")
        params.append("%" + title.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    if topic:
        sql.append("   AND q.topic = ?")
        params.append(topic)
    if difficulty:
        sql.append("   AND q.difficulty = ?")
        params.append(difficulty)
    sql.append(" ORDER BY q.id_quiz DESC")
    return [dict(r) for r in conn.execute("\n".join(sql), params).fetchall()]


def list_topics(conn):
    """Topics of published quizzes, for the Topic drop-down on UI-2."""
    rows = conn.execute(
        "SELECT DISTINCT topic FROM quizzes WHERE status = 'Published' AND topic IS NOT NULL "
        "ORDER BY topic"
    ).fetchall()
    return [r["topic"] for r in rows]
