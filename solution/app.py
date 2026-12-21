"""Учебный сервис записи на дактилоскопию и фотографирование."""
import argparse
import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
LOCAL_ZONE = timezone(timedelta(hours=5))
SMS_CODE = "123456"
REQUIRED_CHECKS = ("form", "passport", "migration")
FILE_TYPES = {"application/pdf", "image/png", "image/jpeg"}
MAX_FILE = 2 * 1024 * 1024


class RequestError(ValueError):
    def __init__(self, message, status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(LOCAL_ZONE).replace(microsecond=0, tzinfo=None)


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def password_hash(password):
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + digest(password, salt)


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(path):
    with connect(path) as db:
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        db.execute("INSERT OR IGNORE INTO service VALUES (1,?,?,1)",
                   ("Дактилоскопия и фотографирование", "Запись на очную процедуру"))
        for login, role, password in (
            ("officer", "officer", "Officer123!"), ("admin", "admin", "Admin123!")
        ):
            if not db.execute("SELECT id FROM users WHERE login=?", (login,)).fetchone():
                db.execute("INSERT INTO users(role,login,password_hash) VALUES (?,?,?)",
                           (role, login, password_hash(password)))
    db.close()


def field(data, key, label, maximum=200):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise RequestError(f"Проверьте поле «{label}».")
    return value.strip()


def integer(data, key, label):
    value = data.get(key)
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise RequestError(f"Проверьте поле «{label}».")
    return value


def calendar_date(value, label):
    try:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise RequestError(f"Укажите корректную дату «{label}».") from None


def questionnaire(data):
    goal = data.get("goal")
    if goal not in ("work", "other") or type(data.get("previous")) is not bool:
        raise RequestError("Проверьте цель въезда и сведения о прошлой процедуре.")
    entered = calendar_date(data.get("entered"), "Дата въезда")
    days = integer(data, "days", "Срок пребывания")
    if entered > now().date() or days > 36500:
        raise RequestError("Проверьте дату въезда и срок пребывания.")
    patent = None
    if goal == "work":
        if data["previous"]:
            raise RequestError("По п. 2.1 повторная процедура не требуется.")
        if type(data.get("appliesForPatent")) is not bool:
            raise RequestError("Укажите, обращаетесь ли вы за патентом.")
        if data["appliesForPatent"]:
            patent = calendar_date(data.get("patent"), "Дата обращения за патентом")
            if patent < entered:
                raise RequestError("Дата обращения за патентом не может быть раньше въезда.")
        deadline = entered + timedelta(days=30)
        if patent:
            deadline = min(deadline, patent)
    else:
        if days <= 90:
            raise RequestError("По п. 2.2 услуга предусмотрена при пребывании более 90 суток.")
        deadline = entered + timedelta(days=90)
    return (goal, entered.isoformat(), days, int(data["previous"]),
            patent.isoformat() if patent else None, deadline.isoformat())


def files_from(data, extra_kinds=()):
    files = data.get("files", {})
    allowed = {"passport", "migration", "visa", *extra_kinds}
    if not isinstance(files, dict) or set(files) - allowed:
        raise RequestError("Неизвестный тип документа.")
    output = {}
    for kind, file in files.items():
        if (not isinstance(file, dict) or not isinstance(file.get("mime"), str)
                or file["mime"] not in FILE_TYPES):
            raise RequestError("Документ должен быть в PDF, PNG или JPEG.")
        name = field(file, "name", "Имя файла", 160)
        mime = file["mime"]
        try:
            content = base64.b64decode(file.get("content", ""), validate=True)
        except (ValueError, TypeError, binascii.Error):
            raise RequestError("Документ повреждён.") from None
        signatures = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n",
                      "image/jpeg": b"\xff\xd8\xff"}
        if not content.startswith(signatures[mime]) or len(content) > MAX_FILE:
            raise RequestError("Проверьте формат документа. Максимум 2 МБ на файл.")
        output[kind] = (name, mime, content)
    return output


