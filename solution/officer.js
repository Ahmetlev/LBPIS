"use strict";

function officerControls(item) {
  const id = item.id;
  const actions = item.actions;
  if (actions.start) {
    return '<button data-action="start" data-id="' + id + '">Начать проверку</button>';
  }
  if (actions.findings) {
    const choices = actions.decisions;
    return findingsForm(item) + correctionForm(item) +
      ('<div class="row"><button data-action="admit" data-id="' +
      id + '"' + (choices?.[""]?.admit ? '' : ' disabled') + '>Допустить к визиту</button></div>');
  }
  if (item.invalidResult) return "";
  if (actions.record === false) {
    return '<p>Отметка доступна с начала визита по времени Екатеринбурга.</p>' +
      '<button class="secondary" data-action="refresh">Обновить заявку</button>';
  }
  if (actions.record) return recordForm(item);
  if (actions.complete) return '<button data-action="complete" data-id="' + id + '">Выдать подтверждение</button>';
  return "";
}
function renderOfficer() {
  app.innerHTML = '<h1>Заявки на услугу</h1><p class="muted">Откройте заявку, чтобы проверить анкету и вложения.</p>' +
    renderList(state.applications);
}
