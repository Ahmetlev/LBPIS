"use strict";

function serviceForm(service = {}) {
  const id = service.id ? ' data-id="' + service.id + '"' : "";
  return '<form data-form="service"' + id + '>' +
    '<label>Код услуги<input name="code" required maxlength="40" value="' + esc(service.code) + '"></label>' +
    '<label>Название услуги<input name="title" required maxlength="200" value="' + esc(service.title) + '"></label>' +
    '<label>Описание<textarea name="description" maxlength="600" required>' + esc(service.description) + '</textarea></label>' +
    '<label><input type="checkbox" name="active"' + (service.active ? " checked" : "") + '> Услуга активна</label>' +
    '<button>' + (service.id ? "Сохранить услугу" : "Добавить услугу") + '</button></form>';
}

function saveService(form, data) {
  return request("service", {...data, active:form.elements.active.checked});
}
