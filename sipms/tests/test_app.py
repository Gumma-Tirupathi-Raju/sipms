"""Automated tests for SIPMS (run with:  python -m pytest -v tests)."""
import os
import sys
import sqlite3
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as sipms  # noqa: E402


class SipmsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test.db")
        self.app = sipms.create_app({"DATABASE": self.db_path, "TESTING": True})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    # ---- helpers ---------------------------------------------------------
    def token(self, client=None):
        client = client or self.client
        client.get("/login")                       # makes sure a token exists
        with client.session_transaction() as s:
            return s["csrf_token"]

    def post(self, url, data=None, client=None, **kw):
        client = client or self.client
        data = dict(data or {})
        data["csrf_token"] = self.token(client)
        return client.post(url, data=data, **kw)

    def register(self, name="Test Student", email="test@example.com",
                 reg_no="TEST001", password="Passw0rdX", client=None, **over):
        form = dict(name=name, email=email, reg_no=reg_no,
                    department="Computer Science and Engineering", year="3",
                    password=password, confirm=password)
        form.update(over)
        return self.post("/register", form, client=client)

    def login(self, email="test@example.com", password="Passw0rdX", client=None):
        return self.post("/login", dict(email=email, password=password), client=client)

    def make_student(self, **kw):
        self.register(**kw)
        c = self.app.test_client()
        self.login(kw.get("email", "test@example.com"),
                   kw.get("password", "Passw0rdX"), client=c)
        return c

    def make_admin(self):
        con = sqlite3.connect(self.db_path)
        con.execute("INSERT INTO users (name, email, password_hash, role) "
                    "VALUES ('Admin', 'admin@example.com', ?, 'admin')",
                    (sipms.generate_password_hash("Admin@12345"),))
        con.commit()
        con.close()
        c = self.app.test_client()
        self.login("admin@example.com", "Admin@12345", client=c)
        return c

    def internship_form(self, **over):
        form = dict(company="Demo Soft Labs", role="Web Intern",
                    domain="Full Stack Development", mode="Virtual",
                    status="Completed", start_date="2026-06-20",
                    end_date="2026-08-20", credits="4", description="")
        form.update(over)
        return form

    def count(self, table):
        con = sqlite3.connect(self.db_path)
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        con.close()
        return n

    # ---- authentication ----------------------------------------------------
    def test_register_and_login_success(self):
        r = self.register()
        self.assertEqual(r.status_code, 302)
        c = self.app.test_client()
        r = self.login(client=c)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.get("/dashboard").status_code, 200)

    def test_register_rejects_bad_input(self):
        self.assertEqual(self.register(password="short").status_code, 400)
        self.assertEqual(self.register(password="onlyletters").status_code, 400)
        self.assertEqual(self.register(email="not-an-email").status_code, 400)
        self.assertEqual(self.register(department="Astrology").status_code, 400)
        self.assertEqual(self.count("users"), 0)

    def test_duplicate_email_and_reg_no_rejected(self):
        self.register()
        self.assertEqual(self.register(reg_no="TEST002").status_code, 400)
        self.assertEqual(self.register(email="other@example.com").status_code, 400)
        self.assertEqual(self.count("users"), 1)

    def test_password_is_stored_hashed(self):
        self.register()
        con = sqlite3.connect(self.db_path)
        stored = con.execute("SELECT password_hash FROM users").fetchone()[0]
        con.close()
        self.assertNotIn("Passw0rdX", stored)
        self.assertTrue(sipms.check_password_hash(stored, "Passw0rdX"))

    def test_wrong_password_rejected(self):
        self.register()
        r = self.login(password="WrongPass1")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(self.app.test_client().get("/dashboard").status_code, 302)

    def test_post_without_csrf_token_is_rejected(self):
        r = self.client.post("/login", data=dict(email="a@b.co", password="x"))
        self.assertEqual(r.status_code, 400)

    # ---- student records ---------------------------------------------------
    def test_student_can_add_edit_delete_internship(self):
        c = self.make_student()
        r = self.post("/internships/add", self.internship_form(), client=c)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.count("internships"), 1)
        r = self.post("/internships/1/edit", self.internship_form(role="Full Stack Intern"), client=c)
        self.assertEqual(r.status_code, 302)
        self.assertIn(b"Full Stack Intern", c.get("/internships").data)
        self.post("/internships/1/delete", client=c)
        self.assertEqual(self.count("internships"), 0)

    def test_internship_dates_and_fields_validated(self):
        c = self.make_student()
        bad = self.internship_form(start_date="2026-09-01", end_date="2026-08-01")
        self.assertEqual(self.post("/internships/add", bad, client=c).status_code, 400)
        self.assertEqual(self.post("/internships/add", self.internship_form(mode="Teleport"),
                                   client=c).status_code, 400)
        self.assertEqual(self.post("/internships/add", self.internship_form(credits="-3"),
                                   client=c).status_code, 400)
        self.assertEqual(self.count("internships"), 0)

    def test_project_link_must_use_http_and_own_internship(self):
        c = self.make_student()
        ok = dict(title="Task Tracker", description="d", tech_stack="Flask",
                  repo_url="https://example.com/x", internship_id="")
        self.assertEqual(self.post("/projects/add", ok, client=c).status_code, 302)
        evil = dict(ok, repo_url="javascript:alert(1)")
        self.assertEqual(self.post("/projects/add", evil, client=c).status_code, 400)
        foreign = dict(ok, internship_id="999")
        self.assertEqual(self.post("/projects/add", foreign, client=c).status_code, 400)
        self.assertEqual(self.count("projects"), 1)

    def test_duplicate_skill_rejected(self):
        c = self.make_student()
        self.assertEqual(self.post("/skills/add", dict(name="Python", level="Advanced"),
                                   client=c).status_code, 302)
        self.assertEqual(self.post("/skills/add", dict(name="python", level="Beginner"),
                                   client=c).status_code, 400)
        self.assertEqual(self.count("skills"), 1)

    def test_future_certificate_date_rejected(self):
        c = self.make_student()
        r = self.post("/certificates/add", dict(title="Future Cert", issuer="Nobody",
                                               issue_date="2999-01-01", credential_id=""),
                      client=c)
        self.assertEqual(r.status_code, 400)

    # ---- access control ----------------------------------------------------
    def test_student_cannot_touch_another_students_records(self):
        a = self.make_student()
        self.post("/internships/add", self.internship_form(), client=a)
        b = self.make_student(email="b@example.com", reg_no="TEST002")
        self.assertEqual(self.post("/internships/1/delete", client=b).status_code, 404)
        self.assertEqual(self.post("/internships/1/edit", self.internship_form(), client=b).status_code, 404)
        self.assertEqual(self.count("internships"), 1)

    def test_admin_pages_forbidden_for_students_and_guests(self):
        student = self.make_student()
        self.assertEqual(student.get("/admin").status_code, 403)
        self.assertEqual(student.get("/api/stats").status_code, 403)
        guest = self.app.test_client()
        self.assertEqual(guest.get("/admin").status_code, 302)
        self.assertEqual(guest.get("/api/stats").status_code, 401)
        admin = self.make_admin()
        self.assertEqual(admin.get("/dashboard").status_code, 403)

    # ---- coordinator features / API ---------------------------------------
    def test_admin_stats_and_search_api(self):
        a = self.make_student()
        self.post("/internships/add", self.internship_form(), client=a)
        self.make_student(email="b@example.com", reg_no="TEST002", name="Second Person")
        admin = self.make_admin()
        stats = admin.get("/api/stats").get_json()
        self.assertEqual(stats["students"], 2)
        self.assertEqual(stats["internships"], 1)
        self.assertEqual(stats["without_internship"], 1)
        self.assertEqual(stats["by_domain"], {"Full Stack Development": 1})
        found = admin.get("/api/students?q=second").get_json()
        self.assertEqual([s["reg_no"] for s in found], ["TEST002"])

    def test_search_treats_sql_characters_as_plain_text(self):
        self.make_student()
        admin = self.make_admin()
        r = admin.get("/api/students", query_string={"q": "x' OR '1'='1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), [])
        self.assertEqual(admin.get("/api/students", query_string={"q": "%"}).get_json(), [])
        self.assertEqual(self.count("users"), 2)       # nothing was damaged

    def test_public_portfolio_hides_contact_details(self):
        c = self.make_student(email="private@example.com")
        self.post("/profile", dict(name="Test Student", department="Information Technology",
                                   year="3", phone="9876543210", bio="Hello there",
                                   github_url="", linkedin_url=""), client=c)
        page = self.app.test_client().get("/portfolio/1").data
        self.assertIn(b"Hello there", page)
        self.assertNotIn(b"private@example.com", page)
        self.assertNotIn(b"9876543210", page)
        admin = self.make_admin()
        self.assertIn(b"private@example.com", admin.get("/admin/students/1").data)

    def test_csv_export_neutralises_formulas(self):
        self.make_student(name="=HYPERLINK(1)")
        admin = self.make_admin()
        r = admin.get("/admin/export.csv")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "text/csv")
        body = r.data.decode()
        self.assertIn("'=HYPERLINK(1)", body)
        self.assertNotIn(",=HYPERLINK", body)

    def test_unknown_page_returns_404(self):
        self.assertEqual(self.client.get("/portfolio/999").status_code, 404)
        self.assertEqual(self.client.get("/no-such-page").status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
