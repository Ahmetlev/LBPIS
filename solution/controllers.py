"""Входные точки ролей. Права проверяются заново при каждом действии."""
import re
from dataclasses import asdict

from applications import ApplicationService
from catalog import CatalogService
from common import RequestError, integer
from policy import ApplicationValidator
from repositories import ApplicationRepository, CatalogRepository, UserRepository
from sessions import SessionService


class ApplicationController:
    def __init__(self, sessions, service, catalog):
        self.sessions = sessions
        self.service = service
        self.catalog = catalog

    def submitApplication(self, token, command):
        return self.service.submitApplication(self.sessions.requireApplicant(token), command)

    def supplementApplication(self, token, command):
        return self.service.supplementApplication(self.sessions.requireApplicant(token), command)

    def getMyApplications(self, token):
        return self.service.getApplicantApplications(self.sessions.requireApplicant(token))

    def getAvailableServices(self, token):
        self.sessions.requireApplicant(token)
        return self.catalog.getAvailableServices()

    def getAvailableDivisionsAndSlots(self, token, serviceId):
        self.sessions.requireApplicant(token)
        return self.catalog.options(serviceId)

    def preview(self, token, data):
        self.sessions.requireApplicant(token)
        return self.service.preview(data)

    def reschedule(self, token, data):
        return self.service.reschedule(self.sessions.requireApplicant(token), data)

    def getApplicationForReview(self, token, appId):
        officer = self.sessions.requireOfficer(token)
        return self.service.card(self.service.getApplicationForReview(officer, appId), officer)

    def startReview(self, token, data):
        return self.service.startReview(self.sessions.requireOfficer(token), data)

    def saveReviewFindings(self, token, data):
        return self.service.saveReviewFindings(self.sessions.requireOfficer(token), data)

    def requestDocuments(self, token, data):
        return self.service.requestDocuments(self.sessions.requireOfficer(token), data)

    def admitVisit(self, token, data):
        return self.service.admitVisit(self.sessions.requireOfficer(token), data)

    def recordProcedure(self, token, data):
        return self.service.recordProcedure(self.sessions.requireOfficer(token), data)

    def completeApplication(self, token, data):
        return self.service.completeApplication(self.sessions.requireOfficer(token), data)


class AdminController:
    def __init__(self, sessions, service, catalog):
        self.sessions = sessions
        self.service = service
        self.catalog = catalog

    def upsertService(self, token, data):
        self.sessions.requireAdmin(token)
        return asdict(self.catalog.saveService(data))

    def upsertDivision(self, token, data):
        self.sessions.requireAdmin(token)
        return asdict(self.catalog.saveDivision(data))

    def createSlots(self, token, data):
        self.sessions.requireAdmin(token)
        slots = self.catalog.generateSlots(integer(data, "division", "Подразделение"), data.get("slots", [data]))
        return {"slots": slots}

    def getStatistics(self, token):
        self.sessions.requireAdmin(token)
        return self.service.getStatistics()


class Router:
    def __init__(self, db, policy):
        self.sessions = SessionService(UserRepository(db))
        self.catalog = CatalogService(CatalogRepository(db), policy)
        self.service = ApplicationService(ApplicationRepository(db), ApplicationValidator(), policy, self.catalog)
        self.app = ApplicationController(self.sessions, self.service, self.catalog)
        self.admin = AdminController(self.sessions, self.service, self.catalog)

    def state(self, token, user):
        state = {"role": user.role, "fullName": user.fullName, "registeredAt": user.createdAt}
        if user.role == "admin":
            return dict(state, counts=self.admin.getStatistics(token), **self.catalog.administration())
        if user.role == "officer":
            return dict(state, applications=self.service.queue(self.sessions.requireOfficer(token)))
        services = self.app.getAvailableServices(token)
        slots = self.app.getAvailableDivisionsAndSlots(token, services[0].id) if services else []
        return dict(state, services=services, slots=slots, uploads=self.service.validator.uploadRules(),
                    questionnaire=self.service.validator.questionnaireRules(),
                    applications=self.app.getMyApplications(token))

    def get(self, token, path):
        user = self.sessions.authenticate(token)
        if path == "/api/state":
            return self.state(token, user)
        match = re.fullmatch(r"/api/review/([0-9]{1,18})", path)
        if match:
            return self.app.getApplicationForReview(token, int(match[1]))
        match = re.fullmatch(r"/api/file/([0-9]{1,18})/(passport|migration|visa|extra_[0-9]+)", path)
        if match and user.role != "admin":
            app_id, kind = match.groups()
            return self.service.file(int(app_id), kind, user.id if user.role == "applicant" else None)
        raise RequestError("Страница не найдена.", 404)

    def post(self, token, action, data):
        if action == "sms":
            return self.sessions.requestSmsCode(data), None
        if action in ("register", "login", "staff"):
            return {}, self.sessions.signIn(token, action, data)
        if action == "logout":
            self.sessions.logout(token)
            return {}, ""
        handlers = {
            "submit": self.app.submitApplication, "preview": self.app.preview,
            "supplement": self.app.supplementApplication, "reschedule": self.app.reschedule,
            "start": self.app.startReview, "findings": self.app.saveReviewFindings,
            "request": self.app.requestDocuments, "admit": self.app.admitVisit,
            "record": self.app.recordProcedure, "complete": self.app.completeApplication,
            "division": self.admin.upsertDivision, "slot": self.admin.createSlots,
            "service": self.admin.upsertService,
        }
        if action not in handlers:
            raise RequestError("Неизвестное действие.", 404)
        return handlers[action](token, data), None
