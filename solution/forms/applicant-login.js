"use strict";

function applicantLoginForm() {
  return '<form data-form="applicant-login">' +
    '<label>Телефон<input name="phone" type="tel" placeholder="+79990000001" required></label>' +
    '<button type="button" class="secondary" data-action="sms">Получить код</button>' +
    '<p class="muted" data-code>Запросите учебный код для входа или регистрации.</p>' +
    '<label>ФИО для регистрации<input name="fullName" maxlength="150" autocomplete="name"></label>' +
    '<label>Учебный SMS-код<input name="code" inputmode="numeric" maxlength="6" required></label>' +
    '<div class="row"><button value="login">Войти</button><button class="secondary" value="register">Зарегистрироваться</button></div></form>';
}

async function requestCode(form) {
  const response = await request("sms", {phone:form.elements.phone.value});
  form.querySelector("[data-code]").textContent =
    "Учебный код " + response.code + ". Действует " + response.ttl / 60 + " мин.";
}
