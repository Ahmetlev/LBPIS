"""Сценарии заявки. Вся работа с БД проходит через репозиторий."""
import sqlite3
from dataclasses import asdict
from datetime import datetime

from common import RequestError, SubmissionFailure, calendar_date, field, integer, now
from domain import Application, Document, Finding, FindingAssessment, Result


class ApplicationService:
    def __init__(self, repository, validator, policy, catalog):
        self.repo = repository
        self.validator = validator
        self.policy = policy
        self.catalog = catalog

    def preview(self, data):
        form = self.validator.validateDates(data)
        deadline = self.policy.evaluateApplicabilityAndDeadline(form)
        service_id = integer(data, "service", "Услуга")
        slots = self.catalog.options(service_id, deadline)
        selected = next((s for s in slots if s["id"] == data.get("slot")), None)
        if data.get("slot") and not selected:
            raise RequestError("Слот уже недоступен. Выберите другое время.", 409)
        return {"deadline": deadline, "slots": slots, "lateSlot": selected and selected["lateSlot"]}

    def submitApplication(self, applicantId, data):
        command = self.validator.validateSubmission(data)
        deadline = self.policy.evaluateApplicabilityAndDeadline(command.form)
        committing = False
        try:
            command.slot, command.address = self.repo.beginAndLockSlot(command.slot_id, command.service_id)
            late = self.policy.isSlotAfterDeadline(command.slot.slotDate, deadline)
            changes = Application.createNew(applicantId, command, deadline)
            self.repo.save(changes)
            committing = True
            self.repo.commit()
        except RequestError:
            self.repo.rollbackIfActive()
            raise
        except sqlite3.Error as error:
            # После попытки COMMIT без открытой транзакции нельзя утверждать,
            # что запись отменена. До COMMIT сохранение ещё не могло завершиться.
            try:
                uncertain = committing and not self.repo.inTransaction()
                self.repo.rollbackIfActive()
            except sqlite3.Error as rollback_error:
                raise SubmissionFailure("unknown") from rollback_error
            raise SubmissionFailure("unknown" if uncertain else "rolledBack") from error
        except Exception:
            self.repo.rollbackIfActive()
            raise
        return {"id": changes.application.id, "status": changes.application.status,
                "deadline": deadline, "slotInfo": asdict(command.slot), "address": command.address,
                "lateSlot": late}

    @staticmethod
    def canTransfer(details):
        return (details.application.status in ("submitted", "review")
                and details.appointment["starts"] <= now().isoformat())

    def reschedule(self, applicantId, data):
        app = self.repo.findById(integer(data, "id", "Заявка"), applicantId)
        details = self.repo.details(app)
        old = details.appointment
        if not self.canTransfer(details):
            raise RequestError("Перенос доступен только при истечении времени до допуска.")
        slot, address = self.repo.beginAndLockSlot(integer(data, "slot", "Время"), app.service_id, transfer=True)
        app.slot_id, app.visit_address = slot.id, address
        comment = (f"Перенос с {old['starts'][:16].replace('T', ' ')} "
                   f"на {slot.starts[:16].replace('T', ' ')}. {address}")
        self.repo.update(app, app.transitionTo(app.status, applicantId, comment))
        return {"lateSlot": self.policy.isSlotAfterDeadline(slot.slotDate, app.deadline)}

    def supplementApplication(self, applicantId, data):
        app = self.repo.findById(integer(data, "id", "Заявка"), applicantId)
        if app.status != "supplement":
            raise RequestError("Сейчас заявка не ожидает дополнений.")
        details = self.repo.details(app)
        form = self.validator.validateDates(data)
        deadline = self.policy.evaluateApplicabilityAndDeadline(form)
        labels, missing = self.documentRequests(details)
        docs = self.validator.validateAttachments(data, labels)
        changed = {doc.kind for doc in docs}
        if missing and missing not in changed:
            raise RequestError(f"Приложите запрошенный документ «{labels[missing]}».")
        remove = data.get("removeVisa") is True
        available = {doc["kind"] for doc in details.documents} | changed
        if remove:
            if "visa" in changed or "visa" not in available or "visa" in Document.mandatoryKinds:
                raise RequestError("Удалить можно только ранее приложенную визу без одновременной замены.")
            available.remove("visa")
            changed.add("visa")
        if any(getattr(app, key) != value for key, value in form.items()):
            changed.add("form")
        required = {f.kind for f in details.reviews[-1].findings if f.requiresApplicantAction()}
        if not changed or required - changed:
            raise RequestError("Исправьте все отмеченные пункты и приложите запрошенные файлы.")
        self.validator.validateRequiredKinds(available)
        for key, value in form.items():
            setattr(app, key, value)
        app.deadline = deadline
        self.repo.saveDocuments(app.id, docs, remove)
        self.repo.update(app, app.transitionTo("review", applicantId, "Исправления приняты на повторную проверку"))
        return {"lateSlot": self.policy.isSlotAfterDeadline(details.appointment["starts"][:10], deadline)}

    def documentRequests(self, details):
        requests = self.repo.requests(details.application.id)
        labels = {row["kind"]: row["label"] for row in requests}
        if details.application.status == "supplement" and requests:
            if requests[-1]["review_id"] == details.reviews[-1].id:
                return labels, requests[-1]["kind"]
        return labels, None

    def getApplicationForReview(self, officerId, appId):
        return self.repo.details(self.repo.findById(appId))

    def getApplicantApplications(self, applicantId):
        return [self.card(self.repo.details(app)) for app in self.repo.findByApplicant(applicantId)]

    def getStatistics(self):
        return self.repo.countByStatus()

    def queue(self, officerId):
        return [self.card(self.getApplicationForReview(officerId, key), officerId)
                for key in self.repo.allIds()]

    def file(self, app_id, kind, owner):
        self.repo.findById(app_id, owner)
        return self.repo.file(app_id, kind)

    def validResult(self, details):
        result = details.result
        if not result:
            return False
        recorded = next((e["time"] for e in details.history if e["status"] == "issuance"), None)
        if not recorded or recorded > now().isoformat():
            return False
        if result.issued and not recorded <= result.issued <= now().isoformat():
            return False
        try:
            calendar_date(result.procedure_date, "Дата прохождения")
            self.policy.validateProcedure(details, result.procedure_date, datetime.fromisoformat(recorded))
        except ValueError:
            return False
        return True

    def allowedActions(self, details, officerId):
        """Единый источник разрешений для карточки и повторной проверки перед записью."""
        app, review = details.application, details.review
        started = details.appointment["starts"] <= now().isoformat()
        if not review:
            return {"start": app.status in ("submitted", "review")}
        if review.officer_id != officerId:
            return {}
        approved = review.approved(details.required)
        if app.status == "review":
            actions = {"findings": True}
            if review.hasAllMandatoryFindings(details.required):
                actions["decisions"] = {
                    "": {"request": not approved, "admit": approved and not started},
                    "other": {"request": True, "admit": False},
                }
                if "visa" not in details.required:
                    actions["decisions"]["visa"] = {"request": True, "admit": False}
            return actions
        if review.decision != "admitted" or not approved:
            return {}
        if app.status == "visit":
            return {"record": started and not details.result}
        if app.canBeCompleted(details.result):
            return {"complete": self.validResult(details)}
        return {}

    def card(self, details, officer_id=None):
        app, review = details.application, details.review
        info = asdict(app)
        info.update(appointment=details.appointment, documents=details.documents, history=details.history)
        info["started"] = details.appointment["starts"] <= now().isoformat()
        info["lateSlot"] = self.policy.isSlotAfterDeadline(details.appointment["starts"][:10], app.deadline)
        info["documentLabels"], info["missing"] = self.documentRequests(details)
        info["documentLabels"] = {**Document.labels, **info["documentLabels"]}
        info["reviewHistory"] = [asdict(r) for r in details.reviews if r.closed or officer_id]
        if app.status == "supplement":
            info["requested"] = [f.kind for f in details.reviews[-1].findings
                                 if f.requiresApplicantAction() and f.kind != info["missing"]]
            info["documentFields"] = self.validator.documentFields(
                details.required, info["documentLabels"], info["missing"], info["requested"])
        if officer_id:
            info["reviewId"] = review.id if review else None
            info["reviewItems"] = details.required
            info["findings"] = {f.kind: asdict(f) for f in review.findings} if review else {}
            info["actions"] = self.allowedActions(details, officer_id)
        elif self.canTransfer(details):
            info["transferSlots"] = self.catalog.options(app.service_id, app.deadline, transfer=True)
        if details.result and (officer_id or (app.status == "done" and details.result.issued)):
            if self.validResult(details):
                info["result"] = dict(**asdict(details.result), confirmation=details.result.formatConfirmation())
            else:
                info["invalidResult"] = True
        return info

    def authorize(self, officer_id, data, action):
        details = self.getApplicationForReview(officer_id, integer(data, "id", "Заявка"))
        if details.review and details.review.officer_id != officer_id:
            raise RequestError("Проверку ведёт другой сотрудник.", 403)
        if action != "start" and (not details.review or details.review.id != integer(data, "reviewId", "Проверка")):
            raise RequestError("Проверка изменилась. Обновите заявку.", 409)
        actions = self.allowedActions(details, officer_id)
        if action in ("admit", "request"):
            key = data.get("missing", "") if action == "request" else ""
            if not isinstance(key, str):
                raise RequestError("Выберите документ из списка.")
            actions = actions.get("decisions", {}).get(key, {})
        if not actions.get(action):
            if action == "admit" and details.appointment["starts"] <= now().isoformat():
                raise RequestError("Время прошло. Заявителю нужно выбрать новое время в карточке.", 409)
            if action == "record":
                raise RequestError("Проверьте допуск и наступление времени визита.")
            raise RequestError("Действие недоступно. Проверьте статус, оценки и комплект документов.")
        return details

    def startReview(self, officerId, data):
        app = self.authorize(officerId, data, "start").application
        review_id = self.repo.startReview(app.id, officerId)
        if app.status == "submitted":
            self.repo.update(app, app.transitionTo("review", officerId, "Сотрудник начал проверку"))
        return {"reviewId": review_id}

    def saveReviewFindings(self, officerId, data):
        details = self.authorize(officerId, data, "findings")
        answers = data.get("findings")
        if not isinstance(answers, dict) or set(answers) != set(details.required):
            raise RequestError("Оцените анкету и все приложенные документы.")
        findings = []
        for kind, answer in answers.items():
            if not isinstance(answer, dict) or type(answer.get("accepted")) is not bool:
                raise RequestError("Выберите оценку каждого пункта.")
            comment = answer.get("comment", "")
            if not isinstance(comment, str) or len(comment) > 500:
                raise RequestError("Комментарий к пункту должен быть не длиннее 500 символов.")
            assessment = FindingAssessment.COMPLIANT if answer["accepted"] else FindingAssessment.NEEDS_CORRECTION
            findings.append(Finding(kind, assessment, comment.strip()))
        self.repo.saveFindings(details.review.id, findings)
        return {}

    def requestDocuments(self, officerId, data):
        details = self.authorize(officerId, data, "request")
        app, review = details.application, details.review
        comment = field(data, "comment", "Что нужно исправить", 800)
        kind = data.get("missing")
        if kind:
            label = Document.labels.get(kind)
            if kind == "other":
                label = field(data, "documentName", "Название документа", 100)
                labels, _ = self.documentRequests(details)
                known = [*Document.labels.values(), *labels.values()]
                if label.casefold() in {name.casefold() for name in known}:
                    raise RequestError("Используйте название нового документа или оцените существующий.")
                kind = f"extra_{review.id}"
            self.repo.addRequest(review.id, kind, label)
            comment = f"Приложите документ «{label}». {comment}"
            self.repo.saveFindings(review.id, [Finding(kind, FindingAssessment.NEEDS_CORRECTION, comment)])
        review.complete("supplement")
        self.repo.saveReview(review)
        self.repo.update(app, app.transitionTo("supplement", officerId, comment))
        return {}

    def admitVisit(self, officerId, data):
        details = self.authorize(officerId, data, "admit")
        app = details.application
        event = app.transitionTo("visit", officerId, "Допущен к визиту")
        if event.time >= details.appointment["starts"]:
            raise RequestError("Время записи прошло. Требуется перенос.", 409)
        details.review.decision = "admitted"
        self.repo.saveReview(details.review)
        self.repo.update(app, event)
        return {}

    def recordProcedure(self, officerId, data):
        details = self.authorize(officerId, data, "record")
        app = details.application
        procedure = calendar_date(data.get("date"), "Дата прохождения").isoformat()
        self.policy.validateProcedure(details, procedure, now())
        late = self.policy.checkOverdue(app.deadline, procedure)
        result = Result(app.id, officerId, field(data, "record", "Номер записи", 80), procedure, late)
        self.repo.record(result)
        comment = "Дактилоскопия и фотографирование пройдены"
        if late:
            warning = Finding("DEADLINE_CHECK", FindingAssessment.WARNING, "Срок прохождения превышен")
            self.repo.saveFindings(details.review.id, [warning])
            comment += ". " + warning.comment
        self.repo.update(app, app.transitionTo("issuance", officerId, comment))
        return {}

    def completeApplication(self, officerId, data):
        details = self.authorize(officerId, data, "complete")
        app = details.application
        details.result.issued = now().isoformat()
        self.repo.issue(details.result)
        details.review.complete("completed")
        self.repo.saveReview(details.review)
        self.repo.update(app, app.transitionTo("done", officerId, "Подтверждение выдано"))
        return {}