def save_documents(db, app_id, files):
    db.executemany(
        """INSERT INTO documents VALUES (?,?,?,?,?)
           ON CONFLICT(application_id,kind) DO UPDATE SET
           name=excluded.name,mime=excluded.mime,data=excluded.data""",
        [(app_id, kind, *file) for kind, file in files.items()],
    )


def transition(db, app, actor, status, comment, *, at=None):
    app_id = app["id"]
    number = db.execute(
        "SELECT coalesce(max(number),0)+1 FROM events WHERE application_id=?", (app_id,)
    ).fetchone()[0]
    db.execute("UPDATE applications SET status=? WHERE id=?", (status, app_id))
    db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
               (app_id, number, app["status"] if number > 1 else None,
                status, actor, (at or now()).isoformat(), comment))


def get_application(db, app_id, user):
    app = db.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    if not app or (user["role"] == "applicant" and app["applicant_id"] != user["id"]):
        raise RequestError("Заявка не найдена.", HTTPStatus.NOT_FOUND)
    return app


def free_slots(db):
    return [dict(row) for row in db.execute(
        """SELECT slots.*, divisions.name, divisions.address FROM slots
           JOIN divisions ON divisions.id=slots.division_id
           WHERE slots.available=1 AND slots.starts>? AND NOT EXISTS
           (SELECT 1 FROM applications WHERE slot_id=slots.id)
           ORDER BY slots.starts, slots.id""", (now().isoformat(),)
    )]


def select_slot(db, data):
    slot_id = integer(data, "slot", "Время визита")
    slot = next((row for row in free_slots(db) if row["id"] == slot_id), None)
    if not slot:
        raise RequestError("Слот уже недоступен. Выберите другое время.", HTTPStatus.CONFLICT)
    return slot


def appointment(db, app):
    return db.execute(
        """SELECT slots.starts, slots.ends, divisions.name FROM slots JOIN divisions
           ON divisions.id=slots.division_id WHERE slots.id=?""", (app["slot_id"],)
    ).fetchone()


def validate_procedure(db, app, procedure, current):
    slot = appointment(db, app)
    start = datetime.fromisoformat(slot["starts"])
    end = datetime.fromisoformat(slot["ends"])
    events = dict(db.execute(
        """SELECT status, min(time) FROM events WHERE application_id=?
           AND status IN ('submitted','visit') GROUP BY status""", (app["id"],)
    ).fetchall())
    if "visit" not in events or "submitted" not in events:
        raise RequestError("В истории отсутствует подача заявления или допуск.")
    submitted = datetime.fromisoformat(events["submitted"])
    admitted = datetime.fromisoformat(events["visit"])
    if not submitted <= admitted < start:
        raise RequestError("Время допуска не согласуется с подачей и началом визита.")
    if current < start:
        raise RequestError("Назначенное время визита ещё не наступило.")
    earliest = max(date.fromisoformat(app["entered"]), submitted.date(), admitted.date(), start.date())
    if procedure < earliest or procedure > current.date() or procedure > (end - timedelta(seconds=1)).date():
        raise RequestError("Укажите фактическую дату в пределах назначенного визита, не позднее сегодняшнего дня.")


def requested_changes(db, app_id):
    return [row["kind"] for row in db.execute(
        """SELECT kind FROM findings WHERE accepted=0 AND review_id=(
               SELECT max(id) FROM reviews WHERE application_id=? AND decision='supplement'
           ) ORDER BY kind""", (app_id,)
    )]


def review_items(db, app_id):
    """Каждый приложенный документ входит в следующую проверку."""
    kinds = db.execute("SELECT kind FROM documents WHERE application_id=? ORDER BY kind", (app_id,))
    return (*REQUIRED_CHECKS, *(row["kind"] for row in kinds if row["kind"] not in REQUIRED_CHECKS))


def document_labels(db, app_id):
    return dict(db.execute(
        """SELECT kind,label FROM document_requests JOIN reviews ON reviews.id=review_id
           WHERE application_id=?""", (app_id,)
    ).fetchall())


