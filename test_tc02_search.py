"""TC-02 — FR-2 Browse & search quizzes (Read) — NFR-2 performance."""
import time

import pytest

from src.catalog.search import list_topics, search_quizzes
from src.errors import ValidationError


def titles(rows):
    return sorted(r["title_quiz"] for r in rows)


def test_tc02a_lists_only_published_quizzes(conn):
    rows = search_quizzes(conn)
    assert titles(rows) == ["Requirements Engineering", "SDLC Models Basics", "UML Use Case Diagrams"]
    assert all(r["status"] == "Published" for r in rows)   # the Draft quiz is hidden


def test_tc02b_title_keyword_is_partial_and_case_insensitive(conn):
    assert titles(search_quizzes(conn, title="uml")) == ["UML Use Case Diagrams"]
    assert titles(search_quizzes(conn, title="  basics ")) == ["SDLC Models Basics"]


def test_tc02c_topic_and_difficulty_filters_combine(conn):
    assert titles(search_quizzes(conn, topic="Modeling", difficulty="Hard")) == ["UML Use Case Diagrams"]
    assert search_quizzes(conn, topic="Modeling", difficulty="Easy") == []
    assert "Testing" not in list_topics(conn)               # topic of a Draft quiz is not offered


def test_tc02d_invalid_difficulty_is_rejected(conn):
    with pytest.raises(ValidationError):
        search_quizzes(conn, difficulty="Impossible")


@pytest.mark.parametrize("text", ["' OR 1=1 --", "%", "_", "\"; DROP TABLE quizzes; --"])
def test_tc02e_special_characters_are_treated_as_text(conn, text):
    assert search_quizzes(conn, title=text) == []           # parameterized query: no injection
    assert conn.execute("SELECT COUNT(*) FROM quizzes").fetchone()[0] == 4


def test_tc02f_search_is_fast_on_a_large_catalog(conn, admin):
    conn.executemany(
        "INSERT INTO quizzes (id_user, title_quiz, topic, difficulty, num_questions, status) "
        "VALUES (?, ?, ?, ?, 5, 'Published')",
        [(admin["id_user"], "Practice quiz %d" % i, "Topic %d" % (i % 20), ("Easy", "Medium", "Hard")[i % 3])
         for i in range(5000)],
    )
    conn.commit()
    start = time.perf_counter()
    rows = search_quizzes(conn, title="practice", topic="Topic 7", difficulty="Medium")
    elapsed = time.perf_counter() - start
    assert rows and elapsed < 3.0                            # NFR-2: within 3 seconds


def test_tc02g_web_search_shows_results_and_empty_message(client):
    client.post("/login", data={"username": "student1", "password": "Student@123"})
    r = client.get("/quizzes?difficulty=Hard")
    assert b"UML Use Case Diagrams" in r.data and b"Requirements Engineering" not in r.data
    r = client.get("/quizzes?title=zzz")
    assert b"No quizzes match your search." in r.data
