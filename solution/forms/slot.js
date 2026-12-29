"use strict";

function slotForm() {
  return '<form data-form="slot"><label>Подразделение<select name="division" required>' +
    '<option value="">Выберите подразделение</option>' + state.divisions.map(d => option(d.id,d.name)).join("") +
    '</select></label>' + dateField("starts", "Начало", "", true) +
    dateField("ends", "Конец", "", true) + '<button>Добавить слот</button></form>';
}

function saveSlot(form, data) {
  return request("slot", {division:Number(data.division), starts:isoTime(data.starts, "Начало"),
    ends:isoTime(data.ends, "Конец")});
}
