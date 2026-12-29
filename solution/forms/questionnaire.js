"use strict";

function updatePatent(form) {
  const work = form.elements.goal.value === state.questionnaire.patentGoal;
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
  const {goals, patentGoal, maxStayDays} = state.questionnaire;
  const goal = item.goal || Object.keys(goals)[0];
  const fields = '<div class="grid"><label>Цель въезда<select name="goal">' +
    Object.entries(goals).map(([key, label]) => option(key, label, key === goal)).join("") +
    '</select></label>' + dateField("entered", "Дата въезда", item.entered) +
    '<label>Планируемое пребывание, дней<input type="number" min="1" max="' + maxStayDays + '" name="days" value="' +
    esc(item.days || "") + '" required></label></div>' +
    '<label><input type="checkbox" name="previous"' + (item.previous ? " checked" : "") +
    '> Ранее прошёл дактилоскопию и фотографирование на территории РФ</label>' +
    '<div data-patent' + (goal !== patentGoal ? " hidden" : "") + '><label><input type="checkbox" name="appliesForPatent"' + (item.patent ? " checked" : "") +
    '> Обращаюсь за патентом</label><div data-patent-date' + (item.patent ? "" : " hidden") + '>' +
    dateField("patent", "Дата обращения за патентом", item.patent, false, Boolean(item.patent)) +
    '</div></div>';
  return fields + documentInputs(item);
}

function documentInputs(item) {
  const rules = state.uploads;
  const documents = item.documentFields || rules.fields;
  const inputs = documents.map(doc => {
    const hint = doc.requested ? " (запрошено, обязательно)" :
      doc.attached ? (doc.required ? " (заменить обязательно)" : " (заменить при необходимости)") :
      doc.required ? "" : " (если есть)";
    return '<label>' + esc(doc.label) + hint + '<input type="file" name="' + esc(doc.kind) +
      '" accept="' + esc(rules.extensions.join(",")) + '"' + (doc.required ? " required" : "") + '></label>';
  });
  const removals = documents.filter(doc => doc.removeField).map(doc =>
    '<label><input type="checkbox" data-remove name="' + esc(doc.removeField) +
    '"> Убрать необязательное вложение «' + esc(doc.label) + '»</label>');
  return '<div class="grid">' + inputs.join("") + '</div>' + removals.join("") +
    '<p class="muted">Для демонстрации используйте вымышленные файлы. Форматы ' +
    esc(rules.extensions.join(", ")) + ' до ' + rules.maxBytes / 1048576 + ' МБ на файл.</p>';
}

function formQuestionnaire(form) {
  const data = new FormData(form);
  const appliesForPatent = data.has("appliesForPatent");
  return {
    goal:data.get("goal"), entered:isoDate(data.get("entered"), "Дата въезда"),
    days:Number(data.get("days")), previous:data.has("previous"), appliesForPatent,
    patent:appliesForPatent ? isoDate(data.get("patent") || "", "Дата обращения за патентом") : null
  };
}
async function attachments(form) {
  const docs = {};
  for (const input of form.querySelectorAll('input[type="file"]')) {
    const kind = input.name;
    const file = input.files[0];
    if (!file) continue;
    if (file.size > state.uploads.maxBytes) throw new Error("Превышен размер файла «" + file.name + "».");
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
