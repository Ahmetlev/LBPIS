"""Доступ к SQLite. Один экземпляр репозиториев и одно соединение на запрос."""
from dataclasses import asdict

from common import RequestError, now
from domain import (
    Application, ApplicationReviewDetails, Division, Finding, FindingAssessment,
    Result, Review, Service, Slot, User, UserRole,
)


class Repository:
    def __init__(self, db):
        self.db = db

    def rows(self, sql, *params):
        return [dict(row) for row in self.db.execute(sql, params)]

    def one(self, sql, *params):
        row = self.db.execute(sql, params).fetchone()
        return dict(row) if row else None


class UserRepository(Repository):
    def lookup(self, clause, *params):
        row = self.one("SELECT users.* FROM users " + clause, *params)
        if row:
            return User(row["id"], UserRole(row["role"]), row["full_name"], row["registered_at"],
                        row["phone"], row["login"], row["password_hash"])

    def findSession(self, token, instant):
        return self.lookup("JOIN sessions ON sessions.user_id=users.id WHERE token=? AND expires>?",
                           token, instant)

    def saveCode(self, phone, expires):
        self.db.execute("INSERT OR REPLACE INTO sms_codes VALUES (?,?)", (phone, expires))

    def consumeCode(self, phone, instant):
        return self.db.execute("DELETE FROM sms_codes WHERE phone=? AND expires>?", (phone, instant)).rowcount

    def register(self, phone, name):
        return self.db.execute(
            "INSERT INTO users(role,phone,full_name,registered_at) VALUES ('applicant',?,?,?)",
            (phone, name, now().isoformat())
        ).lastrowid

    def logout(self, token, instant):
        self.db.execute("DELETE FROM sessions WHERE token=? OR expires<=?", (token, instant))

    def saveSession(self, token, user_id, expires):
        self.db.execute("INSERT INTO sessions VALUES (?,?,?)", (token, user_id, expires))


class CatalogRepository(Repository):
    def findActiveServices(self, include_inactive=False):
        rows = self.rows("SELECT * FROM service WHERE active=1 OR ? ORDER BY id", include_inactive)
        return [Service(**row) for row in rows]

    def findAllDivisions(self):
        return [Division(**row) for row in self.rows("SELECT * FROM divisions ORDER BY id")]

    def findFreeSlots(self, divisionId):
        rows = self.rows("""SELECT * FROM slots WHERE division_id=? AND available=1 AND starts>?
                            AND NOT EXISTS (SELECT 1 FROM applications WHERE slot_id=slots.id)
                            ORDER BY starts""", divisionId, now().isoformat())
        return [Slot(**row) for row in rows]

    def allSlots(self):
        return self.rows("""SELECT slots.*, divisions.name, EXISTS (
                            SELECT 1 FROM applications WHERE slot_id=slots.id) AS booked
                            FROM slots JOIN divisions ON divisions.id=division_id ORDER BY starts""")

    def saveService(self, service):
        if self.one("SELECT id FROM service WHERE code=? AND id IS NOT ?", service.code, service.id):
            raise RequestError("Этот код услуги уже используется.")
        args = asdict(service)
        if service.id is None:
            service.id = self.db.execute(
                "INSERT INTO service(code,title,description,active) VALUES (:code,:title,:description,:active)",
                args
            ).lastrowid
        elif not self.db.execute("""UPDATE service SET code=:code,title=:title,description=:description,
                                   active=:active WHERE id=:id""", args).rowcount:
            raise RequestError("Услуга не найдена.", 404)
        return service

    def saveDivision(self, division):
        args = asdict(division)
        if division.id is None:
            division.id = self.db.execute("""INSERT INTO divisions(name,address,phone,work_hours)
                                          VALUES (:name,:address,:phone,:work_hours)""", args).lastrowid
        elif not self.db.execute("""UPDATE divisions SET name=:name,address=:address,phone=:phone,
                                   work_hours=:work_hours WHERE id=:id""", args).rowcount:
            raise RequestError("Подразделение не найдено.", 404)
        return division

    def saveSlots(self, slots):
        for slot in slots:
            if not self.one("SELECT id FROM divisions WHERE id=?", slot.division_id):
                raise RequestError("Подразделение не найдено.", 404)
            if self.one("SELECT id FROM slots WHERE division_id=? AND starts<? AND ends>?",
                        slot.division_id, slot.ends, slot.starts):
                raise RequestError("В этом подразделении слоты пересекаются.")
            slot.id = self.db.execute("INSERT INTO slots(division_id,starts,ends) VALUES (?,?,?)",
                                      (slot.division_id, slot.starts, slot.ends)).lastrowid
        return slots


