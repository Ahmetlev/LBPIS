"use strict";

function submissionForm() {
  if (pendingSubmission) {
    return '<div class="notice" role="alert">' + esc(pendingSubmission) +
      ' <button data-action="check-submission">Обновить список заявок</button></div>';
  }
  return state.services.length
    ? '<details class="card" id="new"><summary>Подать заявление</summary><form data-form="submit">' +
      '<label>Услуга<select name="service" required>' + state.services.map(s => option(s.id, s.title)).join("") +
      '</select></label><p data-description>' + esc(state.services[0].description) + '</p>' + questionnaire() + '<label>Подразделение и время<select name="slot" required>' +
      slotOptions() +
      '</select></label><p class="muted">По п. 2.1 выберите подразделение МВД по месту нахождения либо ФГУП «ПВС» МВД России.</p>' +
      '<div class="row"><button type="button" class="secondary" data-action="preview">Проверить срок</button>' +
      slotButtons("Подать заявление") + '</div><div data-preview aria-live="polite"></div></form></details>'
    : '<p class="notice">Услуга сейчас недоступна для новых заявлений.</p>';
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
      const result = await request("submit", fields);
      if (!Number.isInteger(result?.id)) throw new Error("Не получен номер заявки.");
      return result;
    } catch (error) {
      if (error.outcome === "rolledBack") throw error;
      if (error.outcome === "unknown" || !error.status || error.status >= 500) {
        error.confirmationUnavailable = true;
      }
      throw error;
    }
  }
}
