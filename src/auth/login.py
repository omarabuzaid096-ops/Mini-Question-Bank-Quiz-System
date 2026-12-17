"""FR-1 — Sign in & roles (Tier 2: Auth & Role Guard).

* ``authenticate`` checks a username/password against the Users table.
* ``require_role`` is the server-side guard every Admin action calls first
  (NFR-3 / IMP-3), so a student session can never reach Admin CRUD,
  even if the request does not come from the Admin screen.
"""
from werkzeug.security import check_password_hash, generate_password_hash

from src.db import row_to_dict
from src.errors import AuthError, PermissionDenied, ValidationError

ROLES = ("Admin", "User")
GENERIC_LOGIN_ERROR = "Invalid username or password. Please try again."


def hash_password(plain):
    if not plain or len(plain) < 6:
        raise ValidationError("Password must be at least 6 characters.")
    return generate_password_hash(plain)


def authenticate(conn, username, password):
    """Return the signed-in user (without the password hash) or raise AuthError.

    The same message is used for an unknown username and a wrong password,
    so the screen never reveals which of the two fields was wrong (UI-1 spec).
    """
    username = (username or "").strip()
    if not username or not password:
        raise AuthError("Please enter both username and password.")
    row = conn.execute(
        "SELECT id_user, name_full, username, password, role FROM users WHERE username = ?",
        (username,),
    ).fetchone()
    if row is None or not check_password_hash(row["password"], password):
        raise AuthError(GENERIC_LOGIN_ERROR)
    user = row_to_dict(row)
    user.pop("password")
    return user


def home_screen_for(user):
    """Where a successful login goes: Admin → UI-5, Student → UI-2."""
    return "admin_dashboard" if user["role"] == "Admin" else "browse_quizzes"


def require_role(user, role):
    """Raise PermissionDenied unless ``user`` is signed in with ``role``."""
    if user is None:
        raise PermissionDenied("Please sign in first.")
    if user.get("role") != role:
        raise PermissionDenied("You are not allowed to perform this action.")


def get_user(conn, id_user):
    row = conn.execute(
        "SELECT id_user, name_full, username, role FROM users WHERE id_user = ?", (id_user,)
    ).fetchone()
    return row_to_dict(row)


def create_user(conn, name_full, username, password, role="User"):
    """Used by the seed script and tests to add accounts."""
    if role not in ROLES:
        raise ValidationError("Role must be Admin or User.")
    if not (name_full or "").strip() or not (username or "").strip():
        raise ValidationError("Name and username are required.")
    exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if exists:
        raise ValidationError("This username is already taken.")
    cur = conn.execute(
        "INSERT INTO users (name_full, username, password, role) VALUES (?, ?, ?, ?)",
        (name_full.strip(), username.strip(), hash_password(password), role),
    )
    conn.commit()
    return cur.lastrowid
