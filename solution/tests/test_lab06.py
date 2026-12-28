"""Приёмочные проверки на изолированной временной SQLite."""
import base64
import json
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from common import RequestError, now
from controllers import Router
from database import connect, initialize
from policy import FingerprintingPolicy


class Lab06(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        initialize(self.path)
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.policy = FingerprintingPolicy()
        self.api = Router(self.db, self.policy)
        self.admin = self.staff("admin", "Admin123!")
        self.officer = self.staff("officer", "Officer123!")
        self.user = self.register("+79990000001")
        self.contact = dict(name="МВД", address="Учебная улица", phone="+73430000000", work_hours="Ежедневно")
        self.post(self.admin, "division", self.contact)
        self.visit = (now() + timedelta(days=1)).replace(hour=10, minute=0, second=0)
        self.slot = dict(division=1, starts=self.visit.isoformat(timespec="minutes"),
                         ends=(self.visit + timedelta(hours=1)).isoformat(timespec="minutes"))
        self.post(self.admin, "slot", self.slot)
        self.doc = dict(name="demo.pdf", mime="application/pdf",
                        content=base64.b64encode(b"%PDF-1.4 test").decode())
        self.form = dict(service=1, slot=1, goal="work", entered=now().date().isoformat(),
                         days=100, previous=False, appliesForPatent=False,
                         files={"migration": self.doc, "passport": self.doc})

    def post(self, token, action, data):
        with self.db:
            if action != "submit":
                self.db.execute("BEGIN IMMEDIATE")
            result, cookie = self.api.post(token, action, data)
            return cookie or result

    def staff(self, login, password):
        return self.post("", "staff", dict(login=login, password=password))

    def register(self, phone):
        self.post("", "sms", dict(phone=phone))
        return self.post("", "register", dict(phone=phone, code="123456", fullName="Тестовый заявитель"))

    def card(self, token):
        return self.api.get(token, "/api/state")["applications"][0]

    def review(self, app_id):
        current = self.post(self.officer, "start", dict(id=app_id))
        return dict(id=app_id, reviewId=current["reviewId"])

    def approve(self, review):
        items = self.card(self.officer)["reviewItems"]
        answers = {key: dict(accepted=True, comment="Проверено " + key) for key in items}
        self.post(self.officer, "findings", dict(review, findings=answers))

    def test_seed_only_once_and_contacts(self):
        self.post(self.admin, "division", dict(self.contact, id=1, phone="1234567", work_hours="Пн"))
        self.post(self.admin, "service", dict(id=1, code="FP", title="Тест", description="Тест", active=False))
        initialize(self.path)
        state = self.api.get(self.admin, "/api/state")
        self.assertEqual(len(state["services"]), 1)
        self.assertFalse(state["services"][0].active)
        self.assertEqual(state["divisions"][0].work_hours, "Пн")
        self.assertEqual(state["divisions"][0].phone, "1234567")
        with self.assertRaises(RequestError):
            self.post(self.user, "submit", self.form)
        self.assertEqual(self.db.execute("SELECT available FROM slots").fetchone()[0], 1)

    def test_policy_config_and_early_patent(self):
        path = self.path.with_suffix(".json")
        path.write_text(json.dumps(dict(workDeadlineDays=7, nonWorkStayThresholdDays=10,
                                        nonWorkDeadlineDays=15)), encoding="utf-8")
        policy = FingerprintingPolicy(path)
        form = self.api.service.validator.validateDates(self.form)
        self.assertEqual(policy.calculateDeadline(form), (now().date() + timedelta(days=7)).isoformat())
        with self.assertRaises(RequestError):
            policy.evaluateApplicability(dict(form, goal="other", days=10))
        self.assertEqual(policy.evaluateApplicabilityAndDeadline(dict(form, goal="other", days=11)),
                         (now().date() + timedelta(days=15)).isoformat())
        with self.assertRaises(RequestError):
            policy.evaluateApplicability(dict(form, previous=True))
        early = dict(self.form, appliesForPatent=True, patent=self.form["entered"])
        preview = self.post(self.user, "preview", early)
        self.assertTrue(preview["lateSlot"] and preview["slots"][0]["lateSlot"])
        self.assertEqual(preview["deadline"], early["patent"])
        self.assertTrue(self.post(self.user, "submit", early)["lateSlot"])
        self.assertTrue(self.card(self.user)["lateSlot"])

    def test_request_after_all_accepted(self):
        key = self.post(self.user, "submit", self.form)["id"]
        review = self.review(key)
        self.approve(review)
        choices = self.card(self.officer)["actions"]["decisions"]
        self.assertFalse(choices[""]["request"])
        self.assertTrue(choices["visa"]["request"])
        self.post(self.officer, "request", dict(review, missing="visa", comment="Нужна виза"))
        with self.assertRaises(RequestError):
            self.post(self.user, "supplement", dict(self.form, id=key, days=130))
        self.assertEqual(self.card(self.user)["status"], "supplement")
        self.post(self.user, "supplement", dict(self.form, id=key, files={"visa": self.doc}))
        current = self.review(key)
        with self.assertRaises(RequestError):
            self.post(self.officer, "admit", review)
        self.assertIn("visa", self.card(self.officer)["reviewItems"])
        self.approve(current)
        self.post(self.officer, "admit", current)
        card = self.card(self.user)
        self.assertEqual(card["slot_id"], 1)
        self.assertTrue(all(d["attached_at"] for d in card["documents"]))
        self.assertIn("Проверено passport", [f["comment"] for f in card["reviewHistory"][0]["findings"]])

    def test_booking_rollback_and_conflict(self):
        with patch.object(self.api.service.repo, "saveEvent", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.OperationalError):
                self.post(self.user, "submit", self.form)
        self.assertEqual(self.db.execute("SELECT count(*) FROM applications").fetchone()[0], 0)
        self.post(self.user, "submit", self.form)
        stranger = self.register("+79990000002")
        with self.assertRaises(RequestError) as conflict:
            self.post(stranger, "submit", self.form)
        self.assertEqual(conflict.exception.status, 409)
        for token in (stranger, self.admin):
            with self.assertRaises(RequestError):
                self.api.get(token, "/api/file/1/passport")
        with self.assertRaises(RequestError):
            self.post(self.user, "start", {"id": 1})
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_visit_and_issue(self):
        early = dict(self.form, appliesForPatent=True, patent=self.form["entered"])
        key = self.post(self.user, "submit", early)["id"]
        review = self.review(key)
        self.approve(review)
        self.post(self.officer, "admit", review)
        record = dict(review, record="ДЕМО", date=self.visit.date().isoformat())
        with self.assertRaises(RequestError):
            self.post(self.officer, "record", record)
        with patch("applications.now", return_value=self.visit), patch("domain.now", return_value=self.visit):
            with self.assertRaises(RequestError):
                self.post(self.officer, "record", dict(record, date=self.form["entered"]))
            self.post(self.officer, "record", record)
            self.assertNotIn("result", self.card(self.user))
            self.post(self.officer, "complete", review)
            card = self.card(self.user)
            self.assertTrue(card["result"]["issued"] and card["result"]["late"])
            self.assertEqual(card["status"], "done")
            self.assertIn("warning", [f["assessment"] for f in card["reviewHistory"][0]["findings"]])
            with self.assertRaises(RequestError):
                self.post(self.officer, "complete", review)

    def test_expired_slot(self):
        key = self.post(self.user, "submit", self.form)["id"]
        review = self.review(key)
        self.approve(review)
        with patch("applications.now", return_value=self.visit):
            self.assertFalse(self.card(self.officer)["actions"]["decisions"][""]["admit"])
            with self.assertRaises(RequestError):
                self.post(self.officer, "admit", review)

    def test_sms_and_user_metadata(self):
        state = self.api.get(self.user, "/api/state")
        self.assertEqual(state["fullName"], "Тестовый заявитель")
        self.assertTrue(state["registeredAt"])
        with self.assertRaises(RequestError):
            self.post("", "login", {"phone": "+79990000001", "code": "123456"})

    def test_overlapping_batch(self):
        other = dict(starts=(self.visit + timedelta(hours=1)).isoformat(timespec="minutes"),
                     ends=(self.visit + timedelta(hours=2)).isoformat(timespec="minutes"))
        with self.assertRaises(RequestError):
            self.post(self.admin, "slot", dict(division=1, slots=[other, other]))
        self.assertEqual(len(self.api.get(self.admin, "/api/state")["slots"]), 1)

    def test_correct_form_and_file_together(self):
        key = self.post(self.user, "submit", self.form)["id"]
        review = self.review(key)
        answers = {"form": dict(accepted=False, comment="Уточните срок пребывания"),
                   "migration": dict(accepted=False, comment="Не виден номер"),
                   "passport": dict(accepted=True, comment="Читается")}
        self.post(self.officer, "findings", dict(review, findings=answers))
        with self.assertRaises(RequestError):
            self.post(self.officer, "admit", review)
        self.post(self.officer, "request", dict(review, comment="Исправьте оба пункта"))
        with self.assertRaises(RequestError):
            self.post(self.user, "supplement", dict(self.form, id=key, days=130, files={}))
        before = self.card(self.user)
        self.assertEqual(before["days"], 100)
        later = now() + timedelta(seconds=2)
        replacement = dict(self.doc, name="new.pdf", content=base64.b64encode(b"%PDF-1.5 new").decode())
        with patch("repositories.now", return_value=later), patch("domain.now", return_value=later):
            self.post(self.user, "supplement", dict(self.form, id=key, days=130, files={"migration": replacement}))
        after = self.card(self.user)
        self.assertEqual(after["days"], 130)
        self.assertEqual(after["documents"][0]["attached_at"], later.isoformat())
        self.assertEqual(after["documents"][1], before["documents"][1])
        self.assertEqual(after["reviewHistory"], before["reviewHistory"])
        self.assertEqual(after["status"], "review")

    def test_other_goal_and_patent_dates(self):
        with self.assertRaises(RequestError):
            self.post(self.user, "preview", dict(self.form, goal="other", days=90))
        other = self.post(self.user, "preview", dict(self.form, goal="other", days=91, previous=True))
        self.assertEqual(other["deadline"], (now().date() + timedelta(days=90)).isoformat())
        earlier = (now().date() - timedelta(days=1)).isoformat()
        with self.assertRaises(RequestError):
            self.post(self.user, "preview", dict(self.form, appliesForPatent=True, patent=earlier))
        normal = self.post(self.user, "preview", self.form)
        self.assertEqual(normal["deadline"], (now().date() + timedelta(days=30)).isoformat())