class ApplicationRepository(Repository):
    def beginAndLockSlot(self, slotId, serviceId, *, transfer=False):
        # SQLite блокирует запись на уровне БД до commit или rollback.
        if not self.db.in_transaction:
            self.db.execute("BEGIN IMMEDIATE")
        if not transfer and not self.one("SELECT id FROM service WHERE id=? AND active=1", serviceId):
            raise RequestError("Услуга недоступна. Вернитесь к списку услуг.")
        row = self.one("""SELECT slots.*, divisions.address FROM slots
                          JOIN divisions ON divisions.id=division_id WHERE slots.id=?
                          AND NOT EXISTS (SELECT 1 FROM applications WHERE slot_id=slots.id)""", slotId)
        if not row:
            raise RequestError("Слот уже недоступен. Выберите другое время.", 409)
        address = row.pop("address")
        slot = Slot(**row)
        slot.reserve()
        self.db.execute("UPDATE slots SET available=0 WHERE id=?", (slotId,))
        return slot, address

    def save(self, changeSet):
        app = changeSet.application
        app.id = self.db.execute(
            """INSERT INTO applications(applicant_id, service_id, slot_id, goal, entered, days,
               previous, patent, deadline, status, visit_address, submitted_at, applies_for_patent)
               VALUES (:applicant_id,:service_id,:slot_id,:goal,:entered,:days,:previous,:patent,
                       :deadline,:status,:visit_address,:submitted_at,:applies_for_patent)""", asdict(app)
        ).lastrowid
        self.saveDocuments(app.id, changeSet.documents)
        self.saveEvent(app.id, changeSet.event)

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()

    def inTransaction(self):
        return self.db.in_transaction

    def rollbackIfActive(self):
        if self.inTransaction():
            self.rollback()

    def findById(self, app_id, owner=None):
        row = self.one("SELECT * FROM applications WHERE id=?", app_id)
        if not row or (owner is not None and row["applicant_id"] != owner):
            raise RequestError("Заявка не найдена.", 404)
        return Application(**row)

    def findByApplicant(self, applicantId):
        return [Application(**row) for row in self.rows(
            "SELECT * FROM applications WHERE applicant_id=? ORDER BY id DESC", applicantId
        )]

    def allIds(self):
        return [r["id"] for r in self.rows("SELECT id FROM applications ORDER BY id DESC")]

    def countByStatus(self):
        return dict(self.db.execute("SELECT status,count(*) FROM applications GROUP BY status").fetchall())

    def update(self, app, event):
        self.db.execute("""UPDATE applications SET slot_id=:slot_id, visit_address=:visit_address,
                           goal=:goal,entered=:entered,days=:days,previous=:previous,patent=:patent,
                           applies_for_patent=:applies_for_patent,deadline=:deadline,status=:status
                           WHERE id=:id""", asdict(app))
        self.saveEvent(app.id, event)

    def saveEvent(self, app_id, event):
        self.db.execute("""INSERT INTO events(application_id,number,previous_status,status,actor_id,time,comment)
                           SELECT :id,coalesce(max(number),0)+1,:previous_status,:status,:actor_id,:time,:comment
                           FROM events WHERE application_id=:id""", {"id": app_id, **asdict(event)})

    def saveDocuments(self, app_id, documents, remove_visa=False):
        if remove_visa:
            self.db.execute("DELETE FROM documents WHERE application_id=? AND kind='visa'", (app_id,))
        for doc in documents:
            doc.attached_at = now().isoformat()
            self.db.execute("""INSERT INTO documents(application_id,kind,name,mime,data,attached_at)
                               VALUES (?,?,?,?,?,?) ON CONFLICT(application_id,kind) DO UPDATE SET
                               name=excluded.name,mime=excluded.mime,data=excluded.data,
                               attached_at=excluded.attached_at""",
                            (app_id, doc.kind, doc.name, doc.mime, doc.data, doc.attached_at))

    def file(self, app_id, kind):
        row = self.one("SELECT mime,data FROM documents WHERE application_id=? AND kind=?", app_id, kind)
        if not row:
            raise RequestError("Файл не найден.", 404)
        return row

    def reviews(self, app_id):
        rows = self.rows("SELECT * FROM reviews WHERE application_id=? ORDER BY id", app_id)
        result = []
        for row in rows:
            review = Review(**row)
            review.findings = [Finding(f["kind"], FindingAssessment(f["assessment"]), f["comment"])
                               for f in self.rows("SELECT * FROM findings WHERE review_id=?", review.id)]
            result.append(review)
        return result

    def details(self, app):
        docs = self.rows("SELECT kind,name,attached_at FROM documents WHERE application_id=? ORDER BY kind", app.id)
        history = self.rows("SELECT * FROM events WHERE application_id=? ORDER BY number", app.id)
        appointment = self.one("""SELECT starts,ends,divisions.name,phone,work_hours,service.title
                                 FROM slots JOIN divisions ON divisions.id=slots.division_id
                                 JOIN service ON service.id=? WHERE slots.id=?""", app.service_id, app.slot_id)
        result = self.one("SELECT * FROM results WHERE application_id=?", app.id)
        reviews = self.reviews(app.id)
        current = next((r for r in reviews if r.closed is None), None)
        return ApplicationReviewDetails(app, docs, ["form", *(d["kind"] for d in docs)], current,
                                        appointment, Result(**result) if result else None, history, reviews)

    def requests(self, app_id):
        return self.rows("""SELECT review_id,kind,label FROM document_requests
                            JOIN reviews ON reviews.id=review_id WHERE application_id=?
                            ORDER BY review_id""", app_id)

    def addRequest(self, review_id, kind, label):
        self.db.execute("INSERT INTO document_requests VALUES (?,?,?)", (review_id, kind, label))

    def startReview(self, app_id, officer_id):
        return self.db.execute("INSERT INTO reviews(application_id,officer_id,opened) VALUES (?,?,?)",
                               (app_id, officer_id, now().isoformat())).lastrowid

    def saveReview(self, review):
        self.db.execute("UPDATE reviews SET decision=?, closed=? WHERE id=?",
                        (review.decision, review.closed, review.id))

    def saveFindings(self, review_id, findings):
        self.db.executemany("""INSERT INTO findings(review_id,kind,assessment,comment) VALUES (?,?,?,?)
                               ON CONFLICT(review_id,kind) DO UPDATE SET
                               assessment=excluded.assessment,comment=excluded.comment""",
                            [(review_id, f.kind, f.assessment, f.comment) for f in findings])

    def record(self, result):
        self.db.execute("""INSERT INTO results(application_id,officer_id,record_number,procedure_date,late)
                           VALUES (:application_id,:officer_id,:record_number,:procedure_date,:late)""",
                        asdict(result))

    def issue(self, result):
        self.db.execute("UPDATE results SET issued=? WHERE application_id=?", (result.issued, result.application_id))
