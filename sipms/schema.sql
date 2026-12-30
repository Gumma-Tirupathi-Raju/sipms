-- Student Internship and Portfolio Management System (SIPMS)
-- SQLite schema. Safe to run repeatedly (IF NOT EXISTS).
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK (role IN ('student', 'admin')),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS students (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    reg_no       TEXT    NOT NULL UNIQUE,
    department   TEXT    NOT NULL,
    year         INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    phone        TEXT    NOT NULL DEFAULT '',
    bio          TEXT    NOT NULL DEFAULT '',
    github_url   TEXT    NOT NULL DEFAULT '',
    linkedin_url TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS internships (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    company     TEXT    NOT NULL,
    role        TEXT    NOT NULL,
    domain      TEXT    NOT NULL,
    mode        TEXT    NOT NULL CHECK (mode IN ('Virtual', 'On-site', 'Hybrid')),
    status      TEXT    NOT NULL CHECK (status IN ('Ongoing', 'Completed')),
    start_date  TEXT    NOT NULL,
    end_date    TEXT    NOT NULL,
    credits     INTEGER NOT NULL DEFAULT 0 CHECK (credits >= 0),
    description TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS projects (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    internship_id INTEGER REFERENCES internships(id) ON DELETE SET NULL,
    title         TEXT    NOT NULL,
    description   TEXT    NOT NULL DEFAULT '',
    tech_stack    TEXT    NOT NULL DEFAULT '',
    repo_url      TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS skills (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    name       TEXT    NOT NULL COLLATE NOCASE,
    level      TEXT    NOT NULL CHECK (level IN ('Beginner', 'Intermediate', 'Advanced')),
    UNIQUE (student_id, name)
);

CREATE TABLE IF NOT EXISTS certificates (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    title         TEXT    NOT NULL,
    issuer        TEXT    NOT NULL,
    issue_date    TEXT    NOT NULL,
    credential_id TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_internships_student  ON internships(student_id);
CREATE INDEX IF NOT EXISTS idx_projects_student     ON projects(student_id);
CREATE INDEX IF NOT EXISTS idx_skills_student       ON skills(student_id);
CREATE INDEX IF NOT EXISTS idx_certificates_student ON certificates(student_id);
