"""Проверка анкеты и вложений, правила раздела 2 дорожной карты."""
import base64
import binascii
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from common import ROOT, RequestError, calendar_date, field, integer, now
from domain import Document, EntryGoal, SubmitApplicationCommand


class ApplicationValidator:
    goals = {EntryGoal.WORK: "Работа", EntryGoal.NON_WORK: "Другая цель"}
    patentGoal = EntryGoal.WORK
    maxStayDays = 36500
    signatures = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n",
                  "image/jpeg": b"\xff\xd8\xff"}
    extensions = {"application/pdf": (".pdf",), "image/png": (".png",),
                  "image/jpeg": (".jpg", ".jpeg")}
    maxFileSizeBytes = 2 * 1024 * 1024

    def documentFields(self, existing=(), labels=None, missing=None, corrections=()):
        """Какие файлы нужно загрузить сейчас с учётом уже сохранённых документов."""
        fields = []
        for kind, label in {**Document.labels, **(labels or {})}.items():
            attached = kind in existing
            removable = attached and kind == "visa" and kind not in Document.mandatoryKinds
            required = (kind == missing or (not attached and kind in Document.mandatoryKinds)
                        or (kind in corrections and not removable))
            fields.append(dict(kind=kind, label=label, attached=attached, required=required,
                               requested=kind == missing, removeField="removeVisa" if removable else None))
        return fields

    def questionnaireRules(self):
        return dict(goals=self.goals, patentGoal=self.patentGoal, maxStayDays=self.maxStayDays)

    def uploadRules(self):
        return dict(fields=self.documentFields(), maxBytes=self.maxFileSizeBytes,
                    extensions=[ext for group in self.extensions.values() for ext in group])

    @staticmethod
    def validateRequiredKinds(kinds):
        missing = Document.mandatoryKinds.difference(kinds)
        if missing:
            names = ", ".join(Document.labels[kind] for kind in sorted(missing))
            raise RequestError(f"Приложите обязательные документы: {names}.")

    def validateSubmission(self, data):
        form = self.validateDates(data)
        documents = self.validateAttachments(data)
        self.validateRequiredKinds(doc.kind for doc in documents if doc.isMandatoryKind())
        return SubmitApplicationCommand(integer(data, "service", "Услуга"),
                                        integer(data, "slot", "Время визита"), form, documents)

    def validateDates(self, data):
        goal = data.get("goal")
        if not isinstance(goal, str) or goal not in self.goals or type(data.get("previous")) is not bool:
            raise RequestError("Проверьте цель въезда и сведения о прошлой процедуре.")
        entered = calendar_date(data.get("entered"), "Дата въезда")
        days = integer(data, "days", "Срок пребывания")
        if entered > now().date() or days > self.maxStayDays:
            raise RequestError("Проверьте дату въезда и срок пребывания.")
        applies = data.get("appliesForPatent", False)
        if type(applies) is not bool or (goal != self.patentGoal and applies):
            raise RequestError("Проверьте сведения об обращении за патентом.")
        patent = None
        if applies:
            patent = calendar_date(data.get("patent"), "Дата обращения за патентом")
            if patent < entered:
                raise RequestError("Дата обращения за патентом не может быть раньше въезда.")
        elif data.get("patent"):
            raise RequestError("Уточните, обращаетесь ли вы за патентом.")
        return dict(goal=goal, entered=entered.isoformat(), days=days, previous=data["previous"],
                    applies_for_patent=applies, patent=patent.isoformat() if patent else None)

    def validateAttachments(self, data, extra_kinds=()):
        files = data.get("files", {})
        allowed = {*Document.labels, *extra_kinds}
        if not isinstance(files, dict) or set(files) - allowed:
            raise RequestError("Неизвестный тип документа.")
        documents = []
        for kind, file in files.items():
            if not isinstance(file, dict) or not isinstance(file.get("mime"), str):
                raise RequestError("Проверьте формат вложения.")
            name = field(file, "name", "Имя файла", 160)
            mime = file["mime"]
            if (name != file["name"] or any(c in name for c in "/\\:\0")
                    or any(ord(c) < 32 for c in name)
                    or Path(name).suffix.lower() not in self.extensions.get(mime, ())):
                raise RequestError("Расширение файла должно соответствовать формату PDF, PNG или JPEG.")
            try:
                content = base64.b64decode(file.get("content", ""), validate=True)
            except (ValueError, TypeError, binascii.Error):
                raise RequestError("Документ повреждён.") from None
            if (mime not in self.signatures or not content.startswith(self.signatures[mime])
                    or len(content) > self.maxFileSizeBytes):
                raise RequestError("Требуется PDF, PNG или JPEG размером до 2 МБ.")
            documents.append(Document(kind, name, mime, content))
        return documents


class FingerprintingPolicy:
    def __init__(self, path=ROOT / "rules.json"):
        rules = json.loads(path.read_text(encoding="utf-8"))
        self.workDeadlineDays = integer(rules, "workDeadlineDays", "Срок по п. 2.1")
        self.nonWorkDeadlineDays = integer(rules, "nonWorkDeadlineDays", "Срок по п. 2.2")
        self.nonWorkStayThresholdDays = integer(rules, "nonWorkStayThresholdDays", "Порог по п. 2.2")
        if max(self.workDeadlineDays, self.nonWorkDeadlineDays, self.nonWorkStayThresholdDays) > 36500:
            raise ValueError("Проверьте правила в rules.json")

    def evaluateApplicability(self, form):
        if form["goal"] == EntryGoal.WORK:
            if form["previous"]:
                raise RequestError("По п. 2.1 повторная процедура не требуется.")
        elif form["days"] <= self.nonWorkStayThresholdDays:
            raise RequestError(f"По п. 2.2 срок пребывания должен превышать {self.nonWorkStayThresholdDays} суток.")

    def calculateDeadline(self, form):
        work = form["goal"] == EntryGoal.WORK
        days = self.workDeadlineDays if work else self.nonWorkDeadlineDays
        deadline = (date.fromisoformat(form["entered"]) + timedelta(days=days)).isoformat()
        return min(deadline, form["patent"]) if work and form["applies_for_patent"] else deadline

    def evaluateApplicabilityAndDeadline(self, form):
        self.evaluateApplicability(form)
        return self.calculateDeadline(form)

    def checkOverdue(self, calculatedDeadline, procedureDate):
        return procedureDate > calculatedDeadline

    def isSlotAfterDeadline(self, slotDate, calculatedDeadline):
        return self.checkOverdue(calculatedDeadline, slotDate)

    def validateProcedure(self, details, procedure, current):
        start = datetime.fromisoformat(details.appointment["starts"])
        end = datetime.fromisoformat(details.appointment["ends"])
        submitted = details.application.submitted_at
        admitted = next((e["time"] for e in details.history if e["status"] == "visit"), None)
        if not submitted or not admitted or not submitted <= admitted < start.isoformat():
            raise RequestError("Время допуска не согласуется с подачей и началом визита.")
        if current < start:
            raise RequestError("Назначенное время визита ещё не наступило.")
        earliest = max(details.application.entered, submitted[:10], admitted[:10], start.date().isoformat())
        latest = min(current.date(), (end - timedelta(seconds=1)).date()).isoformat()
        if not earliest <= procedure <= latest:
            raise RequestError("Укажите фактическую дату в пределах визита, не позднее сегодняшнего дня.")
