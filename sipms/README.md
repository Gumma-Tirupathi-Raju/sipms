# Student Internship and Portfolio Management System (SIPMS)

Full-stack web application: **HTML5 + CSS3 + JavaScript** (frontend), **Python Flask** (backend), **SQLite** (database).

## Run it

```bash
pip install -r requirements.txt
python seed.py --reset      # optional: loads DEMO data (fictional people)
python app.py               # open http://127.0.0.1:5000
python -m pytest -v tests   # run the 18 automated tests
```

Demo logins (created by `seed.py`, demo data only):

| Role        | E-mail                          | Password     |
|-------------|---------------------------------|--------------|
| Coordinator | admin@sipms.example.com         | Admin@12345  |
| Student     | anil.sharma@sipms.example.com   | Student@123  |

Without `seed.py` the database starts empty; students register themselves. Set `SIPMS_SECRET` to a long random value for any real use.

## Structure

```
app.py          Flask routes, validation, JSON API
schema.sql      SQLite schema (6 tables)
seed.py         demo data
templates/      Jinja2 HTML pages
static/         css/style.css, js/app.js
tests/          test_app.py (18 tests)
docs/           screenshots and test output captured from the running app
```

## Known limitations

No login rate-limiting, no e-mail verification or password reset, certificate *files* are not uploaded (only details), SQLite suits a single-department deployment, not heavy concurrent use.