def missing_document(db, app_id):
    """Только последняя доработка определяет, какой новый файл требуется."""
    return db.execute(
        """SELECT kind,label FROM document_requests WHERE review_id=(
               SELECT max(id) FROM reviews WHERE application_id=? AND decision='supplement'
           )""", (app_id,)
    ).fetchone()


def request_document(db, app_id, review_id, data, expected):
    kind = data.get("missing", "")
    if kind == "":
        return None
    if kind == "visa" and kind not in expected:
        label = "Виза"
    elif kind == "other":
        label = field(data, "documentName", "Название документа", 100)
        known = ["Паспорт", "Миграционная карта", "Виза", *document_labels(db, app_id).values()]
        if label.casefold() in {name.casefold() for name in known}:
            raise RequestError("Выберите визу в списке или укажите новый документ. Для замены измените оценку.")
        kind = f"extra_{review_id}"
    else:
        raise RequestError("Выберите отсутствующий документ.")
    db.execute("INSERT INTO document_requests VALUES (?,?,?)", (review_id, kind, label))
    return label


def application_view(db, app, role):
    app_id = app["id"]
    info = dict(app)
    info["appointment"] = dict(appointment(db, app))
    info["started"] = info["appointment"]["starts"] <= now().isoformat()
    info["documentLabels"] = document_labels(db, app_id)
    if app["status"] == "supplement":
        info["requested"] = requested_changes(db, app_id)
        missing = missing_document(db, app_id)
        info["missing"] = missing["kind"] if missing else None
    info["documents"] = [dict(row) for row in db.execute(
        "SELECT kind,name FROM documents WHERE application_id=? ORDER BY kind", (app_id,)
    )]
    info["history"] = [dict(row) for row in db.execute(
        "SELECT number,status,time,comment FROM events WHERE application_id=? ORDER BY number",
        (app_id,)
    )]
    review = db.execute(
        "SELECT id FROM reviews WHERE application_id=? AND closed IS NULL", (app_id,)
    ).fetchone()
    if role == "officer":
        info["review"] = dict(review) if review else None
        info["reviewItems"] = review_items(db, app_id)
        info["findings"] = dict(db.execute(
            "SELECT kind,accepted FROM findings WHERE review_id=?",
            (review["id"] if review else None,)
        ).fetchall())
    result = db.execute("SELECT * FROM results WHERE application_id=?", (app_id,)).fetchone()
    if result and (role == "officer" or (app["status"] == "done" and result["issued"])):
        try:
            recorded = next(event["time"] for event in info["history"] if event["status"] == "issuance")
            validate_procedure(db, app, date.fromisoformat(result["procedure_date"]),
                               min(now(), datetime.fromisoformat(recorded)))
            if result["issued"] and not recorded <= result["issued"] <= now().isoformat():
                raise RequestError("Проверьте время выдачи.")
        except (ValueError, StopIteration):
            info["invalidResult"] = True
        else:
            info["result"] = dict(result)
    return info


