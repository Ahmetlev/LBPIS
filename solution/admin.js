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

function renderAdmin() {
  const divisionFields = division => '<label>Название<input name="name" value="' + esc(division.name) +
    '" required maxlength="200"></label><label>Адрес<input name="address" value="' + esc(division.address) +
    '" required maxlength="200"></label><label>Телефон подразделения<input type="tel" name="phone" value="' +
    esc(division.phone) + '" required maxlength="32"></label><label>График работы<input name="work_hours" value="' +
    esc(division.work_hours) + '" placeholder="Пн–Пт 09:00–18:00" required maxlength="200"></label>';
  app.innerHTML = '<h1>Управление услугой</h1><div class="grid"><section class="card"><h2>Услуги</h2>' +
    state.services.map(service => '<details><summary>' + esc(service.code + " · " + service.title) +
      (service.active ? "" : " (отключена)") + '</summary>' + serviceForm(service) + '</details>').join("") +
    '<details><summary>Новая услуга раздела 2</summary>' + serviceForm() + '</details></section>' +
    '<section class="card"><h2>Подразделения</h2><form data-form="division">' + divisionFields({}) + '<button>Добавить подразделение</button></form>' +
    state.divisions.map(d => '<details><summary>' + esc(d.name) + '</summary><form data-form="division" data-id="' + d.id +
    '">' + divisionFields(d) + '<button>Сохранить подразделение</button></form></details>').join("") + '</section>' +
    '<section class="card"><h2>Слоты приёма</h2><form data-form="slot"><label>Подразделение<select name="division" required>' +
    '<option value="">Выберите подразделение</option>' + state.divisions.map(d => option(d.id,d.name)).join("") +
    '</select></label>' + dateField("starts", "Начало", "", true) +
    dateField("ends", "Конец", "", true) + '<button>Добавить слот</button></form>' +
    (state.slots.length ? '<ul>' + state.slots.map(s => '<li>' + stamp(s.starts) + ' · ' + esc(s.name) +
    (s.booked ? ' · занято' : '') + '</li>').join("") + '</ul>' : "") + '</section></div>' +
    '<section class="card"><h2>Статистика</h2><p>Всего подано: ' +
    Object.values(state.counts).reduce((sum, count) => sum + count, 0) + ' · Завершено: ' + (state.counts.done || 0) + '</p></section>';
}
