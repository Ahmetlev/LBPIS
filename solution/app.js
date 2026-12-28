"use strict";

const app = document.querySelector("#app");
const message = document.querySelector("#message");
const statuses = {
  submitted:"Подана", review:"На проверке", supplement:"Требует дополнения",
  visit:"Ожидает визита", issuance:"Ожидает выдачи", done:"Завершена"
};
const roles = {applicant:"Заявитель", officer:"Сотрудник", admin:"Администратор"};
const kinds = {DEADLINE_CHECK:"Срок прохождения", form:"Анкета", passport:"Паспорт", migration:"Миграционная карта", visa:"Виза"};
let state;
let selectedId;
let archive = false;
let busy = false;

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
    ? '<div class="row"><span>' + esc(state.fullName || roles[state.role]) +
      (state.fullName ? " · " + roles[state.role] : "") +
      '</span><button class="secondary" data-action="logout">Выйти</button></div>' : "";
  if (!state) return renderLogin();
  if (state.role === "admin") return renderAdmin();
  if (state.role === "officer") return renderOfficer();
  renderApplicant();
}
async function perform(button, operation, form) {
  if (busy) return;
  busy = true;
  if (button) button.disabled = true;
  notify("");
  try {
    await operation();
  } catch (error) {
    if (error.confirmationUnavailable) {
      notify("Подтверждение не получено. Проверьте список заявок перед повторной отправкой.", "error");
      const check = document.createElement("button");
      check.textContent = "Обновить список заявок";
      check.dataset.action = "refresh";
      message.append(" ", check);
      message.scrollIntoView({block:"nearest"});
      return;
    }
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
  if (!button || busy) return;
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
      if (action === "preview") return new ApplicationForm(button.form).preview();
      if (action === "sms") {
        const response = await request("sms", {phone:button.form.elements.phone.value});
        button.form.querySelector("[data-code]").textContent =
          "Учебный код " + response.code + ". Действует " + response.ttl / 60 + " мин.";
        return;
      }
      const payload = id ? {id:Number(id)} : {};
      if (id) payload.reviewId = state.applications.find(row => row.id === Number(id))?.reviewId;
      await request(action, payload);
      if (action === "logout") { selectedId = undefined; archive = false; }
      await refresh();
      notify(action === "logout" ? "" : "Изменения сохранены.");
    });
  }
});
document.addEventListener("input", event => {
  const field = event.target;
  if (field.form && field.name !== "slot") clearPreview(field.form);
  if (field.closest('form[data-form="findings"]')) lockDecision(field);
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
  if (field.matches('select[name="missing"]')) reviewChoice(field);
  if (field.matches('select[name="service"]')) {
    field.form.querySelector("[data-description]").textContent =
      state.services.find(service => service.id === Number(field.value)).description;
  }
  if (field.name === "slot" && field.form.previewSlots) {
    const slot = field.form.previewSlots.find(row => row.id === Number(field.value));
    showPreview(field.form, {deadline:field.form.previewDeadline, slots:field.form.previewSlots, lateSlot:slot?.lateSlot});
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
    let result;
    if (["submit", "supplement", "reschedule"].includes(action)) {
      result = await sendApplication(form, action, data);
      if (!result) return;
      if (action === "submit") {
        selectedId = result.id;
        archive = false;
      }
    } else {
      if (["record", "request", "findings"].includes(action)) {
        data.reviewId = state.applications.find(row => row.id === data.id).reviewId;
      }
      if (action === "findings") data = {id:data.id, reviewId:data.reviewId, findings:readFindings(form)};
      if (action === "slot") {
        data.division = Number(data.division);
        data.starts = isoTime(data.starts, "Начало");
        data.ends = isoTime(data.ends, "Конец");
      }
      if (action === "record") data.date = isoDate(data.date, "Дата прохождения");
      if (action === "service") data.active = form.elements.active.checked;
      result = await request(action, data);
    }
    try {
      await refresh();
    } catch (error) {
      if (action !== "submit") throw error;
      throw new Error("Заявка №" + result.id + " сохранена. Обновите список заявок. Не отправляйте её ещё раз.");
    }
    notify(result.lateSlot ? "Сохранено. Выбранный слот позже крайнего срока." : "Изменения сохранены.",
      result.lateSlot ? "notice" : "success");
  }, form);
});
refresh().catch(error => notify(error.message, "error"));
