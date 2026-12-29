"use strict";

function recordForm(item) {
  return '<form data-form="record" data-id="' + item.id + '">' +
    '<div class="grid">' + dateField("date", "Дата прохождения") +
    '<label>Номер записи<input name="record" required maxlength="80"></label></div><button>Отметить прохождение</button></form>';
}

function recordProcedure(form, data) {
  return request("record", {...data, date:isoDate(data.date, "Дата прохождения")});
}