def applicant_action(db, user, action, data):
    if action == "preview":
        return {"deadline": questionnaire(data)[-1]}
    if action == "submit":
        values = questionnaire(data)
        files = files_from(data)
        if not {"passport", "migration"} <= files.keys():
            raise RequestError("Нужны сканы паспорта и миграционной карты.")
        if not db.execute("SELECT active FROM service WHERE id=1").fetchone()[0]:
            raise RequestError("Услуга сейчас недоступна.")
        slot = select_slot(db, data)
        slot_id = slot["id"]
        app_id = db.execute(
            """INSERT INTO applications
               (applicant_id, service_id, slot_id, goal, entered, days, previous,
                patent, deadline, status, visit_address)
               VALUES (?,1,?,?,?,?,?,?,?,'submitted',?)""",
            (user["id"], slot_id, *values, slot["address"])
        ).lastrowid
        db.execute("UPDATE slots SET available=0 WHERE id=?", (slot_id,))
        save_documents(db, app_id, files)
        app = get_application(db, app_id, user)
        transition(db, app, user["id"], "submitted", "Заявление подано")
        return {"id": app_id, "lateSlot": slot["starts"][:10] > values[-1]}
    if action == "reschedule":
        app = get_application(db, integer(data, "id", "Заявка"), user)
        old = appointment(db, app)
        if app["status"] not in ("submitted", "review") or old["starts"] > now().isoformat():
            raise RequestError("Перенос доступен только при истечении времени до допуска.", HTTPStatus.CONFLICT)
        slot = select_slot(db, data)
        db.execute("UPDATE applications SET slot_id=?,visit_address=? WHERE id=?",
                   (slot["id"], slot["address"], app["id"]))
        db.execute("UPDATE slots SET available=0 WHERE id=?", (slot["id"],))
        # Прошедший интервал остаётся закрытым для записи.
        comment = (f"Перенос с {old['starts'][:16].replace('T', ' ')} "
                   f"на {slot['starts'][:16].replace('T', ' ')}. {slot['name']}, {slot['address']}")
        transition(db, app, user["id"], app["status"], comment)
        return {"lateSlot": slot["starts"][:10] > app["deadline"]}
    if action == "supplement":
        app = get_application(db, integer(data, "id", "Заявка"), user)
        if app["status"] != "supplement":
            raise RequestError("Сейчас заявка не ожидает дополнений.")
        values = questionnaire(data)
        files = files_from(data, document_labels(db, app["id"]))
        missing = missing_document(db, app["id"])
        if missing and missing["kind"] not in files:
            raise RequestError(f"Приложите запрошенный документ «{missing['label']}».")
        remove_visa = data.get("removeVisa") is True
        if remove_visa and "visa" in files:
            raise RequestError("Выберите либо удаление визы, либо загрузку новой визы.")
        if remove_visa and "visa" not in review_items(db, app["id"]):
            raise RequestError("В заявке нет визы для удаления.")
        changed = set(files)
        if remove_visa:
            changed.add("visa")
        if values != tuple(app[k] for k in ("goal", "entered", "days", "previous", "patent", "deadline")):
            changed.add("form")
        if not changed:
            raise RequestError("Измените анкету или приложите исправленный документ.")
        if set(requested_changes(db, app["id"])) - changed:
            raise RequestError("Исправьте все отмеченные пункты. Визу можно заменить или убрать.")
        slot_date = db.execute("SELECT starts FROM slots WHERE id=?", (app["slot_id"],)).fetchone()[0][:10]
        db.execute(
            """UPDATE applications SET goal=?,entered=?,days=?,previous=?,patent=?,deadline=?
               WHERE id=?""", (*values, app["id"])
        )
        if remove_visa:
            db.execute("DELETE FROM documents WHERE application_id=? AND kind='visa'", (app["id"],))
        save_documents(db, app["id"], files)
        transition(db, app, user["id"], "review", "Исправления приняты на повторную проверку")
        return {"lateSlot": slot_date > values[-1]}
    raise RequestError("Действие недоступно.", HTTPStatus.FORBIDDEN)


