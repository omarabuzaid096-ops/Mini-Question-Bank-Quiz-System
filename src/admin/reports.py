"""FR-5 — Reports for the Admin dashboard (UI-5).

All figures are computed by the database at request time, so they always
reflect the current records. Cancelled attempts are never counted (FR-4).
"""
from src.auth.login import require_role

COUNTED = "('Submitted', 'Reattempt_Req')"  # graded attempts that still count


def dashboard_stats(conn, admin):
    require_role(admin, "Admin")
    one = lambda sql: conn.execute(sql).fetchone()[0]
    avg = one("SELECT AVG(score) FROM attempts WHERE status IN %s" % COUNTED)
    return {
        "questions": one("SELECT COUNT(*) FROM questions"),
        "published": one("SELECT COUNT(*) FROM quizzes WHERE status = 'Published'"),
        "submitted": one("SELECT COUNT(*) FROM attempts WHERE status IN %s" % COUNTED),
        "average": round(avg, 1) if avg is not None else None,
        "pending_reattempts": one("SELECT COUNT(*) FROM attempts WHERE status = 'Reattempt_Req'"),
    }


def quiz_average_report(conn, admin):
    """Average score and number of counted attempts per quiz."""
    require_role(admin, "Admin")
    rows = conn.execute(
        "SELECT q.id_quiz, q.title_quiz, q.status, "
        "       COUNT(a.id_attempt) AS attempts, ROUND(AVG(a.score), 1) AS average "
        "  FROM quizzes q LEFT JOIN attempts a "
        "    ON a.id_quiz = q.id_quiz AND a.status IN %s "
        " GROUP BY q.id_quiz ORDER BY q.title_quiz" % COUNTED
    ).fetchall()
    return [dict(r) for r in rows]
