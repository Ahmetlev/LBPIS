"use strict";

const app = document.querySelector("#app");
const message = document.querySelector("#message");
const statuses = {
  submitted:"Подана", review:"На проверке", supplement:"Требует дополнения",
  visit:"Ожидает визита", issuance:"Ожидает выдачи", done:"Завершена"
};
const roles = {applicant:"Заявитель", officer:"Сотрудник", admin:"Администратор"};
const kinds = {form:"Анкета", passport:"Паспорт", migration:"Миграционная карта", visa:"Виза"};
let state;
let selectedId;
let archive = false;
let busy = false;

function escapeHtml(value) {
  const chars = {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"};
  return String(value ?? "").replace(/[&<>"']/g, char => chars[char]);
}
const esc = escapeHtml;
function documentLabel(item, kind) {
  return esc(kinds[kind] || item.documentLabels[kind]);
}
function displayDate(value) {
  return value ? value.slice(0, 10).split("-").reverse().join(".") : "";
}
function stamp(value) { return esc(displayDate(value) + " " + value.slice(11, 16)); }
function isoDate(value, label) {
  const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(value.trim());
  if (!match) throw new Error("Укажите «" + label + "» в формате ДД.ММ.ГГГГ.");
  return [match[3], match[2], match[1]].join("-");
}
function isoTime(value, label) {
  const [day, time, extra] = value.trim().split(/\s+/);
  if (!time || extra || !/^\d{2}:\d{2}$/.test(time)) {
    throw new Error("Укажите «" + label + "» в формате ДД.ММ.ГГГГ ЧЧ:ММ.");
  }
  return isoDate(day, label) + "T" + time;
}
function updatePatent(form) {
  const work = form.elements.goal.value === "work";
  const toggle = form.elements.appliesForPatent;
  if (!work) {
    toggle.checked = false;
    form.elements.patent.value = "";
  }
  form.querySelector("[data-patent]").hidden = !work;
  form.querySelector("[data-patent-date]").hidden = !work || !toggle.checked;
  form.elements.patent.disabled = !work || !toggle.checked;
  form.elements.patent.required = work && toggle.checked;
  const picker = form.querySelector("[data-patent-date] [data-date-picker]");
  picker.disabled = !work || !toggle.checked;
  if (!work) picker.value = "";
}
function notify(text, type = "success") {
  message.className = text ? type : "";
  message.textContent = text;
}
async function request(action, payload) {
  const response = await fetch("/api/" + action, payload === undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error);
    error.status = response.status;
    throw error;
  }
  return result;
}
async function refresh() {
  try {
    state = await request("state");
  } catch (error) {
    if (error.status !== 401) throw error;
    state = null;
  }
  render();
}
function render() {
  document.querySelector("#account").innerHTML = state
    ? '<div class="row"><span>' + roles[state.role] + '</span><button class="secondary" data-action="logout">Выйти</button></div>' : "";
  if (!state) return renderLogin();
  if (state.role === "admin") return renderAdmin();
  if (state.role === "officer") return renderOfficer();
  renderApplicant();
}
function renderLogin() {
  app.innerHTML = '<h1>Дактилоскопия и фотографирование</h1><p class="muted">Запись на очную процедуру и подтверждение её прохождения</p>' +
    '<div class="grid"><section class="card"><h2>Заявитель</h2><form data-form="applicant-login">' +
    '<label>Телефон<input name="phone" type="tel" placeholder="+79990000001" required></label>' +
    '<label>Учебный SMS-код<input name="code" inputmode="numeric" maxlength="6" required></label><p class="muted">Код для демонстрации — 123456</p>' +
    '<div class="row"><button value="login">Войти</button><button class="secondary" value="register">Зарегистрироваться</button></div></form></section>' +
    '<section class="card"><h2>Служебный вход</h2><form data-form="staff"><label>Логин<input name="login" required></label>' +
    '<label>Пароль<input name="password" type="password" required></label><button>Войти</button></form></section></div>';
}
function option(value, text, selected) {
  return '<option value="' + esc(value) + '"' + (selected ? " selected" : "") + ">" + esc(text) + "</option>";
}
function dateField(name, label, value = "", withTime = false, enabled = true) {
  const hint = withTime ? "ДД.ММ.ГГГГ ЧЧ:ММ" : "ДД.ММ.ГГГГ";
  const formatted = value ? displayDate(value) + (withTime ? " " + value.slice(11, 16) : "") : "";
  return '<div class="date-field" data-date-field><label>' + esc(label) +
    '<input name="' + name + '" data-date-typed inputmode="numeric" placeholder="' + hint +
    '" value="' + esc(formatted) + '"' + (enabled ? " required" : " disabled") +
    '></label><div class="date-calendar"><span aria-hidden="true">▦</span>' +
    '<input data-date-picker type="' + (withTime ? "datetime-local" : "date") +
    '" aria-label="Календарь: ' + esc(label) + '"' + (enabled ? "" : " disabled") +
    '></div></div>';
}
function formatDateInput(field) {
  const withTime = field.closest("[data-date-field]").querySelector("[data-date-picker]").type === "datetime-local";
  const before = field.value.slice(0, field.selectionStart).replace(/\D/g, "").length;
  const digits = field.value.replace(/\D/g, "").slice(0, withTime ? 12 : 8);
  const lengths = withTime ? [2, 2, 4, 2, 2] : [2, 2, 4];
  const separators = [".", ".", " ", ":"];
  let offset = 0;
  let formatted = "";
  for (const [index, length] of lengths.entries()) {
    const part = digits.slice(offset, offset + length);
    if (!part) break;
    formatted += (index ? separators[index - 1] : "") + part;
    offset += length;
  }
  if (field.value === formatted) return;
  field.value = formatted;
  let caret = 0;
  let consumed = 0;
  while (caret < formatted.length && consumed < before) {
    if (/\d/.test(formatted[caret])) consumed++;
    caret++;
  }
  field.setSelectionRange(caret, caret);
}
function questionnaire(item = {}) {
  const docs = (item.documents || []).map(doc => doc.kind);
  const fields = '<div class="grid"><label>Цель въезда<select name="goal">' +
    option("work","Работа",item.goal === "work") + option("other","Другая цель",item.goal === "other") +
    '</select></label>' + dateField("entered", "Дата въезда", item.entered) +
    '<label>Планируемое пребывание, дней<input type="number" min="1" max="36500" name="days" value="' +
    esc(item.days || "") + '" required></label></div>' +
    '<label><input type="checkbox" name="previous"' + (item.previous ? " checked" : "") +
    '> Ранее прошёл дактилоскопию и фотографирование на территории РФ</label>' +
    '<div data-patent' + (item.goal === "other" ? " hidden" : "") + '><label><input type="checkbox" name="appliesForPatent"' + (item.patent ? " checked" : "") +
    '> Обращаюсь за патентом</label><div data-patent-date' + (item.patent ? "" : " hidden") + '>' +
    dateField("patent", "Дата обращения за патентом", item.patent, false, Boolean(item.patent)) +
    '</div></div>';
  const extra = Object.keys(item.documentLabels || {}).filter(kind => kind.startsWith("extra_"));
  return fields + '<div class="grid">' + ["passport","migration","visa", ...extra].map(kind =>
    '<label>' + documentLabel(item, kind) + (kind === item.missing ? ' (запрошено, обязательно)' :
      docs.includes(kind) ? ' (заменить при необходимости)' : kind === "visa" ? ' (если есть)' : "") +
    '<input type="file" name="' + kind + '" accept=".pdf,.png,.jpg,.jpeg"' +
    ((!item.id && kind !== "visa") || kind === item.missing ? " required" : "") + '></label>'
  ).join("") + '</div>' + (docs.includes("visa")
    ? '<label><input type="checkbox" name="removeVisa"> Убрать необязательное вложение «Виза»</label>' : '') +
    '<p class="muted">Для демонстрации используйте вымышленные файлы. PDF, PNG или JPEG до 2 МБ.</p>';
}
function slotOptions(deadline) {
  return '<option value="">Выберите время</option>' + state.slots.map(slot => {
    const warning = deadline && slot.starts.slice(0, 10) > deadline ? " · позже срока" : "";
    return option(slot.id, slot.name + " · " + slot.address + " · " + stamp(slot.starts) + warning);
  }).join("");
}
function slotButtons(text) {
  return '<button type="button" class="secondary" data-action="slots">Обновить время</button>' +
    '<button type="submit"' + (state.slots.length ? '' : ' hidden') + '>' + text + '</button>' +
    '<p class="notice" data-no-slots' + (state.slots.length ? ' hidden' : '') +
    '>Свободных слотов пока нет. Обновите время после добавления новых слотов.</p>';
}
async function refreshSlots() {
  const latest = await request("state");
  if (latest.role !== "applicant") return refresh();
  state.slots = latest.slots;
  for (const select of app.querySelectorAll('select[name="slot"]')) {
    const form = select.form;
    const previous = select.value;
    const item = state.applications.find(row => row.id === Number(form.dataset.id));
    select.innerHTML = slotOptions(item?.deadline);
    if (state.slots.some(slot => String(slot.id) === previous)) select.value = previous;
    form.querySelector('[type="submit"]').hidden = !state.slots.length;
    form.querySelector('[data-no-slots]').hidden = Boolean(state.slots.length);
    if (select.value !== previous) select.dispatchEvent(new Event("input", {bubbles:true}));
  }
}
function renderApplicant() {
  const newApplication = state.service.active
    ? '<details class="card" id="new"><summary>Подать заявление</summary><p>' + esc(state.service.description) +
      '</p><form data-form="submit">' + questionnaire() + '<label>Подразделение и время<select name="slot" required>' +
      slotOptions() +
      '</select></label><p class="muted">По п. 2.1 выберите подразделение МВД по месту нахождения либо ФГУП «ПВС» МВД России.</p>' +
      '<div class="row"><button type="button" class="secondary" data-action="preview">Проверить срок</button>' +
      slotButtons("Подать заявление") + '</div><div data-preview aria-live="polite"></div></form></details>'
    : '<p class="notice">Услуга сейчас недоступна для новых заявлений.</p>';
  const list = state.applications.filter(item => archive ? item.status === "done" : item.status !== "done");
  app.innerHTML = '<h1>' + esc(state.service.title) + '</h1>' + newApplication +
    '<h2>Мои заявки</h2><div class="row"><button class="secondary" data-action="active" aria-pressed="' + !archive +
    '">Действующие</button><button class="secondary" data-action="archive" aria-pressed="' + archive +
    '">Ранее оказанные услуги</button></div>' + renderList(list);
}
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
    if (state.role === "applicant" && item.status !== "supplement") {
      extra += '<form data-form="reschedule" data-id="' + item.id + '"><label>Новое время визита<select name="slot" required>' +
        slotOptions(item.deadline) + '</select></label><div class="row">' + slotButtons("Перенести визит") + '</div></form>';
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
      '</h3><p>Дактилоскопия и фотографирование пройдены ' + displayDate(result.procedure_date) + '. Номер записи: ' +
      esc(result.record_number) + '.</p><p>Место: ' + esc(item.visit_address) + '.</p>' +
      (result.issued ? '<p>Дата выдачи: ' + stamp(result.issued) + '.</p>' : "") +
      (result.late ? '<p class="notice">Срок прохождения превышен.</p>' : "") + '</section>';
  }
  const docs = item.documents.map(doc => '<li>' + documentLabel(item, doc.kind) + ' — <a target="_blank" rel="noopener" href="/api/file/' +
    item.id + '/' + doc.kind + '">' + esc(doc.name) + '</a></li>').join("");
  const history = item.history.map(event => '<li><strong>' + statuses[event.status] + '</strong> — ' + stamp(event.time) +
    '. ' + esc(event.comment) + '</li>').join("");
  const slotWarning = item.status !== "done" && item.appointment.starts.slice(0, 10) > item.deadline
    ? '<p class="notice">Назначенное время визита позже крайнего срока прохождения.</p>' : "";
  return '<p>Визит: ' + stamp(item.appointment.starts) + ' — ' + stamp(item.appointment.ends) + ' · ' + esc(item.appointment.name) + ', ' +
    esc(item.visit_address) + '</p><p>Крайний срок прохождения: <strong>' + displayDate(item.deadline) + '</strong></p>' + slotWarning +
    '<details><summary>Анкета и вложения</summary><p>Цель: ' + (item.goal === "work" ? "работа" : "другая") +
    '. Въезд: ' + displayDate(item.entered) + '. Пребывание: ' + item.days + ' дн. Прошлая процедура в РФ: ' +
    (item.previous ? "да" : "нет") + '. Дата обращения за патентом: ' + (displayDate(item.patent) || "не указана") +
    '.</p><ul>' + docs + '</ul></details><details><summary>История статусов</summary><ol>' + history +
    '</ol></details>' + extra + (state.role === "officer" ? officerControls(item) : "");
}
function officerControls(item) {
  const id = item.id;
  if (["submitted","review"].includes(item.status) && !item.review) {
    return '<button data-action="start" data-id="' + id + '">Начать проверку</button>';
  }
  if (item.status === "review") {
    const accepted = item.reviewItems.every(kind => item.findings[kind] === 1);
    const rejected = item.reviewItems.some(kind => item.findings[kind] === 0);
    const checks = item.reviewItems.map(kind => '<label>' + documentLabel(item, kind) + '<select required name="' + kind +
      '">' + option("", "Выберите оценку", !(kind in item.findings)) +
      option("yes","Соответствует",item.findings[kind] === 1) + option("no","Требует исправления",item.findings[kind] === 0) +
      '</select></label>').join("");
    return '<form data-form="findings" data-id="' + id + '"><div class="grid">' + checks +
      '</div><button>Сохранить оценки</button></form>' +
      '<form data-form="request" data-id="' + id + '"><label>Недостающий документ<select name="missing"' +
      (accepted || rejected ? '' : ' disabled') + '>' + option("", "Не запрашивать") +
      (item.reviewItems.includes("visa") ? '' : option("visa", "Виза (если она есть у заявителя)")) +
      option("other", "Другой документ") + '</select></label>' +
      '<label hidden>Название документа<input name="documentName" maxlength="100" required disabled></label>' +
      '<label>Что исправить<textarea name="comment" maxlength="800" required></textarea></label>' +
      '<button class="secondary"' + (rejected ? '' : ' disabled') + '>Запросить исправления</button></form>' +
      (item.started ? '' : '<div class="row"><button data-action="admit" data-id="' +
      id + '"' + (accepted ? '' : ' disabled') + '>Допустить к визиту</button></div>');
  }
  if (item.invalidResult) return "";
  if (item.status === "visit" && !item.started) {
    return '<p>Отметка доступна с начала визита по времени Екатеринбурга.</p>' +
      '<button class="secondary" data-action="refresh">Обновить заявку</button>';
  }
  if (item.status === "visit") return '<form data-form="record" data-id="' + id + '">' +
    '<div class="grid">' + dateField("date", "Дата прохождения") +
    '<label>Номер записи<input name="record" required maxlength="80"></label></div><button>Отметить прохождение</button></form>';
  if (item.status === "issuance") return '<button data-action="complete" data-id="' + id + '">Выдать подтверждение</button>';
  return "";
}
function renderOfficer() {
  app.innerHTML = '<h1>Заявки на услугу</h1><p class="muted">Откройте заявку, чтобы проверить анкету и вложения.</p>' +
    renderList(state.applications);
}
function renderAdmin() {
  const service = state.service;
  const divisionFields = division => '<label>Название<input name="name" value="' + esc(division.name || "") +
    '" required maxlength="200"></label><label>Адрес<input name="address" value="' + esc(division.address || "") +
    '" required maxlength="200"></label>';
  app.innerHTML = '<h1>Управление услугой</h1><div class="grid"><section class="card"><h2>Доступность услуги</h2>' +
    '<form data-form="service"><label>Описание<textarea name="description" maxlength="600" required>' +
    esc(service.description) + '</textarea></label><label><input type="checkbox" name="active"' +
    (service.active ? " checked" : "") + '> Услуга активна</label><button>Сохранить услугу</button></form></section>' +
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
function formQuestionnaire(form) {
  const data = new FormData(form);
  return {goal:data.get("goal"), entered:isoDate(data.get("entered"), "Дата въезда"), days:Number(data.get("days")),
    previous:data.has("previous"), appliesForPatent:data.has("appliesForPatent"), patent:data.has("appliesForPatent") ? isoDate(data.get("patent") || "", "Дата обращения за патентом") : null};
}
async function attachments(form) {
  const docs = {};
  for (const input of form.querySelectorAll('input[type="file"]')) {
    const kind = input.name;
    const file = input.files[0];
    if (!file) continue;
    if (file.size > 2 * 1024 * 1024) throw new Error("Максимум 2 МБ на файл.");
    const url = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("Не удалось прочитать файл."));
      reader.readAsDataURL(file);
    });
    docs[kind] = {name:file.name, mime:file.type, content:url.split(",")[1]};
  }
  return docs;
}
async function perform(button, operation, form) {
  if (busy) return;
  busy = true;
  if (button) button.disabled = true;
  notify("");
  try {
    await operation();
  } catch (error) {
    if (error.status === 409 && form?.elements.slot) {
      try {
        await refreshSlots();
        form.elements.slot.focus();
      } catch (updateError) {
        notify("Не удалось обновить время. " + updateError.message, "error");
        return;
      }
    } else if (error.status === 401 || error.status === 409) {
      await refresh();
    }
    notify(error.message, "error");
  } finally {
    if (button) button.disabled = false;
    busy = false;
  }
}
document.addEventListener("click", event => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const {action,id} = button.dataset;
  if (action === "open") {
    selectedId = selectedId === Number(id) ? undefined : Number(id);
    render();
  } else if (action === "active" || action === "archive") {
    archive = action === "archive";
    selectedId = undefined;
    render();
  } else {
    perform(button, async () => {
      if (action === "refresh") return refresh();
      if (action === "slots") return refreshSlots();
      if (action === "preview") {
        const form = button.closest("form");
        const fields = formQuestionnaire(form);
        const result = await request("preview", fields);
        if (JSON.stringify(fields) !== JSON.stringify(formQuestionnaire(form))) return;
        const slot = state.slots.find(s => s.id === Number(form.elements.slot.value));
        const late = slot && slot.starts.slice(0,10) > result.deadline;
        const preview = form.querySelector("[data-preview]");
        preview.className = late ? "notice" : "success";
        preview.textContent = "Крайний срок: " + displayDate(result.deadline) + (late ? ". Выбранный слот позже срока." : ".");
        return;
      }
      await request(action, id ? {id:Number(id)} : {});
      if (action === "logout") { selectedId = undefined; archive = false; }
      await refresh();
      notify(action === "logout" ? "" : "Изменения сохранены.");
    });
  }
});
document.addEventListener("input", event => {
  const field = event.target;
  const preview = field.form?.querySelector("[data-preview]");
  if (preview) {
    preview.textContent = "";
    preview.className = "";
  }
  if (field.matches("[data-date-typed]")) formatDateInput(field);
});
document.addEventListener("pointerdown", event => {
  const picker = event.target;
  if (!picker.matches("[data-date-picker]")) return;
  const field = picker.closest("[data-date-field]").querySelector("[data-date-typed]");
  try {
    picker.value = picker.type === "date" ? isoDate(field.value, "") : isoTime(field.value, "");
  } catch {
    picker.value = "";
  }
});
document.addEventListener("change", event => {
  const field = event.target;
  if (field.closest('form[data-form="findings"]')) {
    const card = field.closest("section");
    card.querySelectorAll('button[data-action="admit"], form[data-form="request"] button, select[name="missing"]')
      .forEach(button => { button.disabled = true; });
    notify("Сохраните оценки перед принятием решения.", "notice");
  }
  if (field.matches('select[name="missing"]')) {
    const form = field.form;
    const item = state.applications.find(row => row.id === Number(form.dataset.id));
    const rejected = item.reviewItems.some(kind => item.findings[kind] === 0);
    const name = form.elements.documentName;
    name.disabled = field.value !== "other";
    name.closest("label").hidden = name.disabled;
    form.querySelector("button").disabled = !rejected && !field.value;
    const admit = form.closest("section").querySelector('[data-action="admit"]');
    if (admit) admit.disabled = rejected || Boolean(field.value);
  }
  if (field.matches("[data-date-picker]") && field.value) {
    const input = field.closest("[data-date-field]").querySelector("[data-date-typed]");
    input.value = displayDate(field.value) + (field.type === "datetime-local" ? " " + field.value.slice(11,16) : "");
  }
  if (field.matches("select[name=goal], input[name=appliesForPatent]")) updatePatent(field.form);
});
document.addEventListener("submit", event => {
  const form = event.target;
  if (!form.dataset.form) return;
  event.preventDefault();
  perform(event.submitter, async () => {
    let action = form.dataset.form;
    let data = Object.fromEntries(new FormData(form));
    if (form.dataset.id) data.id = Number(form.dataset.id);
    if (action === "applicant-login") action = event.submitter.value;
    if (action === "reschedule") {
      data.slot = Number(data.slot);
      const item = state.applications.find(row => row.id === data.id);
      const slot = state.slots.find(row => row.id === data.slot);
      if (slot.starts.slice(0, 10) > item.deadline &&
          !window.confirm("Новое время позже крайнего срока. Перенести визит?")) return;
    }
    if (action === "submit" || action === "supplement") {
      const fields = formQuestionnaire(form);
      if (action === "submit") {
        fields.slot = Number(data.slot);
        const estimate = await request("preview", fields);
        const slot = state.slots.find(item => item.id === fields.slot);
        if (slot && slot.starts.slice(0,10) > estimate.deadline &&
            !window.confirm("Слот позже крайнего срока. Всё равно подать заявление?")) return;
      }
      fields.files = await attachments(form);
      if (data.id) {
        fields.id = data.id;
        fields.removeVisa = Boolean(form.elements.removeVisa?.checked);
      }
      data = fields;
    }
    if (action === "slot") {
      data.division = Number(data.division);
      data.starts = isoTime(data.starts, "Начало");
      data.ends = isoTime(data.ends, "Конец");
    }
    if (action === "record") data.date = isoDate(data.date, "Дата прохождения");
    if (action === "service") data.active = form.elements.active.checked;
    if (action === "findings") {
      const {id, ...answers} = data;
      data = {id, findings:Object.fromEntries(
        Object.entries(answers).map(([kind, value]) => [kind, value === "yes"])
      )};
    }
    const result = await request(action, data);
    if (result.id) selectedId = result.id;
    await refresh();
    notify(result.lateSlot ? "Сохранено. Выбранный слот позже крайнего срока." : "Изменения сохранены.",
      result.lateSlot ? "notice" : "success");
  }, form);
});
refresh().catch(error => notify(error.message, "error"));

