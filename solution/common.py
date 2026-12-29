"""Общие типы ошибок, разбор значений и часы Екатеринбурга."""
import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from http import HTTPStatus
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL_ZONE = timezone(timedelta(hours=5))


class RequestError(ValueError):
    def __init__(self, message, status=HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


class SubmissionFailure(RequestError):
    def __init__(self, outcome):
        self.outcome = outcome
        message = ("Заявка не создана. Повторите попытку позже." if outcome == "rolledBack" else
                   "Подтверждение не получено. Проверьте список заявок перед повторной отправкой.")
        super().__init__(message, HTTPStatus.SERVICE_UNAVAILABLE)


def now():
    return datetime.now(LOCAL_ZONE).replace(microsecond=0, tzinfo=None)


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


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
