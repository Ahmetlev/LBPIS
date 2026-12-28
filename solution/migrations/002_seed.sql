-- Учебные данные только для первой установки. Настройки прежней версии сохраняются.
INSERT OR IGNORE INTO service(code,title,description,active)
 VALUES ('FP','Дактилоскопия и фотографирование','Запись на очную процедуру',1);
INSERT OR IGNORE INTO users(role,login,full_name,registered_at,password_hash)
 VALUES ('admin','admin','Администратор',migration_time(),'9c9dbcea07f431a8a6f3093485cd5b34:6de5396d43bdca6b642383b070f65f36b3bd45b0ccf4d688b61f1a0105be5751');
UPDATE users SET full_name='Администратор' WHERE login='admin' AND full_name='';
INSERT OR IGNORE INTO users(role,login,full_name,registered_at,password_hash)
 VALUES ('officer','officer','Сотрудник МВД/ПВС',migration_time(),'885d1f582b64ecf68f89be3b626a071f:6178bc3ace5da6268ee29cbbb824aa9ee974343a6eac7eecb40a2c1f7fee0c41');
UPDATE users SET full_name='Сотрудник МВД/ПВС' WHERE login='officer' AND full_name='';
