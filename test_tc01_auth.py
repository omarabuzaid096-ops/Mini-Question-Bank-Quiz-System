"""TC-01 — FR-1 Sign in & roles (NFR-3 security, IMP-3 access control)."""
import pytest

from src.auth.login import GENERIC_LOGIN_ERROR, authenticate, home_screen_for, require_role
from src.errors import AuthError, PermissionDenied
from tests.conftest import login


def test_tc01a_valid_student_login_opens_student_screen(conn):
    user = authenticate(conn, "student1", "Student@123")
    assert user["role"] == "User"
    assert home_screen_for(user) == "browse_quizzes"      # UI-2
    assert "password" not in user                          # hash never leaves Tier 2


def test_tc01b_valid_admin_login_opens_admin_dashboard(conn):
    user = authenticate(conn, "admin", "Admin@123")
    assert user["role"] == "Admin"
    assert home_screen_for(user) == "admin_dashboard"     # UI-5


@pytest.mark.parametrize("username,password", [
    ("student1", "wrong-password"),   # wrong password
    ("nobody", "Student@123"),        # unknown username
])
def test_tc01c_invalid_credentials_rejected_with_same_message(conn, username, password):
    with pytest.raises(AuthError) as err:
        authenticate(conn, username, password)
    assert str(err.value) == GENERIC_LOGIN_ERROR           # does not reveal which field was wrong


@pytest.mark.parametrize("username,password", [("", "x"), ("student1", ""), ("   ", "   ")])
def test_tc01d_empty_fields_rejected(conn, username, password):
    with pytest.raises(AuthError):
        authenticate(conn, username, password)


def test_tc01e_passwords_are_stored_hashed(conn):
    stored = conn.execute("SELECT password FROM users WHERE username = 'student1'").fetchone()[0]
    assert stored != "Student@123" and len(stored) > 40


def test_tc01f_role_guard_blocks_wrong_role(student):
    with pytest.raises(PermissionDenied):
        require_role(student, "Admin")
    with pytest.raises(PermissionDenied):
        require_role(None, "User")                         # not signed in


def test_tc01g_web_login_redirects_by_role_and_shows_error(client):
    bad = login(client, "student1", "wrong")
    assert bad.status_code == 401 and b"Invalid username or password" in bad.data
    ok = login(client, "student1", "Student@123")
    assert ok.status_code == 302 and ok.headers["Location"].endswith("/quizzes")


def test_tc01h_student_session_cannot_open_admin_pages(client):
    login(client, "student1", "Student@123")
    assert client.get("/admin").status_code == 403
    assert client.post("/admin/questions/1/delete").status_code == 403


def test_tc01i_signed_out_user_is_sent_to_login(client):
    r = client.get("/my-attempts")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
