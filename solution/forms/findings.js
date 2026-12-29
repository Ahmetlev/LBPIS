"use strict";

function findingsForm(item) {
  const checks = item.reviewItems.map(kind => '<div><label>' + documentLabel(item, kind) + '<select required name="' + kind +
    '">' + option("", "Выберите оценку", !(kind in item.findings)) +
    option("yes", "Соответствует", item.findings[kind]?.assessment === "compliant") +
    option("no", "Требует исправления", item.findings[kind]?.assessment === "correction") +
    '</select></label><label>Комментарий к пункту «' + documentLabel(item, kind) +
    '»<input maxlength="500" name="comment_' + kind + '" value="' +
    esc(item.findings[kind]?.comment) + '"></label></div>').join("");
  return '<form data-form="findings" data-id="' + item.id + '"><div class="grid">' + checks +
    '</div><button>Сохранить оценки</button></form>';
}

function readFindings(form) {
  return Object.fromEntries([...form.querySelectorAll("select")].map(select => [
    select.name, {accepted: select.value === "yes", comment: form.elements["comment_" + select.name].value}
  ]));
}

function lockDecision(field) {
  field.closest("section").querySelectorAll('button[data-action="admit"], form[data-form="request"] button, select[name="missing"]')
    .forEach(button => { button.disabled = true; });
  notify("Сохраните оценки перед принятием решения.", "notice");
}
