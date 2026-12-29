"use strict";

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

function renderApplicant() {
  const newApplication = submissionForm();
  const list = state.applications.filter(item => archive ? item.status === "done" : item.status !== "done");
  app.innerHTML = '<h1>Дактилоскопия и фотографирование</h1>' + newApplication +
    '<h2>Мои заявки</h2><div class="row"><button class="secondary" data-action="active" aria-pressed="' + !archive +
    '">Действующие</button><button class="secondary" data-action="archive" aria-pressed="' + archive +
    '">Ранее оказанные услуги</button></div>' + renderList(list);
}