def officer_action(db, user, action, data):
    app = get_application(db, integer(data, "id", "Заявка"), user)
    app_id, actor, status = app["id"], user["id"], app["status"]
    review = db.execute(
        "SELECT * FROM reviews WHERE application_id=? AND closed IS NULL", (app_id,)
    ).fetchone()

    if action == "start" and status in ("submitted", "review") and not review:
        db.execute("INSERT INTO reviews(application_id,officer_id,opened) VALUES (?,?,?)",
                   (app_id, actor, now().isoformat()))
        if status == "submitted":
            transition(db, app, actor, "review", "Сотрудник начал проверку")
        return {}
    if not review:
        raise RequestError("Сначала откройте проверку заявки.")
    if review["officer_id"] != actor:
        raise RequestError("Проверку ведёт другой сотрудник.", HTTPStatus.FORBIDDEN)
    review_id = review["id"]
    expected = set(review_items(db, app_id))
    if status == "review" and action == "findings":
        findings = data.get("findings")
        if not isinstance(findings, dict) or set(findings) != expected or any(
            type(value) is not bool for value in findings.values()
        ):
            raise RequestError("Оцените анкету и все приложенные документы.")
        db.executemany(
            """INSERT INTO findings VALUES (?,?,?)
               ON CONFLICT(review_id,kind) DO UPDATE SET accepted=excluded.accepted""",
            [(review_id, key, int(value)) for key, value in findings.items()]
        )
        return {}

    findings = dict(db.execute(
        "SELECT kind,accepted FROM findings WHERE review_id=?", (review_id,)
    ).fetchall())
    if status == "review" and action == "request":
        if set(findings) != expected:
            raise RequestError("Сначала сохраните оценки анкеты и всех документов.")
        comment = field(data, "comment", "Что нужно исправить", 800)
        label = request_document(db, app_id, review_id, data, expected)
        if label:
            comment = f"Приложите документ «{label}». {comment}"
        elif 0 not in findings.values():
            raise RequestError("Отметьте, что требует исправления, или укажите недостающий документ.")
        db.execute("UPDATE reviews SET closed=?,decision='supplement' WHERE id=?",
                   (now().isoformat(), review_id))
        transition(db, app, actor, "supplement", comment)
    elif status == "review" and action == "admit":
        if set(findings) != expected or not all(findings.values()):
            raise RequestError("Для допуска анкета и все приложенные документы должны соответствовать.")
        current = now()
        if appointment(db, app)["starts"] <= current.isoformat():
            raise RequestError("Время записи прошло. Заявителю нужно выбрать новое время в карточке заявки.",
                               HTTPStatus.CONFLICT)
        db.execute("UPDATE reviews SET decision='admitted' WHERE id=?", (review_id,))
        transition(db, app, actor, "visit", "Допущен к визиту", at=current)
    elif status == "visit" and action == "record":
        procedure = calendar_date(data.get("date"), "Дата прохождения")
        if review["decision"] != "admitted" or set(findings) != expected or not all(findings.values()):
            raise RequestError("Требуется положительная проверка и допуск к визиту.")
        validate_procedure(db, app, procedure, now())
        record = field(data, "record", "Номер записи", 80)
        late = procedure.isoformat() > app["deadline"]
        db.execute("INSERT INTO results VALUES (?,?,?,?,?,NULL)",
                   (app_id, actor, record, procedure.isoformat(), int(late)))
        comment = "Дактилоскопия и фотографирование пройдены"
        if late:
            db.execute("INSERT INTO deadline_warnings(review_id) VALUES (?)", (review_id,))
            comment += ". Срок прохождения превышен"
        transition(db, app, actor, "issuance", comment)
    elif status == "issuance" and action == "complete":
        result = db.execute("SELECT * FROM results WHERE application_id=?", (app_id,)).fetchone()
        if not result or result["issued"] or set(findings) != expected or not all(findings.values()):
            raise RequestError("Проверьте результат визита и обязательные пункты.")
        recorded = db.execute("SELECT time FROM events WHERE application_id=? AND status='issuance'",
                              (app_id,)).fetchone()
        if review["decision"] != "admitted" or not recorded or recorded["time"] > now().isoformat():
            raise RequestError("Проверьте допуск и время фиксации визита.")
        validate_procedure(db, app, date.fromisoformat(result["procedure_date"]),
                           datetime.fromisoformat(recorded["time"]))
        stamp = now().isoformat()
        db.execute("UPDATE results SET issued=? WHERE application_id=?", (stamp, app_id))
        db.execute("UPDATE reviews SET closed=? WHERE id=?", (stamp, review_id))
        transition(db, app, actor, "done", "Подтверждение выдано")
    else:
        raise RequestError("Действие недоступно на этом этапе.")
    return {}


