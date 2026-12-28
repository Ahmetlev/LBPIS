"use strict";

function renderList(list) {
  return list.length ? list.map(item => '<section class="card"><div class="row"><h3>Заявка №' + item.id +
    '</h3><span class="badge">' + statuses[item.status] + '</span></div>' +
    '<button class="secondary" data-action="open" data-id="' + item.id + '">' + (selectedId === item.id ? "Свернуть" : "Открыть заявку") +
    '</button>' + (selectedId === item.id ? details(item) : "") + '</section>').join("") : '<p class="muted">Заявок пока нет.</p>';
}
function details(item) {
  const review = [...item.history].reverse().find(event => event.status === "supplement");
  let extra = "";
  if (state.role === "applicant" && item.status === "supplement") {
    extra += '<p class="notice">Что исправить: ' + esc(review?.comment) + '</p>' +
      (item.requested.length ? '<p>Исправить: ' + item.requested.map(kind => documentLabel(item, kind)).join(", ") + '.</p>' : '') +
      '<form data-form="supplement" data-id="' + item.id +
      '">' + questionnaire(item) + '<button>Отправить исправления</button></form>';
  }
  if (item.started && ["submitted", "review", "supplement"].includes(item.status)) {
    extra += '<p class="notice">Время записи прошло. До допуска заявителю нужно выбрать новое время.</p>';
    if (item.transferSlots) {
      extra += '<form data-form="reschedule" data-id="' + item.id + '"><label>Новое время визита<select name="slot" required>' +
        slotOptions(item.transferSlots) + '</select></label><div class="row">' + slotButtons("Перенести визит", item.transferSlots) + '</div></form>';
    } else if (item.status === "supplement") {
      extra += '<p>Выбор времени откроется после отправки исправлений.</p>';
    }
    if (item.status !== "supplement") extra += '<button class="secondary" data-action="refresh">Обновить список</button>';
  }
  if (item.status === "visit") {
    extra += item.started
      ? '<p class="notice">Время записи наступило. Сотрудник отмечает прохождение после обеих процедур.</p>'
      : '<p class="success">Допущен к визиту. Приходите в назначенное время.</p>';
  }
  if (item.invalidResult) extra += '<p class="notice">Даты в прежней записи противоречат истории визита. Подтверждение недоступно.</p>';
  if (item.status === "issuance" && state.role === "applicant") extra += '<p class="notice">Процедура отмечена. Подтверждение готовится.</p>';
  if (item.result) {
    const result = item.result;
    extra += '<section class="card"><h3>' + (result.issued ? "Подтверждение прохождения" : "Сохранённый результат визита") +
      '</h3><p>' + esc(result.confirmation) + '</p><p>Место: ' + esc(item.visit_address) + '.</p>' +
      (result.issued ? '<p>Дата выдачи: ' + stamp(result.issued) + '.</p>' : "") +
      (result.late ? '<p class="notice">Срок прохождения превышен.</p>' : "") + '</section>';
  }
  const docs = item.documents.map(doc => '<li>' + documentLabel(item, doc.kind) + ' — <a target="_blank" rel="noopener" href="/api/file/' +
    item.id + '/' + doc.kind + '">' + esc(doc.name) + '</a>' + (doc.attached_at ? ' · ' + stamp(doc.attached_at) : '') + '</li>').join("");
  const history = item.history.map(event => '<li><strong>' + statuses[event.status] + '</strong> — ' + stamp(event.time) +
    '. ' + esc(event.comment) + '</li>').join("");
  const slotWarning = item.status !== "done" && item.lateSlot
    ? '<p class="notice">Назначенное время визита позже крайнего срока прохождения.</p>' : "";
  return '<p>' + esc(item.appointment.title) + '</p><p>Визит: ' + stamp(item.appointment.starts) + ' — ' + stamp(item.appointment.ends) + ' · ' + esc(item.appointment.name) + ', ' +
    esc(item.visit_address) + '</p><p>' + esc(item.appointment.phone) + ' · ' + esc(item.appointment.work_hours) + '</p><p>Крайний срок прохождения: <strong>' + displayDate(item.deadline) + '</strong></p>' + slotWarning +
    '<details><summary>Анкета и вложения</summary><p>Цель: ' + (item.goal === "work" ? "работа" : "другая") +
    '. Въезд: ' + displayDate(item.entered) + '. Пребывание: ' + item.days + ' дн. Прошлая процедура в РФ: ' +
    (item.previous ? "да" : "нет") + '. Дата обращения за патентом: ' + (displayDate(item.patent) || "не указана") +
    '.</p><ul>' + docs + '</ul></details><details><summary>История статусов</summary><ol>' + history +
    '</ol></details>' + reviewHistory(item) + extra + (state.role === "officer" ? officerControls(item) : "");
}

function reviewHistory(item) {
  const labels = {compliant:"Соответствует", correction:"Требует исправления", warning:"Предупреждение"};
  return item.reviewHistory.map(review => {
    const entries = review.findings.map(f => '<li>' + documentLabel(item, f.kind) + ' — ' +
      labels[f.assessment] + (f.comment ? '. ' + esc(f.comment) : '') + '</li>').join("");
    return '<details' + (item.status === "supplement" ? ' open' : '') + '><summary>Проверка №' +
      review.id + ' от ' + stamp(review.opened) + '</summary><ul>' + entries + '</ul></details>';
  }).join("");
}
