"use strict";

function supplementForm(item) {
  return '<form data-form="supplement" data-id="' + item.id +
      '">' + questionnaire(item) + '<button>Отправить исправления</button></form>';
}

async function sendSupplement(form, data) {
  const changes = {};
  for (const field of form.querySelectorAll("[data-remove]")) changes[field.name] = field.checked;
  return request("supplement", {id:data.id, ...formQuestionnaire(form),
    files:await attachments(form), ...changes});
}
