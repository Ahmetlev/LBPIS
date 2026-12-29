"""Предметные объекты. Методы названы как на диаграммах ЛБ 4 и 5."""
from dataclasses import dataclass, field
from enum import StrEnum

from common import RequestError, now


class UserRole(StrEnum):
    APPLICANT = "applicant"
    OFFICER = "officer"
    ADMIN = "admin"


class ApplicationStatus(StrEnum):
    SUBMITTED = "submitted"
    IN_REVIEW = "review"
    AWAITING_VISIT = "visit"
    AWAITING_ISSUANCE = "issuance"
    NEEDS_SUPPLEMENT = "supplement"
    COMPLETED = "done"


class EntryGoal(StrEnum):
    WORK = "work"
    NON_WORK = "other"


class FindingAssessment(StrEnum):
    COMPLIANT = "compliant"
    NEEDS_CORRECTION = "correction"
    WARNING = "warning"


@dataclass
class User:
    id: int
    role: UserRole
    fullName: str
    createdAt: str | None
    phone: str | None
    staffLogin: str | None
    passwordHash: str | None = field(repr=False)

    def isStaff(self):
        return self.role in (UserRole.ADMIN, UserRole.OFFICER)


@dataclass
class Service:
    id: int | None
    code: str
    title: str
    description: str
    active: bool

    def activate(self):
        self.active = True

    def deactivate(self):
        self.active = False


@dataclass
class Division:
    id: int | None
    name: str
    address: str
    phone: str
    work_hours: str = ""

    def updateSchedule(self, schedule):
        self.work_hours = schedule.strip()


@dataclass
class Slot:
    id: int | None
    division_id: int
    starts: str
    ends: str
    available: bool = True

    @property
    def slotDate(self):
        return self.starts[:10]

    def reserve(self):
        if not self.available or self.starts <= now().isoformat():
            raise RequestError("Слот уже недоступен. Выберите другое время.", 409)
        self.available = False


@dataclass
class DivisionAvailability:
    division: Division
    freeSlots: list[Slot]


@dataclass
class Document:
    labels = {"passport": "Паспорт", "migration": "Миграционная карта", "visa": "Виза"}
    mandatoryKinds = frozenset({"passport", "migration"})

    kind: str
    name: str
    mime: str
    data: bytes = field(repr=False)
    attached_at: str | None = None

    def isMandatoryKind(self):
        return self.kind in self.mandatoryKinds


@dataclass
class Finding:
    kind: str
    assessment: FindingAssessment
    comment: str

    def requiresApplicantAction(self):
        return self.assessment == FindingAssessment.NEEDS_CORRECTION


@dataclass
class Review:
    id: int
    application_id: int
    officer_id: int
    opened: str
    closed: str | None
    decision: str | None
    findings: list[Finding] = field(default_factory=list)

    def hasAllMandatoryFindings(self, required):
        return set(required) == {f.kind for f in self.findings
                                 if f.assessment != FindingAssessment.WARNING}

    def approved(self, required):
        return self.hasAllMandatoryFindings(required) and not any(
            f.requiresApplicantAction() for f in self.findings
        )

    def complete(self, decision):
        if self.closed:
            raise RequestError("Проверка уже закрыта.")
        self.decision = decision
        self.closed = now().isoformat()


@dataclass
class Result:
    application_id: int
    officer_id: int
    record_number: str
    procedure_date: str
    late: bool
    issued: str | None = None

    def formatConfirmation(self):
        day = ".".join(reversed(self.procedure_date.split("-")))
        return f"Дактилоскопия и фотографирование пройдены {day}. Номер записи: {self.record_number}."


@dataclass
class StatusEvent:
    previous_status: str | None
    status: str
    actor_id: int
    time: str
    comment: str


@dataclass
class Application:
    id: int | None
    applicant_id: int
    service_id: int
    slot_id: int
    goal: str
    entered: str
    days: int
    previous: bool
    patent: str | None
    deadline: str
    status: str
    visit_address: str
    submitted_at: str
    applies_for_patent: bool

    @staticmethod
    def createNew(applicantId, command, deadline):
        submitted = now().isoformat()
        app = Application(None, applicantId, command.service_id, command.slot.id,
                          **command.form, deadline=deadline, status=ApplicationStatus.SUBMITTED,
                          visit_address=command.address, submitted_at=submitted)
        event = StatusEvent(None, app.status, applicantId, submitted, "Заявление подано")
        return ApplicationChangeSet(app, command.documents, event)

    def transitionTo(self, newStatus, actorId, comment):
        transitions = {
            "submitted": {"review", "submitted"},
            "review": {"supplement", "visit", "review"},
            "supplement": {"review"},
            "visit": {"issuance"},
            "issuance": {"done"},
        }
        if newStatus not in transitions.get(self.status, set()):
            raise RequestError("Недопустимый переход статуса.")
        event = StatusEvent(self.status, newStatus, actorId, now().isoformat(), comment)
        self.status = newStatus
        return event

    def canBeCompleted(self, result):
        return (self.status == ApplicationStatus.AWAITING_ISSUANCE and result is not None
                and result.application_id == self.id and not result.issued
                and bool(result.record_number and result.procedure_date))


@dataclass
class SubmitApplicationCommand:
    service_id: int
    slot_id: int
    form: dict
    documents: list[Document]
    slot: Slot | None = None
    address: str = ""


@dataclass
class ApplicationChangeSet:
    application: Application
    documents: list[Document]
    event: StatusEvent


@dataclass
class ApplicationReviewDetails:
    application: Application
    documents: list[dict]
    required: list[str]
    review: Review | None
    appointment: dict
    result: Result | None
    history: list[dict]
    reviews: list[Review]
