"""Tier 1 — Presentation layer (Flask routes for screens UI-1 … UI-5).

This file only reads the form, calls the business-logic tier (src/auth,
src/catalog, src/transactions, src/admin) and shows the result with a clear
success / error / warning banner (IMP-1 / NFR-1). It contains no SQL and no
business rules: role checks are repeated in Tier 2 (IMP-3).
"""
import os
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

from src import db
from src.admin import manage, reports
from src.auth import login as auth
from src.catalog import search
from src.errors import PermissionDenied, QuizSystemError
from src.transactions import attempt_create, attempt_update


def create_app(db_path=None, secret_key=None):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = secret_key or os.environ.get("QUIZ_SECRET_KEY", "dev-only-change-me")
    app.config["DB_PATH"] = db_path

    # ------------------------------------------------------------- per request
    def get_db():
        if "db" not in g:
            g.db = db.connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.before_request
    def load_user():
        uid = session.get("id_user")
        g.user = auth.get_user(get_db(), uid) if uid else None

    STATUS_LABELS = {"In_Progress": "In progress", "Submitted": "Submitted",
                     "Cancelled": "Cancelled", "Reattempt_Req": "Re-attempt requested"}
    app.jinja_env.filters["status_label"] = lambda s: STATUS_LABELS.get(s, s)

    @app.context_processor
    def inject_user():
        return {"user": g.get("user")}

    def login_required(role=None):
        def deco(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                if g.user is None:
                    flash("Please sign in first.", "error")
                    return redirect(url_for("login"))
                if role and g.user["role"] != role:
                    abort(403)
                return view(*args, **kwargs)
            return wrapped
        return deco

    def back(default):
        return redirect(request.form.get("next") or request.referrer or url_for(default))

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("error.html", code=403,
                               message="You are not allowed to open this page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", code=404, message="Page not found."), 404

    # ---------------------------------------------------------------- UI-1 FR-1
    @app.route("/")
    def index():
        if g.user is None:
            return redirect(url_for("login"))
        return redirect(url_for(auth.home_screen_for(g.user)))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            try:
                user = auth.authenticate(get_db(), request.form.get("username"), request.form.get("password"))
            except QuizSystemError as e:
                flash(str(e), "error")
                return render_template("login.html", username=request.form.get("username", "")), 401
            session.clear()
            session["id_user"] = user["id_user"]
            flash("Welcome, %s." % user["name_full"], "success")
            return redirect(url_for(auth.home_screen_for(user)))
        return render_template("login.html", username="")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("login"))

    # ---------------------------------------------------------------- UI-2 FR-2
    @app.route("/quizzes")
    @login_required("User")
    def browse_quizzes():
        f = {k: request.args.get(k, "") for k in ("title", "topic", "difficulty")}
        try:
            quizzes = search.search_quizzes(get_db(), id_user=g.user["id_user"], **f)
        except QuizSystemError as e:
            flash(str(e), "error")
            quizzes = []
        return render_template("quizzes.html", quizzes=quizzes, filters=f,
                               topics=search.list_topics(get_db()), difficulties=search.DIFFICULTIES)

    # ---------------------------------------------------------------- UI-3 FR-3
    @app.route("/quizzes/<int:id_quiz>/start", methods=["POST"])
    @login_required("User")
    def start_quiz(id_quiz):
        try:
            id_attempt = attempt_create.start_attempt(get_db(), g.user, id_quiz)
        except QuizSystemError as e:
            flash(str(e), "error")
            return redirect(url_for("browse_quizzes"))
        flash("Attempt started. Good luck!", "success")
        return redirect(url_for("take_quiz", id_attempt=id_attempt))

    @app.route("/attempts/<int:id_attempt>")
    @login_required("User")
    def take_quiz(id_attempt):
        try:
            view = attempt_create.get_attempt_view(get_db(), g.user, id_attempt)
        except QuizSystemError as e:
            flash(str(e), "error")
            return redirect(url_for("my_attempts"))
        if view["auto_submitted"]:
            flash("Time is up — your attempt was submitted automatically. Score: %s%%." %
                  view["auto_submitted"]["score"], "warning")
        if view["attempt"]["status"] != "In_Progress":
            return render_template("result.html", view=view)
        qs = view["questions"]
        n = min(max(request.args.get("q", 1, type=int), 1), len(qs))
        return render_template("take_quiz.html", view=view, n=n, question=qs[n - 1])

    @app.route("/attempts/<int:id_attempt>/answer", methods=["POST"])
    @login_required("User")
    def answer(id_attempt):
        n = request.form.get("q", 1, type=int)
        go = request.form.get("go", type=int) or n
        option = request.form.get("option")
        id_question = request.form.get("id_question", type=int)
        try:
            if request.form.get("action") == "clear":
                attempt_update.modify_answer(get_db(), g.user, id_attempt, id_question, None)
                flash("Answer cleared.", "success")
            elif option:
                attempt_create.save_answer(get_db(), g.user, id_attempt, id_question, option)
                if request.form.get("action") == "save":
                    flash("Answer saved.", "success")
        except QuizSystemError as e:
            flash(str(e), "error")
        return redirect(url_for("take_quiz", id_attempt=id_attempt, q=go))

    @app.route("/attempts/<int:id_attempt>/submit", methods=["POST"])
    @login_required("User")
    def submit(id_attempt):
        conn = get_db()
        try:
            view = attempt_create.get_attempt_view(conn, g.user, id_attempt)
            missing = len(view["unanswered"])
            if missing and view["attempt"]["status"] == "In_Progress" and not request.form.get("confirm"):
                flash("%d question(s) are not answered yet. Press “Submit anyway” to submit now." % missing, "warning")
                return redirect(url_for("take_quiz", id_attempt=id_attempt, confirm=1))
            result = attempt_create.submit_attempt(conn, g.user, id_attempt)
            flash("Quiz submitted and graded automatically — your score: %d / %d (%s%%)." %
                  (result["correct"], result["total"], result["score"]), "success")
        except QuizSystemError as e:
            flash(str(e), "error")
        return redirect(url_for("take_quiz", id_attempt=id_attempt))

    # ---------------------------------------------------------------- UI-4 FR-4
    @app.route("/my-attempts")
    @login_required("User")
    def my_attempts():
        return render_template("my_attempts.html", attempts=attempt_update.list_my_attempts(get_db(), g.user))

    @app.route("/attempts/<int:id_attempt>/cancel", methods=["POST"])
    @login_required("User")
    def cancel(id_attempt):
        try:
            attempt_update.cancel_attempt(get_db(), g.user, id_attempt)
            flash("Attempt cancelled. It will not count in your results.", "success")
        except QuizSystemError as e:
            flash(str(e), "error")
        return redirect(url_for("my_attempts"))

    @app.route("/attempts/<int:id_attempt>/reattempt", methods=["POST"])
    @login_required("User")
    def reattempt(id_attempt):
        try:
            attempt_update.request_reattempt(get_db(), g.user, id_attempt)
            flash("Re-attempt request sent. The instructor will review it.", "success")
        except QuizSystemError as e:
            flash(str(e), "error")
        return redirect(url_for("my_attempts"))

    # ---------------------------------------------------------------- UI-5 FR-5
    @app.route("/admin")
    @login_required("Admin")
    def admin_dashboard():
        conn, a = get_db(), g.user
        id_quiz = request.args.get("quiz", type=int)
        return render_template(
            "admin.html",
            stats=reports.dashboard_stats(conn, a),
            report=reports.quiz_average_report(conn, a),
            quizzes=manage.list_quizzes(conn, a),
            questions=manage.list_questions(conn, a, id_quiz),
            requests=attempt_update.list_attempts_for_admin(conn, a, "Reattempt_Req"),
            attempts=attempt_update.list_attempts_for_admin(conn, a)[:15],
            selected_quiz=id_quiz,
            difficulties=search.DIFFICULTIES,
        )

    def admin_action(fn, ok_message):
        try:
            fn()
            flash(ok_message, "success")
        except PermissionDenied:
            abort(403)
        except QuizSystemError as e:
            flash(str(e), "error")
        return back("admin_dashboard")

    @app.route("/admin/quizzes", methods=["POST"])
    @login_required("Admin")
    def admin_create_quiz():
        return admin_action(lambda: manage.create_quiz(get_db(), g.user, request.form),
                            "Quiz created as Draft. Add questions, then publish it.")

    @app.route("/admin/quizzes/<int:id_quiz>/status", methods=["POST"])
    @login_required("Admin")
    def admin_quiz_status(id_quiz):
        status = request.form.get("status")
        return admin_action(lambda: manage.set_quiz_status(get_db(), g.user, id_quiz, status),
                            "Quiz status changed to %s." % status)

    @app.route("/admin/quizzes/<int:id_quiz>/delete", methods=["POST"])
    @login_required("Admin")
    def admin_delete_quiz(id_quiz):
        return admin_action(lambda: manage.delete_quiz(get_db(), g.user, id_quiz), "Quiz deleted.")

    @app.route("/admin/questions", methods=["POST"])
    @login_required("Admin")
    def admin_add_question():
        id_quiz = request.form.get("id_quiz", type=int)
        return admin_action(lambda: manage.add_question(get_db(), g.user, id_quiz, request.form),
                            "Question saved to the bank.")

    @app.route("/admin/questions/<int:id_question>/edit", methods=["GET", "POST"])
    @login_required("Admin")
    def admin_edit_question(id_question):
        conn = get_db()
        if request.method == "POST":
            try:
                manage.update_question(conn, g.user, id_question, request.form)
                flash("Question updated.", "success")
                return redirect(url_for("admin_dashboard"))
            except QuizSystemError as e:
                flash(str(e), "error")
        try:
            question = manage.get_question(conn, g.user, id_question)
        except QuizSystemError as e:
            flash(str(e), "error")
            return redirect(url_for("admin_dashboard"))
        return render_template("edit_question.html", q=question, difficulties=search.DIFFICULTIES)

    @app.route("/admin/questions/<int:id_question>/delete", methods=["POST"])
    @login_required("Admin")
    def admin_delete_question(id_question):
        return admin_action(lambda: manage.delete_question(get_db(), g.user, id_question), "Question deleted.")

    @app.route("/admin/attempts/<int:id_attempt>/status", methods=["POST"])
    @login_required("Admin")
    def admin_attempt_status(id_attempt):
        status = request.form.get("status")
        label = "completed" if status == "Submitted" else "cancelled"
        return admin_action(lambda: attempt_update.admin_set_status(get_db(), g.user, id_attempt, status),
                            "Attempt marked %s." % label)

    @app.route("/admin/attempts/<int:id_attempt>/approve", methods=["POST"])
    @login_required("Admin")
    def admin_approve(id_attempt):
        return admin_action(lambda: attempt_update.approve_reattempt(get_db(), g.user, id_attempt),
                            "Re-attempt approved. The old attempt is cancelled and the student can start again.")

    @app.route("/admin/attempts/<int:id_attempt>/reject", methods=["POST"])
    @login_required("Admin")
    def admin_reject(id_attempt):
        return admin_action(lambda: attempt_update.reject_reattempt(get_db(), g.user, id_attempt),
                            "Re-attempt request rejected. The original score stays.")

    return app
