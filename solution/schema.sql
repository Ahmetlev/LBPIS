PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('applicant','officer','admin')),
 full_name TEXT NOT NULL, registered_at TEXT NOT NULL, phone TEXT UNIQUE, login TEXT UNIQUE, password_hash TEXT,
 CHECK((role='applicant' AND phone IS NOT NULL AND login IS NULL AND password_hash IS NULL)
 OR (role<>'applicant' AND phone IS NULL AND login IS NOT NULL AND password_hash IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS sms_codes (
 phone TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS service (
 id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, title TEXT NOT NULL, description TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1))
);
CREATE TABLE IF NOT EXISTS divisions (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, address TEXT NOT NULL,
 phone TEXT NOT NULL, work_hours TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots (
 id INTEGER PRIMARY KEY, division_id INTEGER NOT NULL REFERENCES divisions(id),
 starts TEXT NOT NULL, ends TEXT NOT NULL,
 available INTEGER NOT NULL DEFAULT 1 CHECK(available IN (0,1)), CHECK(starts < ends), UNIQUE(division_id,starts)
);
CREATE TABLE IF NOT EXISTS applications (
 id INTEGER PRIMARY KEY, applicant_id INTEGER NOT NULL REFERENCES users(id),
 service_id INTEGER NOT NULL REFERENCES service(id), slot_id INTEGER NOT NULL UNIQUE REFERENCES slots(id),
 goal TEXT NOT NULL CHECK(goal IN ('work','other')), entered TEXT NOT NULL,
 days INTEGER NOT NULL CHECK(days>0), previous INTEGER NOT NULL, patent TEXT,
 deadline TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN
 ('submitted','review','supplement','visit','issuance','done')),
 visit_address TEXT NOT NULL, submitted_at TEXT NOT NULL,
 applies_for_patent INTEGER NOT NULL CHECK(applies_for_patent IN (0,1)),
 CHECK(applies_for_patent = (patent IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS documents (
 application_id INTEGER NOT NULL REFERENCES applications(id), kind TEXT NOT NULL,
 name TEXT NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL, attached_at TEXT NOT NULL,
 PRIMARY KEY(application_id,kind)
);
CREATE TABLE IF NOT EXISTS reviews (
 id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES applications(id),
 officer_id INTEGER NOT NULL REFERENCES users(id), opened TEXT NOT NULL, closed TEXT, decision TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_review
 ON reviews(application_id) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS findings (
 review_id INTEGER NOT NULL REFERENCES reviews(id), kind TEXT NOT NULL,
 assessment TEXT NOT NULL CHECK(assessment IN ('compliant','correction','warning')),
 comment TEXT NOT NULL, PRIMARY KEY(review_id,kind)
);
-- Запрос отсутствующего документа не меняет оценки уже принятых материалов.
CREATE TABLE IF NOT EXISTS document_requests (
 review_id INTEGER PRIMARY KEY REFERENCES reviews(id),
 kind TEXT NOT NULL, label TEXT NOT NULL CHECK(length(trim(label)) BETWEEN 1 AND 100)
);
CREATE TABLE IF NOT EXISTS events (
 application_id INTEGER NOT NULL REFERENCES applications(id), number INTEGER NOT NULL,
 previous_status TEXT, status TEXT NOT NULL, actor_id INTEGER NOT NULL REFERENCES users(id),
 time TEXT NOT NULL, comment TEXT NOT NULL, PRIMARY KEY(application_id,number)
);
CREATE TABLE IF NOT EXISTS results (
 application_id INTEGER PRIMARY KEY REFERENCES applications(id),
 officer_id INTEGER NOT NULL REFERENCES users(id), record_number TEXT NOT NULL,
 procedure_date TEXT NOT NULL, late INTEGER NOT NULL, issued TEXT
);
