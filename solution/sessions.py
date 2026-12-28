"""Вход и проверка прав. Учебный SMS-код не отправляется оператору связи."""
import hmac
import re
import secrets
import time

from common import RequestError, digest, field
from domain import UserRole


class SessionService:
    codeTtlSeconds = 300
    sessionSeconds = 8 * 60 * 60
    demoCode = "123456"

    def __init__(self, users):
        self.users = users

    @staticmethod
    def phone(data):
        phone = re.sub(r"[\s()-]", "", field(data, "phone", "Телефон"))
        if not re.fullmatch(r"\+7[0-9]{10}", phone):
            raise RequestError("Проверьте номер в формате +79990000001.")
        return phone

    def requestSmsCode(self, data):
        self.users.saveCode(self.phone(data), int(time.time()) + self.codeTtlSeconds)
        return {"code": self.demoCode, "ttl": self.codeTtlSeconds}

    def verifySmsCode(self, data, register):
        phone = self.phone(data)
        if data.get("code") != self.demoCode or not self.users.consumeCode(phone, int(time.time())):
            raise RequestError("Запросите учебный код и проверьте его значение.")
        user = self.users.lookup("WHERE phone=?", phone)
        if register:
            if user:
                raise RequestError("Номер уже зарегистрирован. Выберите вход.")
            return self.users.register(phone, field(data, "fullName", "ФИО", 150))
        if not user:
            raise RequestError("Сначала зарегистрируйтесь.")
        return user.id

    def loginStaff(self, data):
        user = self.users.lookup("WHERE login=?", field(data, "login", "Логин"))
        password = field(data, "password", "Пароль")
        if user and user.isStaff():
            salt, hashed = user.passwordHash.split(":")
            if hmac.compare_digest(hashed, digest(password, bytes.fromhex(salt))):
                return user.id
        raise RequestError("Неверный логин или пароль.")

    def signIn(self, previous, action, data):
        user_id = (self.loginStaff(data) if action == "staff"
                   else self.verifySmsCode(data, action == "register"))
        self.logout(previous)
        token = secrets.token_urlsafe(32)
        self.users.saveSession(token, user_id, int(time.time()) + self.sessionSeconds)
        return token

    def logout(self, token):
        self.users.logout(token, int(time.time()))

    def authenticate(self, token, role=None):
        user = self.users.findSession(token, int(time.time()))
        if not user:
            raise RequestError("Войдите в систему.", 401)
        if role and user.role != role:
            raise RequestError("Действие недоступно для этой роли.", 403)
        return user

    def requireApplicant(self, token):
        return self.authenticate(token, UserRole.APPLICANT).id

    def requireOfficer(self, token):
        return self.authenticate(token, UserRole.OFFICER).id

    def requireAdmin(self, token):
        return self.authenticate(token, UserRole.ADMIN).id
