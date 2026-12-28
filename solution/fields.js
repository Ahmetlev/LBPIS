"use strict";

function escapeHtml(value) {
  const chars = {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"};
  return String(value ?? "").replace(/[&<>"']/g, char => chars[char]);
}
const esc = escapeHtml;
function documentLabel(item, kind) {
  return esc(kinds[kind] || item.documentLabels?.[kind] || kind);
}
function displayDate(value) {
  return value ? value.slice(0, 10).split("-").reverse().join(".") : "";
}
function stamp(value) { return esc(displayDate(value) + " " + value.slice(11, 16)); }
function isoDate(value, label) {
  const match = /^(\d{2})\.(\d{2})\.(\d{4})$/.exec(value.trim());
  if (!match) throw new Error("Укажите «" + label + "» в формате ДД.ММ.ГГГГ.");
  return [match[3], match[2], match[1]].join("-");
}
function isoTime(value, label) {
  const [day, time, extra] = value.trim().split(/\s+/);
  if (!time || extra || !/^\d{2}:\d{2}$/.test(time)) {
    throw new Error("Укажите «" + label + "» в формате ДД.ММ.ГГГГ ЧЧ:ММ.");
  }
  return isoDate(day, label) + "T" + time;
}
function option(value, text, selected) {
  return '<option value="' + esc(value) + '"' + (selected ? " selected" : "") + ">" + esc(text) + "</option>";
}
function dateField(name, label, value = "", withTime = false, enabled = true) {
  const hint = withTime ? "ДД.ММ.ГГГГ ЧЧ:ММ" : "ДД.ММ.ГГГГ";
  const formatted = value ? displayDate(value) + (withTime ? " " + value.slice(11, 16) : "") : "";
  return '<div class="date-field" data-date-field><label>' + esc(label) +
    '<input name="' + name + '" data-date-typed inputmode="numeric" placeholder="' + hint +
    '" value="' + esc(formatted) + '"' + (enabled ? " required" : " disabled") +
    '></label><div class="date-calendar"><span aria-hidden="true">▦</span>' +
    '<input data-date-picker type="' + (withTime ? "datetime-local" : "date") +
    '" aria-label="Календарь: ' + esc(label) + '"' + (enabled ? "" : " disabled") +
    '></div></div>';
}
function formatDateInput(field) {
  const withTime = field.closest("[data-date-field]").querySelector("[data-date-picker]").type === "datetime-local";
  const before = field.value.slice(0, field.selectionStart).replace(/\D/g, "").length;
  const digits = field.value.replace(/\D/g, "").slice(0, withTime ? 12 : 8);
  const lengths = withTime ? [2, 2, 4, 2, 2] : [2, 2, 4];
  const separators = [".", ".", " ", ":"];
  let offset = 0;
  let formatted = "";
  for (const [index, length] of lengths.entries()) {
    const part = digits.slice(offset, offset + length);
    if (!part) break;
    formatted += (index ? separators[index - 1] : "") + part;
    offset += length;
  }
  if (field.value === formatted) return;
  field.value = formatted;
  let caret = 0;
  let consumed = 0;
  while (caret < formatted.length && consumed < before) {
    if (/\d/.test(formatted[caret])) consumed++;
    caret++;
  }
  field.setSelectionRange(caret, caret);
}
