"""Справочники и общее расписание приёма для раздела 2."""
import re
from dataclasses import asdict
from datetime import datetime

from common import RequestError, field, integer, now
from domain import Division, DivisionAvailability, Service, Slot


class CatalogService:
    def __init__(self, repository, policy):
        self.repository = repository
        self.policy = policy

    def getAvailableServices(self):
        return self.repository.findActiveServices()

    def getAvailableDivisionsAndSlots(self, serviceId, *, transfer=False):
        if not transfer and not any(s.id == serviceId for s in self.getAvailableServices()):
            raise RequestError("Услуга сейчас недоступна для новых заявлений.")
        return [DivisionAvailability(d, self.repository.findFreeSlots(d.id))
                for d in self.repository.findAllDivisions()]

    def options(self, serviceId, deadline=None, *, transfer=False):
        options = []
        for group in self.getAvailableDivisionsAndSlots(serviceId, transfer=transfer):
            division = group.division
            for slot in group.freeSlots:
                options.append(dict(**asdict(slot), name=division.name, address=division.address,
                                    phone=division.phone, work_hours=division.work_hours,
                                    lateSlot=self.policy.isSlotAfterDeadline(slot.slotDate, deadline)
                                    if deadline else None))
        return sorted(options, key=lambda s: (s["starts"], s["id"]))

    def saveService(self, dto):
        if type(dto.get("active")) is not bool:
            raise RequestError("Укажите доступность услуги.")
        service_id = integer(dto, "id", "Услуга") if "id" in dto else None
        service = Service(service_id, field(dto, "code", "Код услуги", 40).upper(),
                          field(dto, "title", "Название услуги"),
                          field(dto, "description", "Описание", 600), False)
        if dto["active"]:
            service.activate()
        else:
            service.deactivate()
        return self.repository.saveService(service)

    def saveDivision(self, dto):
        division_id = integer(dto, "id", "Подразделение") if "id" in dto else None
        phone = field(dto, "phone", "Телефон подразделения", 32)
        if not re.fullmatch(r"\+?[0-9 ()-]+", phone) or not 5 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise RequestError("Проверьте телефон подразделения.")
        division = Division(division_id, field(dto, "name", "Название"), field(dto, "address", "Адрес"), phone)
        division.updateSchedule(field(dto, "work_hours", "График работы"))
        return self.repository.saveDivision(division)

    def generateSlots(self, divisionId, records):
        if not isinstance(records, list) or not 1 <= len(records) <= 100:
            raise RequestError("Укажите от 1 до 100 интервалов.")
        slots = []
        for dto in records:
            try:
                start = datetime.strptime(dto["starts"], "%Y-%m-%dT%H:%M")
                end = datetime.strptime(dto["ends"], "%Y-%m-%dT%H:%M")
            except (KeyError, ValueError, TypeError):
                raise RequestError("Укажите начало и конец слота.") from None
            if start <= now():
                raise RequestError("Начало слота уже прошло. Укажите будущее время по Екатеринбургу.")
            if end <= start:
                raise RequestError("Конец слота должен быть позже начала.")
            slots.append(Slot(None, divisionId, start.isoformat(), end.isoformat()))
        return self.repository.saveSlots(slots)

    def administration(self):
        return {"services": self.repository.findActiveServices(include_inactive=True),
                "divisions": self.repository.findAllDivisions(), "slots": self.repository.allSlots()}
