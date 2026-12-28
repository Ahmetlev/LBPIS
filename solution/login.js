"use strict";

function renderLogin() {
  app.innerHTML = '<h1>Дактилоскопия и фотографирование</h1><p class="muted">Запись на очную процедуру и подтверждение её прохождения</p>' +
    '<div class="grid"><section class="card"><h2>Заявитель</h2><form data-form="applicant-login">' +
    '<label>Телефон<input name="phone" type="tel" placeholder="+79990000001" required></label>' +
    '<button type="button" class="secondary" data-action="sms">Получить код</button>' +
    '<p class="muted" data-code>Запросите учебный код для входа или регистрации.</p>' +
    '<label>ФИО для регистрации<input name="fullName" maxlength="150" autocomplete="name"></label>' +
    '<label>Учебный SMS-код<input name="code" inputmode="numeric" maxlength="6" required></label>' +
    '<div class="row"><button value="login">Войти</button><button class="secondary" value="register">Зарегистрироваться</button></div></form></section>' +
    '<section class="card"><h2>Служебный вход</h2><form data-form="staff"><label>Логин<input name="login" required></label>' +
    '<label>Пароль<input name="password" type="password" required></label><button>Войти</button></form></section></div>';
}
