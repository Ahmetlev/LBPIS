"use strict";

function correctionForm(item) {
  const choices = item.actions.decisions;
  return '<form data-form="request" data-id="' + item.id + '"><label>Недостающий документ<select name="missing"' +
    (choices ? '' : ' disabled') + '>' + option("", "Не запрашивать") +
    (!choices?.visa ? '' : option("visa", "Виза (если она есть у заявителя)")) +
    option("other", "Другой документ") + '</select></label>' +
    '<label hidden>Название документа<input name="documentName" maxlength="100" required disabled></label>' +
    '<label>Что исправить<textarea name="comment" maxlength="800" required></textarea></label>' +
    '<button class="secondary"' + (choices?.[""]?.request ? '' : ' disabled') + '>Запросить исправления</button></form>';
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
