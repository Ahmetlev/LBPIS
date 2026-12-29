"use strict";

function renderLogin() {
  app.innerHTML = '<h1>Дактилоскопия и фотографирование</h1><p class="muted">Запись на очную процедуру и подтверждение её прохождения</p>' +
    '<div class="grid"><section class="card"><h2>Заявитель</h2>' + applicantLoginForm() + '</section>' +
    '<section class="card"><h2>Служебный вход</h2>' + staffLoginForm() + '</section></div>';
}
