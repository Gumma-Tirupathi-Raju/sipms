"""Load DEMO data so every screen of SIPMS can be tried and photographed.

All people, companies and e-mail addresses below are fictional demo data.
Run:  python seed.py            (adds demo data to an empty database)
      python seed.py --reset    (deletes the database file first)
"""
import os
import sqlite3
import sys

from werkzeug.security import generate_password_hash

import app as sipms

ADMIN = ("Demo Coordinator", "admin@sipms.example.com", "Admin@12345")
STUDENT_PASSWORD = "Student@123"

# (name, email, reg_no, department, year, bio)
STUDENTS = [
    ("Anil Sharma", "anil.sharma@sipms.example.com", "DEMO001",
     "Computer Science and Engineering", 4,
     "Final-year student interested in back-end development and databases."),
    ("Priya Menon", "priya.menon@sipms.example.com", "DEMO002",
     "Computer Science and Engineering", 4,
     "Enjoys building responsive interfaces and clean REST APIs."),
    ("Karthik Rao", "karthik.rao@sipms.example.com", "DEMO003",
     "Information Technology", 3, ""),
    ("Sneha Pillai", "sneha.pillai@sipms.example.com", "DEMO004",
     "Electronics and Communication", 3,
     "Embedded systems learner exploring web dashboards for sensors."),
    ("Vikram Singh", "vikram.singh@sipms.example.com", "DEMO005",
     "Mechanical Engineering", 2, ""),
    ("Lakshmi Narayan", "lakshmi.narayan@sipms.example.com", "DEMO006",
     "Computer Science and Engineering", 4,
     "Interested in cloud deployment and software testing."),
]

# keyed by reg_no -> list of tuples
INTERNSHIPS = {
    "DEMO001": [("Demo Soft Labs", "Web Development Intern", "Full Stack Development",
                 "Virtual", "Completed", "2026-06-20", "2026-08-20", 4,
                 "Built pages and REST endpoints for an internal tool.")],
    "DEMO002": [("Demo Soft Labs", "Frontend Intern", "Full Stack Development",
                 "Virtual", "Completed", "2026-06-20", "2026-08-20", 4,
                 "Responsive layouts with HTML5, CSS3 and JavaScript."),
                ("Sample Analytics Pvt Ltd", "Data Intern", "Data Analytics",
                 "Hybrid", "Ongoing", "2026-09-01", "2026-12-15", 2, "")],
    "DEMO003": [("Sample Analytics Pvt Ltd", "Data Intern", "Data Analytics",
                 "On-site", "Completed", "2026-05-10", "2026-07-10", 2, "")],
    "DEMO006": [("Example Cloud Works", "Cloud Intern", "Cloud Computing",
                 "Virtual", "Ongoing", "2026-09-15", "2026-12-20", 3, "")],
}
PROJECTS = {
    "DEMO001": [("Task Tracker", "Simple task manager with login.",
                 "HTML, CSS, JavaScript, Flask, SQLite", "https://example.com/task-tracker")],
    "DEMO002": [("Recipe Finder", "Search recipes by ingredient.",
                 "HTML, CSS, JavaScript, Flask", "https://example.com/recipe-finder")],
    "DEMO006": [("Uptime Monitor", "Pings URLs and stores response times.",
                 "Python, SQLite", "")],
}
SKILLS = {
    "DEMO001": [("Python", "Advanced"), ("Flask", "Intermediate"), ("SQL", "Intermediate")],
    "DEMO002": [("HTML5", "Advanced"), ("CSS3", "Advanced"), ("JavaScript", "Intermediate")],
    "DEMO003": [("SQL", "Beginner")],
    "DEMO006": [("Python", "Intermediate"), ("Linux", "Beginner")],
}
CERTS = {
    "DEMO001": [("Web Development Course (demo record)", "Example Academy",
                 "2026-08-20", "DEMO-CRED-001")],
    "DEMO002": [("JavaScript Essentials (demo record)", "Example Academy",
                 "2026-07-01", "DEMO-CRED-002")],
}


def main():
    reset = "--reset" in sys.argv
    db_path = os.environ.get("SIPMS_DB", os.path.join(sipms.BASE_DIR, "instance", "sipms.db"))
    if reset and os.path.exists(db_path):
        os.remove(db_path)
    app = sipms.create_app({"DATABASE": db_path})
    con = sqlite3.connect(app.config["DATABASE"])
    con.execute("PRAGMA foreign_keys = ON")
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        print("Database already has users; use --reset to start again.")
        return
    con.execute("INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?, 'admin')",
                (ADMIN[0], ADMIN[1], generate_password_hash(ADMIN[2])))
    ids = {}
    for name, email, reg, dept, year, bio in STUDENTS:
        uid = con.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?, 'student')",
            (name, email, generate_password_hash(STUDENT_PASSWORD))).lastrowid
        ids[reg] = con.execute(
            "INSERT INTO students (user_id, reg_no, department, year, bio) VALUES (?,?,?,?,?)",
            (uid, reg, dept, year, bio)).lastrowid
    first_internship = {}
    for reg, rows in INTERNSHIPS.items():
        for r in rows:
            iid = con.execute(
                "INSERT INTO internships (student_id, company, role, domain, mode, status, "
                "start_date, end_date, credits, description) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (ids[reg], *r)).lastrowid
            first_internship.setdefault(reg, iid)
    for reg, rows in PROJECTS.items():
        for t, d, tech, url in rows:
            con.execute("INSERT INTO projects (student_id, internship_id, title, description, "
                        "tech_stack, repo_url) VALUES (?,?,?,?,?,?)",
                        (ids[reg], first_internship.get(reg), t, d, tech, url))
    for reg, rows in SKILLS.items():
        for n, lv in rows:
            con.execute("INSERT INTO skills (student_id, name, level) VALUES (?,?,?)",
                        (ids[reg], n, lv))
    for reg, rows in CERTS.items():
        for r in rows:
            con.execute("INSERT INTO certificates (student_id, title, issuer, issue_date, "
                        "credential_id) VALUES (?,?,?,?,?)", (ids[reg], *r))
    con.commit()
    con.close()
    print(f"Demo data loaded into {db_path}")
    print(f"  Admin   : {ADMIN[1]} / {ADMIN[2]}")
    print(f"  Student : anil.sharma@sipms.example.com / {STUDENT_PASSWORD}")


if __name__ == "__main__":
    main()
