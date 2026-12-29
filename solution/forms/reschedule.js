"use strict";

function rescheduleForm(item) {
  return '<form data-form="reschedule" data-id="' + item.id + '"><label>Новое время визита<select name="slot" required>' +
        slotOptions(item.transferSlots) + '</select></label><div class="row">' + slotButtons("Перенести визит", item.transferSlots) + '</div></form>';
}

function rescheduleVisit(form, data) {
  const item = state.applications.find(row => row.id === data.id);
  const slot = (form.transferSlots || item.transferSlots).find(row => row.id === Number(data.slot));
  if (!slot) throw new Error("Обновите список времени.");
  if (slot.lateSlot && !window.confirm("Новое время позже крайнего срока. Перенести визит?")) return;
  return request("reschedule", {id:data.id, slot:slot.id});
}
