"use strict";

function officerControls(item) {
  const id = item.id;
  const actions = item.actions;
  if (actions.start) {
    return '<button data-action="start" data-id="' + id + '">Начать проверку</button>';
  }
  if (actions.findings) {
    const choices = actions.decisions;
    const checks = item.reviewItems.map(kind => '<div><label>' + documentLabel(item, kind) + '<select required name="' + kind +
      '">' + option("", "Выберите оценку", !(kind in item.findings)) +
      option("yes","Соответствует",item.findings[kind]?.assessment === "compliant") + option("no","Требует исправления",item.findings[kind]?.assessment === "correction") +
      '</select></label><label>Комментарий к пункту «' + documentLabel(item, kind) +
      '»<input maxlength="500" name="comment_' + kind + '" value="' +
      esc(item.findings[kind]?.comment) + '"></label></div>').join("");
    return '<form data-form="findings" data-id="' + id + '"><div class="grid">' + checks +
      '</div><button>Сохранить оценки</button></form>' +
      '<form data-form="request" data-id="' + id + '"><label>Недостающий документ<select name="missing"' +
      (choices ? '' : ' disabled') + '>' + option("", "Не запрашивать") +
      (!choices?.visa ? '' : option("visa", "Виза (если она есть у заявителя)")) +
      option("other", "Другой документ") + '</select></label>' +
      '<label hidden>Название документа<input name="documentName" maxlength="100" required disabled></label>' +
      '<label>Что исправить<textarea name="comment" maxlength="800" required></textarea></label>' +
      '<button class="secondary"' + (choices?.[""]?.request ? '' : ' disabled') + '>Запросить исправления</button></form>' +
      ('<div class="row"><button data-action="admit" data-id="' +
      id + '"' + (choices?.[""]?.admit ? '' : ' disabled') + '>Допустить к визиту</button></div>');
  }
  if (item.invalidResult) return "";
  if (actions.record === false) {
    return '<p>Отметка доступна с начала визита по времени Екатеринбурга.</p>' +
      '<button class="secondary" data-action="refresh">Обновить заявку</button>';
  }
  if (actions.record) return '<form data-form="record" data-id="' + id + '">' +
    '<div class="grid">' + dateField("date", "Дата прохождения") +
    '<label>Номер записи<input name="record" required maxlength="80"></label></div><button>Отметить прохождение</button></form>';
  if (actions.complete) return '<button data-action="complete" data-id="' + id + '">Выдать подтверждение</button>';
  return "";
}
function renderOfficer() {
  app.innerHTML = '<h1>Заявки на услугу</h1><p class="muted">Откройте заявку, чтобы проверить анкету и вложения.</p>' +
    renderList(state.applications);
}

function reviewChoice(select) {
  const form = select.form;
  const item = state.applications.find(row => row.id === Number(form.dataset.id));
  const actions = item.actions.decisions[select.value];
  const name = form.elements.documentName;
  name.disabled = select.value !== "other";
  name.closest("label").hidden = name.disabled;
  form.querySelector("button").disabled = !actions.request;
  form.closest("section").querySelector('[data-action="admit"]').disabled = !actions.admit;
}

function readFindings(form) {
  return Object.fromEntries([...form.querySelectorAll("select")].map(select => [
    select.name, {accepted: select.value === "yes", comment: form.elements["comment_" + select.name].value}
  ]));
}

function lockDecision(field) {
  field.closest("section").querySelectorAll('button[data-action="admit"], form[data-form="request"] button, select[name="missing"]')
    .forEach(button => { button.disabled = true; });
  notify("Сохраните оценки перед принятием решения.", "notice");
}
