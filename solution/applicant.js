"use strict";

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
function slotOptions(slots = state.slots) {
  return '<option value="">Выберите время</option>' + slots.map(slot => {
    const warning = slot.lateSlot ? " · позже срока" : "";
    return option(slot.id, slot.name + " · " + slot.address + " · " + stamp(slot.starts) + " · " + slot.phone + " " + slot.work_hours + warning);
  }).join("");
}
function slotButtons(text, slots = state.slots) {
  return '<button type="button" class="secondary" data-action="slots">Обновить время</button>' +
    '<button type="submit"' + (slots.length ? '' : ' hidden') + '>' + text + '</button>' +
    '<p class="notice" data-no-slots' + (slots.length ? ' hidden' : '') +
    '>Свободных слотов пока нет. Обновите время после добавления новых слотов.</p>';
}

function replaceOptions(form, slots) {
  const select = form.elements.slot;
  const previous = select.value;
  select.innerHTML = slotOptions(slots);
  if (slots.some(slot => String(slot.id) === previous)) select.value = previous;
  form.querySelector('[type="submit"]').hidden = !slots.length;
  form.querySelector('[data-no-slots]').hidden = Boolean(slots.length);
}

async function refreshSlots() {
  const latest = await request("state");
  if (latest.role !== "applicant") return refresh();
  state.slots = latest.slots;
  for (const select of app.querySelectorAll('select[name="slot"]')) {
    const form = select.form;
    if (form.dataset.form === "reschedule") {
      const item = latest.applications.find(row => row.id === Number(form.dataset.id));
      replaceOptions(form, item?.transferSlots || []);
      form.transferSlots = item?.transferSlots || [];
    } else {
      replaceOptions(form, state.slots);
      clearPreview(form);
    }
  }
}

function clearPreview(form) {
  const preview = form.querySelector("[data-preview]");
  if (!preview) return;
  preview.textContent = "";
  preview.className = "";
  if (form.previewSlots) {
    replaceOptions(form, state.slots);
    form.previewSlots = null;
  }
}

function showPreview(form, result) {
  form.previewSlots = result.slots;
  form.previewDeadline = result.deadline;
  replaceOptions(form, result.slots);
  const preview = form.querySelector("[data-preview]");
  preview.className = result.lateSlot ? "notice" : "success";
  preview.textContent = "Крайний срок: " + displayDate(result.deadline) +
    (result.lateSlot ? ". Выбранный слот позже срока." : ".");
}
function renderApplicant() {
  const newApplication = state.services.length
    ? '<details class="card" id="new"><summary>Подать заявление</summary><form data-form="submit">' +
      '<label>Услуга<select name="service" required>' + state.services.map(s => option(s.id, s.title)).join("") +
      '</select></label><p data-description>' + esc(state.services[0].description) + '</p>' + questionnaire() + '<label>Подразделение и время<select name="slot" required>' +
      slotOptions() +
      '</select></label><p class="muted">По п. 2.1 выберите подразделение МВД по месту нахождения либо ФГУП «ПВС» МВД России.</p>' +
      '<div class="row"><button type="button" class="secondary" data-action="preview">Проверить срок</button>' +
      slotButtons("Подать заявление") + '</div><div data-preview aria-live="polite"></div></form></details>'
    : '<p class="notice">Услуга сейчас недоступна для новых заявлений.</p>';
  const list = state.applications.filter(item => archive ? item.status === "done" : item.status !== "done");
  app.innerHTML = '<h1>Дактилоскопия и фотографирование</h1>' + newApplication +
    '<h2>Мои заявки</h2><div class="row"><button class="secondary" data-action="active" aria-pressed="' + !archive +
    '">Действующие</button><button class="secondary" data-action="archive" aria-pressed="' + archive +
    '">Ранее оказанные услуги</button></div>' + renderList(list);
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

class ApplicationForm {
  constructor(form) {
    this.form = form;
  }

  fields() {
    return {...formQuestionnaire(this.form), service:Number(this.form.elements.service.value),
      slot:Number(this.form.elements.slot.value)};
  }

  async preview() {
    const fields = this.fields();
    const result = await request("preview", fields);
    if (JSON.stringify(fields) !== JSON.stringify(this.fields())) return null;
    showPreview(this.form, result);
    return result;
  }

  async submit() {
    const estimate = await this.preview();
    if (!estimate || (estimate.lateSlot && !window.confirm("Слот позже крайнего срока. Всё равно подать заявление?"))) return;
    const fields = this.fields();
    fields.files = await attachments(this.form);
    try {
      return await request("submit", fields);
    } catch (error) {
      if (!error.status || error.status >= 500) error.confirmationUnavailable = true;
      throw error;
    }
  }
}

async function sendApplication(form, action, data) {
  if (action === "submit") return new ApplicationForm(form).submit();
  if (action === "reschedule") {
    const item = state.applications.find(row => row.id === data.id);
    const slot = (form.transferSlots || item.transferSlots).find(row => row.id === Number(data.slot));
    if (!slot) throw new Error("Обновите список времени.");
    if (slot.lateSlot && !window.confirm("Новое время позже крайнего срока. Перенести визит?")) return;
    return request(action, {id:data.id, slot:slot.id});
  }
  return request("supplement", {id:data.id, ...formQuestionnaire(form),
    files:await attachments(form), removeVisa:Boolean(form.elements.removeVisa?.checked)});
}
