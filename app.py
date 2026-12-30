"""Student Internship and Portfolio Management System (SIPMS).

A small full-stack web application:
  * Frontend : HTML5, CSS3, JavaScript (templates/ and static/)
  * Backend  : Python Flask (this file)
  * Database : SQLite through the standard sqlite3 module (schema.sql)

Run with:  python app.py   (see README.md)
"""
import csv
import io
import os
import re
import secrets
import sqlite3
from datetime import date
from functools import wraps

from flask import (Blueprint, Flask, Response, abort, current_app, flash, g,
                   jsonify, redirect, render_template, request, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.]+$")
REG_RE = re.compile(r"^[A-Z0-9-]{4,20}$")
PHONE_RE = re.compile(r"^[0-9+\- ]{7,15}$")
URL_RE = re.compile(r"^https?://[^\s]+$")

DEPARTMENTS = ("Computer Science and Engineering", "Information Technology",
               "Electronics and Communication", "Mechanical Engineering",
               "Civil Engineering", "Electrical Engineering")
LEVELS = ("Beginner", "Intermediate", "Advanced")
MODES = ("Virtual", "On-site", "Hybrid")
STATUSES = ("Ongoing", "Completed")

bp = Blueprint("main", __name__)


# ---------------------------------------------------------------- database
def get_db():
    """One SQLite connection per request, with foreign keys switched on."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur


def init_db(app):
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as fh:
        script = fh.read()
    con = sqlite3.connect(app.config["DATABASE"])
    con.executescript(script)
    con.close()


# ------------------------------------------------------------ app factory
def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SIPMS_SECRET", "dev-only-change-me"),
        DATABASE=os.environ.get(
            "SIPMS_DB", os.path.join(BASE_DIR, "instance", "sipms.db")),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    init_db(app)
    app.register_blueprint(bp)

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'")
        return resp

    for code, title in ((400, "Bad request"), (403, "Access denied"),
                        (404, "Page not found")):
        app.register_error_handler(
            code, lambda e, c=code, t=title: error_page(e, c, t))
    return app


def error_page(err, code, title):
    if request.path.startswith("/api/"):
        return jsonify(error=title), code
    msg = getattr(err, "description", "")
    return render_template("error.html", code=code, title=title, msg=msg), code


# ------------------------------------------------- request hooks / helpers
@bp.before_app_request
def load_user_and_check_csrf():
    uid = session.get("user_id")
    g.user = query("SELECT * FROM users WHERE id = ?", (uid,),
                   one=True) if uid else None
    g.student = None
    if g.user is not None and g.user["role"] == "student":
        g.student = query("SELECT * FROM students WHERE user_id = ?",
                          (g.user["id"],), one=True)
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get(
            "X-CSRF-Token") or ""
        expected = session.get("csrf_token", "")
        if not expected or not secrets.compare_digest(
                sent.encode(), expected.encode()):
            abort(400, "Invalid or missing CSRF token. Reload the page.")


@bp.app_context_processor
def inject_template_globals():
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return session["csrf_token"]
    return dict(csrf_token=csrf_token, current_user=g.get("user"))


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                if request.path.startswith("/api/"):
                    return jsonify(error="Login required"), 401
                flash("Please log in to continue.", "warning")
                return redirect(url_for("main.login"))
            if g.user["role"] != role:
                abort(403, "You do not have permission to open this page.")
            return view(*args, **kwargs)
        return wrapped
    return decorator


def field(name):
    return (request.form.get(name) or "").strip()


def valid_date(text):
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def valid_url(text):
    return text == "" or (len(text) <= 300 and bool(URL_RE.match(text)))


def flash_errors(errors):
    for e in errors:
        flash(e, "error")


def owned_or_404(table, row_id):
    """Fetch a row only if it belongs to the logged-in student."""
    allowed = {"internships", "projects", "skills", "certificates"}
    if table not in allowed:          # table names never come from users
        abort(404)
    row = query(f"SELECT * FROM {table} WHERE id = ? AND student_id = ?",
                (row_id, g.student["id"]), one=True)
    if row is None:
        abort(404)
    return row


# ------------------------------------------------------ public / auth pages
@bp.route("/")
def index():
    if g.user is not None:
        target = "main.admin_dashboard" if g.user["role"] == "admin" \
            else "main.dashboard"
        return redirect(url_for(target))
    return render_template("index.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", form={},
                               departments=DEPARTMENTS)
    name, email = field("name"), field("email").lower()
    reg_no, dept, year = field("reg_no").upper(), field("department"), field("year")
    pw, confirm = request.form.get("password", ""), request.form.get("confirm", "")
    errors = []
    if not 2 <= len(name) <= 80:
        errors.append("Name must be 2 to 80 characters long.")
    if not EMAIL_RE.match(email) or len(email) > 120:
        errors.append("Enter a valid e-mail address.")
    if not REG_RE.match(reg_no):
        errors.append("Register number must be 4-20 letters, digits or '-'.")
    if dept not in DEPARTMENTS:
        errors.append("Select a department from the list.")
    if year not in ("1", "2", "3", "4"):
        errors.append("Select your year of study (1-4).")
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        errors.append("Password must be at least 8 characters with letters and digits.")
    if pw != confirm:
        errors.append("Password and confirmation do not match.")
    if not errors:
        if query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
            errors.append("An account with this e-mail already exists.")
        if query("SELECT 1 FROM students WHERE reg_no = ?", (reg_no,), one=True):
            errors.append("This register number is already registered.")
    if errors:
        flash_errors(errors)
        return render_template("register.html", form=request.form,
                               departments=DEPARTMENTS), 400
    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (name, email, password_hash, role) "
            "VALUES (?, ?, ?, 'student')",
            (name, email, generate_password_hash(pw)))
        db.execute(
            "INSERT INTO students (user_id, reg_no, department, year) "
            "VALUES (?, ?, ?, ?)", (cur.lastrowid, reg_no, dept, int(year)))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Could not register: e-mail or register number already used.", "error")
        return render_template("register.html", form=request.form,
                               departments=DEPARTMENTS), 400
    flash("Registration successful. Please log in.", "success")
    return redirect(url_for("main.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    email, pw = field("email").lower(), request.form.get("password", "")
    user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)
    if user is None or not check_password_hash(user["password_hash"], pw):
        flash("Invalid e-mail or password.", "error")
        return render_template("login.html"), 401
    session.clear()                       # prevents session fixation
    session["user_id"] = user["id"]
    return redirect(url_for("main.index"))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.login"))


# --------------------------------------------------------- student dashboard
@bp.route("/dashboard")
@role_required("student")
def dashboard():
    sid = g.student["id"]
    counts = {}
    for table in ("internships", "projects", "skills", "certificates"):
        # table names are fixed literals above, never user input
        counts[table] = query(
            f"SELECT COUNT(*) AS c FROM {table} WHERE student_id = ?",
            (sid,), one=True)["c"]
    profile_items = [g.student[k] for k in
                     ("phone", "bio", "github_url", "linkedin_url")]
    done = sum(1 for v in profile_items if v) + sum(1 for v in counts.values() if v)
    recent = query("SELECT * FROM internships WHERE student_id = ? "
                   "ORDER BY start_date DESC LIMIT 3", (sid,))
    return render_template("dashboard.html", counts=counts, recent=recent,
                           completeness=round(done * 100 / 8))


@bp.route("/profile", methods=["GET", "POST"])
@role_required("student")
def profile():
    if request.method == "GET":
        return render_template("profile.html", form=g.student,
                               departments=DEPARTMENTS)
    name, dept, year = field("name"), field("department"), field("year")
    phone, bio = field("phone"), field("bio")
    github, linkedin = field("github_url"), field("linkedin_url")
    errors = []
    if not 2 <= len(name) <= 80:
        errors.append("Name must be 2 to 80 characters long.")
    if dept not in DEPARTMENTS:
        errors.append("Select a valid department.")
    if year not in ("1", "2", "3", "4"):
        errors.append("Select a valid year.")
    if phone and not PHONE_RE.match(phone):
        errors.append("Phone number may contain digits, spaces, + and - (7-15 characters).")
    if len(bio) > 500:
        errors.append("Bio must not exceed 500 characters.")
    if not valid_url(github) or not valid_url(linkedin):
        errors.append("Links must start with http:// or https://.")
    if errors:
        flash_errors(errors)
        return render_template("profile.html", form=request.form,
                               departments=DEPARTMENTS), 400
    execute("UPDATE users SET name = ? WHERE id = ?", (name, g.user["id"]))
    execute("UPDATE students SET department = ?, year = ?, phone = ?, bio = ?, "
            "github_url = ?, linkedin_url = ? WHERE id = ?",
            (dept, int(year), phone, bio, github, linkedin, g.student["id"]))
    flash("Profile updated.", "success")
    return redirect(url_for("main.profile"))


# ---------------------------------------------------------------- internships
def read_internship():
    data = dict(company=field("company"), role=field("role"),
                domain=field("domain"), mode=field("mode"),
                status=field("status"), start_date=field("start_date"),
                end_date=field("end_date"), credits=field("credits") or "0",
                description=field("description"))
    errors = []
    for key, label in (("company", "Company"), ("role", "Role"), ("domain", "Domain")):
        if not 2 <= len(data[key]) <= 100:
            errors.append(f"{label} must be 2 to 100 characters long.")
    if data["mode"] not in MODES:
        errors.append("Select a valid internship mode.")
    if data["status"] not in STATUSES:
        errors.append("Select a valid status.")
    if not (valid_date(data["start_date"]) and valid_date(data["end_date"])):
        errors.append("Enter valid start and end dates.")
    elif data["end_date"] < data["start_date"]:
        errors.append("End date cannot be before the start date.")
    if not data["credits"].isdigit() or int(data["credits"]) > 20:
        errors.append("Credits must be a whole number between 0 and 20.")
    if len(data["description"]) > 1000:
        errors.append("Description must not exceed 1000 characters.")
    return data, errors


@bp.route("/internships")
@role_required("student")
def internships():
    rows = query("SELECT * FROM internships WHERE student_id = ? "
                 "ORDER BY start_date DESC", (g.student["id"],))
    return render_template("internships.html", rows=rows, form={},
                           modes=MODES, statuses=STATUSES)


@bp.route("/internships/add", methods=["POST"])
@role_required("student")
def internship_add():
    data, errors = read_internship()
    if errors:
        flash_errors(errors)
        rows = query("SELECT * FROM internships WHERE student_id = ? "
                     "ORDER BY start_date DESC", (g.student["id"],))
        return render_template("internships.html", rows=rows, form=request.form,
                               modes=MODES, statuses=STATUSES), 400
    execute("INSERT INTO internships (student_id, company, role, domain, mode, "
            "status, start_date, end_date, credits, description) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (g.student["id"], data["company"], data["role"], data["domain"],
             data["mode"], data["status"], data["start_date"], data["end_date"],
             int(data["credits"]), data["description"]))
    flash("Internship added.", "success")
    return redirect(url_for("main.internships"))


@bp.route("/internships/<int:row_id>/edit", methods=["GET", "POST"])
@role_required("student")
def internship_edit(row_id):
    row = owned_or_404("internships", row_id)
    if request.method == "GET":
        return render_template("internship_edit.html", form=row,
                               row_id=row_id, modes=MODES, statuses=STATUSES)
    data, errors = read_internship()
    if errors:
        flash_errors(errors)
        return render_template("internship_edit.html", form=request.form,
                               row_id=row_id, modes=MODES, statuses=STATUSES), 400
    execute("UPDATE internships SET company=?, role=?, domain=?, mode=?, status=?, "
            "start_date=?, end_date=?, credits=?, description=? "
            "WHERE id = ? AND student_id = ?",
            (data["company"], data["role"], data["domain"], data["mode"],
             data["status"], data["start_date"], data["end_date"],
             int(data["credits"]), data["description"], row_id, g.student["id"]))
    flash("Internship updated.", "success")
    return redirect(url_for("main.internships"))


@bp.route("/internships/<int:row_id>/delete", methods=["POST"])
@role_required("student")
def internship_delete(row_id):
    owned_or_404("internships", row_id)
    execute("DELETE FROM internships WHERE id = ? AND student_id = ?",
            (row_id, g.student["id"]))
    flash("Internship deleted.", "success")
    return redirect(url_for("main.internships"))


# ------------------------------------------------------------------- projects
def read_project():
    data = dict(title=field("title"), description=field("description"),
                tech_stack=field("tech_stack"), repo_url=field("repo_url"),
                internship_id=field("internship_id"))
    errors = []
    if not 3 <= len(data["title"]) <= 100:
        errors.append("Project title must be 3 to 100 characters long.")
    if len(data["description"]) > 1000:
        errors.append("Description must not exceed 1000 characters.")
    if len(data["tech_stack"]) > 150:
        errors.append("Technology stack must not exceed 150 characters.")
    if not valid_url(data["repo_url"]):
        errors.append("Repository link must start with http:// or https://.")
    linked = None
    if data["internship_id"]:
        if not data["internship_id"].isdigit() or not query(
                "SELECT 1 FROM internships WHERE id = ? AND student_id = ?",
                (int(data["internship_id"]), g.student["id"]), one=True):
            errors.append("Select one of your own internships.")
        else:
            linked = int(data["internship_id"])
    data["internship_id"] = linked
    return data, errors


def my_internships():
    return query("SELECT id, company, role FROM internships WHERE student_id = ? "
                 "ORDER BY start_date DESC", (g.student["id"],))


def project_rows():
    return query("SELECT p.*, i.company FROM projects p LEFT JOIN internships i "
                 "ON i.id = p.internship_id WHERE p.student_id = ? "
                 "ORDER BY p.id DESC", (g.student["id"],))


@bp.route("/projects")
@role_required("student")
def projects():
    return render_template("projects.html", rows=project_rows(), form={},
                           internships=my_internships())


@bp.route("/projects/add", methods=["POST"])
@role_required("student")
def project_add():
    data, errors = read_project()
    if errors:
        flash_errors(errors)
        return render_template("projects.html", rows=project_rows(),
                               form=request.form, internships=my_internships()), 400
    execute("INSERT INTO projects (student_id, internship_id, title, description, "
            "tech_stack, repo_url) VALUES (?, ?, ?, ?, ?, ?)",
            (g.student["id"], data["internship_id"], data["title"],
             data["description"], data["tech_stack"], data["repo_url"]))
    flash("Project added.", "success")
    return redirect(url_for("main.projects"))


@bp.route("/projects/<int:row_id>/edit", methods=["GET", "POST"])
@role_required("student")
def project_edit(row_id):
    row = owned_or_404("projects", row_id)
    if request.method == "GET":
        return render_template("project_edit.html", form=row, row_id=row_id,
                               internships=my_internships())
    data, errors = read_project()
    if errors:
        flash_errors(errors)
        return render_template("project_edit.html", form=request.form,
                               row_id=row_id, internships=my_internships()), 400
    execute("UPDATE projects SET internship_id=?, title=?, description=?, "
            "tech_stack=?, repo_url=? WHERE id = ? AND student_id = ?",
            (data["internship_id"], data["title"], data["description"],
             data["tech_stack"], data["repo_url"], row_id, g.student["id"]))
    flash("Project updated.", "success")
    return redirect(url_for("main.projects"))


@bp.route("/projects/<int:row_id>/delete", methods=["POST"])
@role_required("student")
def project_delete(row_id):
    owned_or_404("projects", row_id)
    execute("DELETE FROM projects WHERE id = ? AND student_id = ?",
            (row_id, g.student["id"]))
    flash("Project deleted.", "success")
    return redirect(url_for("main.projects"))


# ------------------------------------------------------ skills & certificates
@bp.route("/skills")
@role_required("student")
def skills():
    rows = query("SELECT * FROM skills WHERE student_id = ? ORDER BY name",
                 (g.student["id"],))
    return render_template("skills.html", rows=rows, form={}, levels=LEVELS)


@bp.route("/skills/add", methods=["POST"])
@role_required("student")
def skill_add():
    name, level = field("name"), field("level")
    errors = []
    if not 1 <= len(name) <= 40:
        errors.append("Skill name must be 1 to 40 characters long.")
    if level not in LEVELS:
        errors.append("Select a valid skill level.")
    if not errors and query("SELECT 1 FROM skills WHERE student_id = ? AND name = ?",
                            (g.student["id"], name), one=True):
        errors.append("You have already added this skill.")
    if errors:
        flash_errors(errors)
        rows = query("SELECT * FROM skills WHERE student_id = ? ORDER BY name",
                     (g.student["id"],))
        return render_template("skills.html", rows=rows, form=request.form,
                               levels=LEVELS), 400
    execute("INSERT INTO skills (student_id, name, level) VALUES (?, ?, ?)",
            (g.student["id"], name, level))
    flash("Skill added.", "success")
    return redirect(url_for("main.skills"))


@bp.route("/skills/<int:row_id>/delete", methods=["POST"])
@role_required("student")
def skill_delete(row_id):
    owned_or_404("skills", row_id)
    execute("DELETE FROM skills WHERE id = ? AND student_id = ?",
            (row_id, g.student["id"]))
    flash("Skill removed.", "success")
    return redirect(url_for("main.skills"))


@bp.route("/certificates")
@role_required("student")
def certificates():
    rows = query("SELECT * FROM certificates WHERE student_id = ? "
                 "ORDER BY issue_date DESC", (g.student["id"],))
    return render_template("certificates.html", rows=rows, form={})


@bp.route("/certificates/add", methods=["POST"])
@role_required("student")
def certificate_add():
    title, issuer = field("title"), field("issuer")
    issued, cred = field("issue_date"), field("credential_id")
    errors = []
    if not 3 <= len(title) <= 120:
        errors.append("Certificate title must be 3 to 120 characters long.")
    if not 2 <= len(issuer) <= 100:
        errors.append("Issuer must be 2 to 100 characters long.")
    if not valid_date(issued):
        errors.append("Enter a valid issue date.")
    elif issued > date.today().isoformat():
        errors.append("Issue date cannot be in the future.")
    if len(cred) > 60:
        errors.append("Credential ID must not exceed 60 characters.")
    if errors:
        flash_errors(errors)
        rows = query("SELECT * FROM certificates WHERE student_id = ? "
                     "ORDER BY issue_date DESC", (g.student["id"],))
        return render_template("certificates.html", rows=rows,
                               form=request.form), 400
    execute("INSERT INTO certificates (student_id, title, issuer, issue_date, "
            "credential_id) VALUES (?, ?, ?, ?, ?)",
            (g.student["id"], title, issuer, issued, cred))
    flash("Certificate record added.", "success")
    return redirect(url_for("main.certificates"))


@bp.route("/certificates/<int:row_id>/delete", methods=["POST"])
@role_required("student")
def certificate_delete(row_id):
    owned_or_404("certificates", row_id)
    execute("DELETE FROM certificates WHERE id = ? AND student_id = ?",
            (row_id, g.student["id"]))
    flash("Certificate record removed.", "success")
    return redirect(url_for("main.certificates"))


# ------------------------------------------------------------- portfolio view
def portfolio_context(student_id):
    st = query("SELECT s.*, u.name, u.email FROM students s "
               "JOIN users u ON u.id = s.user_id WHERE s.id = ?",
               (student_id,), one=True)
    if st is None:
        abort(404)
    return dict(
        st=st,
        skills=query("SELECT * FROM skills WHERE student_id = ? ORDER BY name",
                     (student_id,)),
        projects=query("SELECT * FROM projects WHERE student_id = ? ORDER BY id DESC",
                       (student_id,)),
        internships=query("SELECT * FROM internships WHERE student_id = ? "
                          "ORDER BY start_date DESC", (student_id,)),
        certificates=query("SELECT * FROM certificates WHERE student_id = ? "
                           "ORDER BY issue_date DESC", (student_id,)))


@bp.route("/portfolio/<int:student_id>")
def portfolio(student_id):
    """Public, read-only portfolio. E-mail and phone are NOT shown here."""
    return render_template("portfolio.html", admin_view=False,
                           **portfolio_context(student_id))


# ---------------------------------------------------------------------- admin
def collect_stats():
    def one(sql):
        return query(sql, one=True)[0]

    def group(sql):
        return {r[0]: r[1] for r in query(sql)}
    return {
        "students": one("SELECT COUNT(*) FROM students"),
        "internships": one("SELECT COUNT(*) FROM internships"),
        "ongoing": one("SELECT COUNT(*) FROM internships WHERE status = 'Ongoing'"),
        "completed": one("SELECT COUNT(*) FROM internships WHERE status = 'Completed'"),
        "projects": one("SELECT COUNT(*) FROM projects"),
        "certificates": one("SELECT COUNT(*) FROM certificates"),
        "without_internship": one(
            "SELECT COUNT(*) FROM students s WHERE NOT EXISTS "
            "(SELECT 1 FROM internships i WHERE i.student_id = s.id)"),
        "by_domain": group("SELECT domain, COUNT(*) FROM internships "
                           "GROUP BY domain ORDER BY COUNT(*) DESC, domain"),
        "by_department": group("SELECT department, COUNT(*) FROM students "
                               "GROUP BY department ORDER BY COUNT(*) DESC, department"),
    }


def search_students(q="", department=""):
    sql = ("SELECT s.id, u.name, u.email, s.reg_no, s.department, s.year, "
           "(SELECT COUNT(*) FROM internships i WHERE i.student_id = s.id) AS internships, "
           "(SELECT COUNT(*) FROM projects p WHERE p.student_id = s.id) AS projects, "
           "(SELECT COUNT(*) FROM skills k WHERE k.student_id = s.id) AS skills "
           "FROM students s JOIN users u ON u.id = s.user_id WHERE 1 = 1")
    args = []
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += (" AND (u.name LIKE ? ESCAPE '\\' OR s.reg_no LIKE ? ESCAPE '\\' "
                "OR u.email LIKE ? ESCAPE '\\')")
        args += [like, like, like]
    if department:
        sql += " AND s.department = ?"
        args.append(department)
    sql += " ORDER BY u.name"
    return query(sql, args)


@bp.route("/admin")
@role_required("admin")
def admin_dashboard():
    return render_template("admin_dashboard.html", stats=collect_stats(),
                           latest=search_students()[:5])


@bp.route("/admin/students")
@role_required("admin")
def admin_students():
    q = (request.args.get("q") or "").strip()[:60]
    dept = (request.args.get("department") or "").strip()
    return render_template("admin_students.html", rows=search_students(q, dept),
                           q=q, dept=dept, departments=DEPARTMENTS)


@bp.route("/admin/students/<int:student_id>")
@role_required("admin")
def admin_student_detail(student_id):
    return render_template("portfolio.html", admin_view=True,
                           **portfolio_context(student_id))


def csv_safe(value):
    """Stop spreadsheet programs from running cells that start with = + - @."""
    text = str(value)
    return "'" + text if text and text[0] in "=+-@\t\r" else text


@bp.route("/admin/export.csv")
@role_required("admin")
def admin_export():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["reg_no", "name", "email", "department", "year",
                     "internships", "projects", "skills"])
    for r in search_students():
        writer.writerow([csv_safe(x) for x in (
            r["reg_no"], r["name"], r["email"], r["department"], r["year"],
            r["internships"], r["projects"], r["skills"])])
    return Response(out.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": "attachment; filename=students.csv"})


# ------------------------------------------------------------------- JSON API
@bp.route("/api/stats")
@role_required("admin")
def api_stats():
    return jsonify(collect_stats())


@bp.route("/api/students")
@role_required("admin")
def api_students():
    q = (request.args.get("q") or "").strip()[:60]
    dept = (request.args.get("department") or "").strip()
    return jsonify([dict(r) for r in search_students(q, dept)])


@bp.route("/api/me/summary")
@role_required("student")
def api_me_summary():
    sid = g.student["id"]
    return jsonify({t: query(f"SELECT COUNT(*) FROM {t} WHERE student_id = ?",
                             (sid,), one=True)[0]
                    for t in ("internships", "projects", "skills", "certificates")})


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)),
                     debug=False)
