"use strict";

function divisionForm(division = {}) {
  const id = division.id ? ' data-id="' + division.id + '"' : "";
  return '<form data-form="division"' + id + '>' +
    '<label>Название<input name="name" value="' + esc(division.name) +
    '" required maxlength="200"></label><label>Адрес<input name="address" value="' + esc(division.address) +
    '" required maxlength="200"></label><label>Телефон подразделения<input type="tel" name="phone" value="' +
    esc(division.phone) + '" required maxlength="32"></label><label>График работы<input name="work_hours" value="' +
    esc(division.work_hours) + '" placeholder="Пн–Пт 09:00–18:00" required maxlength="200"></label>' +
    '<button>' + (division.id ? "Сохранить подразделение" : "Добавить подразделение") + '</button></form>';
}
