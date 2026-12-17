-- =====================================================================
-- Mini Question Bank & Quiz System — Idea #18 (Section S2, Team "number one")
-- Tier 3 (Data Tier): relational schema — 4 tables, as in the Stage 2 ER diagram
-- Engine: SQLite 3 (foreign keys must be switched on per connection:
--         PRAGMA foreign_keys = ON;  — src/db.py does this)
-- =====================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS attempts;
DROP TABLE IF EXISTS questions;
DROP TABLE IF EXISTS quizzes;
DROP TABLE IF EXISTS users;

-- ---------------------------------------------------------------------
-- Users: students (role 'User') and instructors (role 'Admin')   [FR-1]
-- ---------------------------------------------------------------------
CREATE TABLE users (
    id_user     INTEGER PRIMARY KEY AUTOINCREMENT,
    name_full   VARCHAR(100) NOT NULL CHECK (length(trim(name_full)) > 0),
    username    VARCHAR(50)  NOT NULL UNIQUE CHECK (length(trim(username)) > 0),
    password    VARCHAR(255) NOT NULL,                 -- hashed, never plain text (NFR-3)
    role        VARCHAR(10)  NOT NULL CHECK (role IN ('Admin', 'User'))
);

-- ---------------------------------------------------------------------
-- Quizzes: created by an Admin (Users 1:N Quizzes)          [FR-2, FR-5]
-- ---------------------------------------------------------------------
CREATE TABLE quizzes (
    id_quiz        INTEGER PRIMARY KEY AUTOINCREMENT,
    id_user        INTEGER NOT NULL REFERENCES users (id_user) ON DELETE RESTRICT,
    title_quiz     VARCHAR(150) NOT NULL CHECK (length(trim(title_quiz)) > 0),
    topic          VARCHAR(80),
    difficulty     VARCHAR(10)  NOT NULL DEFAULT 'Easy'
                   CHECK (difficulty IN ('Easy', 'Medium', 'Hard')),
    num_questions  INTEGER NOT NULL DEFAULT 0 CHECK (num_questions >= 0),
    duration_min   INTEGER NOT NULL DEFAULT 15 CHECK (duration_min BETWEEN 1 AND 180),
    status         VARCHAR(10)  NOT NULL DEFAULT 'Draft'
                   CHECK (status IN ('Draft', 'Published', 'Closed'))
);

-- ---------------------------------------------------------------------
-- Questions (Question Bank): each question belongs to one quiz
-- (Quizzes 1:N Questions)                                           [FR-5]
-- ---------------------------------------------------------------------
CREATE TABLE questions (
    id_question     INTEGER PRIMARY KEY AUTOINCREMENT,
    id_quiz         INTEGER NOT NULL REFERENCES quizzes (id_quiz) ON DELETE RESTRICT,
    text_question   TEXT NOT NULL CHECK (length(trim(text_question)) > 0),
    option_a        VARCHAR(255) NOT NULL,
    option_b        VARCHAR(255) NOT NULL,
    option_c        VARCHAR(255) NOT NULL,
    option_d        VARCHAR(255) NOT NULL,
    correct_option  CHAR(1) NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    topic           VARCHAR(80),
    difficulty      VARCHAR(10) NOT NULL DEFAULT 'Easy'
                    CHECK (difficulty IN ('Easy', 'Medium', 'Hard'))
);

-- ---------------------------------------------------------------------
-- Attempts (Transactions): a student's attempt on a quiz
-- (Users 1:N Attempts, Quizzes 1:N Attempts)                  [FR-3, FR-4]
-- answers holds a JSON object {"<id_question>": "A".."D"} (Stage 2 design note)
-- score is a percentage 0–100, set only when the attempt is submitted
-- ---------------------------------------------------------------------
CREATE TABLE attempts (
    id_attempt    INTEGER PRIMARY KEY AUTOINCREMENT,
    id_user       INTEGER NOT NULL REFERENCES users (id_user) ON DELETE RESTRICT,
    id_quiz       INTEGER NOT NULL REFERENCES quizzes (id_quiz) ON DELETE RESTRICT,
    date_attempt  DATETIME NOT NULL,                       -- start time (UTC, ISO 8601)
    answers       TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(answers)),
    score         DECIMAL(5, 2) CHECK (score IS NULL OR score BETWEEN 0 AND 100),
    status        VARCHAR(15) NOT NULL DEFAULT 'In_Progress'
                  CHECK (status IN ('In_Progress', 'Submitted', 'Cancelled', 'Reattempt_Req'))
);

-- One counted (not cancelled) attempt per student per quiz (FR-4, NFR-4):
-- a new attempt is only possible after the old one is Cancelled
-- (the Admin approving a re-attempt request cancels the old attempt).
CREATE UNIQUE INDEX ux_attempts_one_active
    ON attempts (id_user, id_quiz) WHERE status <> 'Cancelled';

-- Indexes for search and reports (NFR-2 / DES-2)
CREATE INDEX ix_quizzes_search    ON quizzes   (status, topic, difficulty);
CREATE INDEX ix_quizzes_creator   ON quizzes   (id_user);
CREATE INDEX ix_questions_quiz    ON questions (id_quiz);
CREATE INDEX ix_attempts_quiz     ON attempts  (id_quiz, status);