def admin_action(db, action, data):
    if action == "division":
        name = field(data, "name", "Название")
        address = field(data, "address", "Адрес")
        if data.get("id") is not None:
            division_id = integer(data, "id", "Подразделение")
            if not db.execute("UPDATE divisions SET name=?,address=? WHERE id=?",
                              (name, address, division_id)).rowcount:
                raise RequestError("Подразделение не найдено.")
        else:
            db.execute("INSERT INTO divisions(name,address) VALUES (?,?)", (name, address))
    elif action == "service":
        if type(data.get("active")) is not bool:
            raise RequestError("Укажите доступность услуги.")
        db.execute("UPDATE service SET description=?,active=? WHERE id=1",
                   (field(data, "description", "Описание", 600), data["active"]))
    elif action == "slot":
        division = integer(data, "division", "Подразделение")
        try:
            start = datetime.strptime(data["starts"], "%Y-%m-%dT%H:%M")
            end = datetime.strptime(data["ends"], "%Y-%m-%dT%H:%M")
        except (KeyError, ValueError, TypeError):
            raise RequestError("Укажите начало и конец слота.") from None
        if start <= now():
            raise RequestError("Начало слота уже прошло. Укажите будущую дату и время по Екатеринбургу.")
        if end <= start:
            raise RequestError("Конец слота должен быть позже начала.")
        start, end = start.isoformat(), end.isoformat()
        if not db.execute("SELECT 1 FROM divisions WHERE id=?", (division,)).fetchone():
            raise RequestError("Подразделение не найдено.")
        if db.execute(
            "SELECT 1 FROM slots WHERE division_id=? AND starts<? AND ends>?",
            (division, end, start)
        ).fetchone():
            raise RequestError("В этом подразделении слоты пересекаются.")
        db.execute("INSERT INTO slots(division_id,starts,ends) VALUES (?,?,?)",
                   (division, start, end))
    else:
        raise RequestError("Действие недоступно.", HTTPStatus.FORBIDDEN)
    return {}


