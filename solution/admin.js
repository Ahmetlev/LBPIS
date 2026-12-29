"use strict";

function renderAdmin() {
  app.innerHTML = '<h1>Управление услугой</h1><div class="grid"><section class="card"><h2>Услуги</h2>' +
    state.services.map(service => '<details><summary>' + esc(service.code + " · " + service.title) +
      (service.active ? "" : " (отключена)") + '</summary>' + serviceForm(service) + '</details>').join("") +
    '<details><summary>Новая услуга раздела 2</summary>' + serviceForm() + '</details></section>' +
    '<section class="card"><h2>Подразделения</h2>' + divisionForm() +
    state.divisions.map(d => '<details><summary>' + esc(d.name) + '</summary>' + divisionForm(d) +
      '</details>').join("") + '</section>' +
    '<section class="card"><h2>Слоты приёма</h2>' + slotForm() +
    (state.slots.length ? '<ul>' + state.slots.map(s => '<li>' + stamp(s.starts) + ' · ' + esc(s.name) +
    (s.booked ? ' · занято' : '') + '</li>').join("") + '</ul>' : "") + '</section></div>' +
    '<section class="card"><h2>Статистика</h2><p>Всего подано: ' +
    Object.values(state.counts).reduce((sum, count) => sum + count, 0) + ' · Завершено: ' + (state.counts.done || 0) + '</p></section>';
}
