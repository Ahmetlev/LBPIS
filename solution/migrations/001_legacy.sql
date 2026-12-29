-- Обновление прежней базы. Не приписываем старым записям вымышленные даты.
ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN registered_at TEXT;
ALTER TABLE documents ADD COLUMN attached_at TEXT;
ALTER TABLE divisions ADD COLUMN phone TEXT NOT NULL DEFAULT '';
ALTER TABLE divisions ADD COLUMN work_hours TEXT NOT NULL DEFAULT '';
ALTER TABLE applications ADD COLUMN submitted_at TEXT;
UPDATE applications SET submitted_at = (SELECT time FROM events
 WHERE events.application_id = applications.id AND number = 1);
ALTER TABLE applications ADD COLUMN applies_for_patent INTEGER NOT NULL DEFAULT 0;
UPDATE applications SET applies_for_patent = (patent IS NOT NULL);

CREATE TEMP TABLE saved_service AS SELECT * FROM service;
DROP TABLE service;
CREATE TABLE IF NOT EXISTS service (
 id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE COLLATE NOCASE, title TEXT NOT NULL, description TEXT NOT NULL,
 active INTEGER NOT NULL CHECK(active IN (0,1))
);

INSERT INTO service(id,code,title,description,active)
 SELECT id,'FP',title,description,active FROM saved_service;
DROP TABLE saved_service;

ALTER TABLE findings RENAME TO old_findings;
CREATE TABLE IF NOT EXISTS findings (
 review_id INTEGER NOT NULL REFERENCES reviews(id), kind TEXT NOT NULL,
 assessment TEXT NOT NULL CHECK(assessment IN ('compliant','correction','warning')),
 comment TEXT NOT NULL, PRIMARY KEY(review_id,kind)
);

INSERT INTO findings SELECT review_id,kind,
 CASE WHEN accepted THEN 'compliant' ELSE 'correction' END,'' FROM old_findings;
DROP TABLE old_findings;
CREATE TABLE IF NOT EXISTS deadline_warnings (review_id INTEGER, requirement_code TEXT);
INSERT INTO findings SELECT review_id,requirement_code,'warning','Срок прохождения превышен'
 FROM deadline_warnings;
DROP TABLE deadline_warnings;