class Handler(BaseHTTPRequestHandler):
    def send_content(self, status, data, mime, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def json_response(self, result, status=200, cookie=None):
        self.send_content(status, json.dumps(result, ensure_ascii=False).encode(),
                          "application/json; charset=utf-8", cookie)

    def token(self):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        return cookies["session"].value if "session" in cookies else ""

    def authenticate(self, db):
        user = db.execute(
            """SELECT users.* FROM users JOIN sessions ON sessions.user_id=users.id
               WHERE token=? AND expires>?""", (self.token(), int(time.time()))
        ).fetchone()
        if not user:
            raise RequestError("Войдите в систему.", HTTPStatus.UNAUTHORIZED)
        return user

    def sign_in(self, db, action, data):
        if action in ("register", "login"):
            phone = re.sub(r"[\s()-]", "", field(data, "phone", "Телефон"))
            if not re.fullmatch(r"\+7\d{10}", phone) or data.get("code") != SMS_CODE:
                raise RequestError("Проверьте номер в формате +7 и учебный SMS-код.")
            user = db.execute("SELECT id FROM users WHERE phone=?", (phone,)).fetchone()
            if action == "register":
                if user:
                    raise RequestError("Номер уже зарегистрирован. Выберите вход.")
                user_id = db.execute("INSERT INTO users(role,phone) VALUES ('applicant',?)",
                                     (phone,)).lastrowid
            elif user:
                user_id = user["id"]
            else:
                raise RequestError("Сначала зарегистрируйтесь.")
        else:
            user = db.execute("SELECT * FROM users WHERE login=?",
                              (field(data, "login", "Логин"),)).fetchone()
            password = field(data, "password", "Пароль")
            if not user:
                raise RequestError("Неверный логин или пароль.")
            salt, hashed = user["password_hash"].split(":")
            if not hmac.compare_digest(hashed, digest(password, bytes.fromhex(salt))):
                raise RequestError("Неверный логин или пароль.")
            user_id = user["id"]
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires<=? OR token=?",
                   (int(time.time()), self.token()))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (token, user_id, int(time.time()) + 28800))
        return f"session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800"

    def get_data(self, db, path, user):
        role = user["role"]
        if path == "/api/state":
            service = dict(db.execute("SELECT * FROM service WHERE id=1").fetchone())
            if role == "admin":
                return {"role": role, "service": service,
                        "divisions": [dict(row) for row in db.execute("SELECT * FROM divisions ORDER BY id")],
                        "slots": [dict(row) for row in db.execute(
                            """SELECT slots.*, divisions.name, EXISTS (
                               SELECT 1 FROM applications WHERE slot_id=slots.id
                               ) AS booked FROM slots JOIN divisions ON divisions.id=slots.division_id
                               ORDER BY slots.starts"""
                        )],
                        "counts": dict(db.execute(
                            "SELECT status,count(*) FROM applications GROUP BY status"
                        ).fetchall())}
            if role == "applicant":
                apps = db.execute("SELECT * FROM applications WHERE applicant_id=? ORDER BY id DESC",
                                  (user["id"],))
            else:
                apps = db.execute("SELECT * FROM applications ORDER BY id DESC")
            return {"role": role, "service": service,
                    "slots": free_slots(db) if role == "applicant" else [],
                    "applications": [application_view(db, row, role) for row in apps]}
        match = re.fullmatch(r"/api/file/(\d+)/(passport|migration|visa|extra_[0-9]+)", path)
        if match and role != "admin":
            app_id, kind = match.groups()
            get_application(db, int(app_id), user)
            file = db.execute("SELECT mime,data FROM documents WHERE application_id=? AND kind=?",
                              (app_id, kind)).fetchone()
            if file:
                return file
        raise RequestError("Страница не найдена.", HTTPStatus.NOT_FOUND)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/", "/app.js", "/style.css"):
            name, mime = {
                "/": ("index.html", "text/html"),
                "/app.js": ("app.js", "text/javascript"),
                "/style.css": ("style.css", "text/css")
            }[path]
            self.send_content(200, (ROOT / name).read_bytes(), mime + "; charset=utf-8")
            return
        try:
            with connect(self.server.database) as db:
                db.execute("BEGIN")
                result = self.get_data(db, path, self.authenticate(db))
            if isinstance(result, sqlite3.Row):
                self.send_content(200, result["data"], result["mime"])
            else:
                self.json_response(result)
        except RequestError as error:
            self.json_response({"error": str(error)}, error.status)
        finally:
            if "db" in locals():
                db.close()

    def do_POST(self):
        try:
            if self.headers.get("Content-Type") != "application/json":
                raise RequestError("Ожидаются данные формы.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 24 * 1024 * 1024:
                raise RequestError("Слишком большой или пустой запрос.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise RequestError("Ожидаются данные формы.")
            action = urlsplit(self.path).path.removeprefix("/api/")
            cookie = None
            result = {}
            with connect(self.server.database) as db:
                db.execute("BEGIN IMMEDIATE")
                if action in ("register", "login", "staff"):
                    cookie = self.sign_in(db, action, data)
                elif action == "logout":
                    db.execute("DELETE FROM sessions WHERE token=?", (self.token(),))
                    cookie = "session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
                else:
                    user = self.authenticate(db)
                    if user["role"] == "admin":
                        result = admin_action(db, action, data)
                    elif user["role"] == "officer":
                        result = officer_action(db, user, action, data)
                    else:
                        result = applicant_action(db, user, action, data)
            self.json_response(result, cookie=cookie)
        except RequestError as error:
            self.json_response({"error": str(error)}, error.status)
        except (ValueError, UnicodeError):
            self.json_response({"error": "Проверьте данные формы."}, 400)
        except sqlite3.IntegrityError:
            self.json_response({"error": "Данные уже изменились. Обновите страницу."}, 409)
        except sqlite3.OperationalError:
            self.json_response({"error": "Сохранение недоступно. Проверьте заявку перед повторной отправкой."}, 503)
        finally:
            if "db" in locals():
                db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "data.sqlite3")
    args = parser.parse_args()
    initialize(args.db)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.database = args.db
        print(f"Откройте http://127.0.0.1:{args.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

