-- Guarda también la hora de cada cambio (pantalla Auditoría).
-- Ejecutar una sola vez sobre una base RGbeauty creada antes de este cambio.
-- Los registros existentes quedan a las 00:00:00 y la pantalla muestra su hora como "—".
USE `RGbeauty`;

ALTER TABLE `Auditoria_edicion`  MODIFY `fecha_ajuste`   DATETIME(6) NOT NULL;
ALTER TABLE `Auditoria_registro` MODIFY `fecha_registro` DATETIME(6) NOT NULL;
