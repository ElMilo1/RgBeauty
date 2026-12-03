-- -----------------------------------------------------------------------------
-- RG Beauty · Optimización del esquema RGbeauty
--
-- Aplica las mejoras de la sección 4.3 del informe sobre una base creada con
-- esquema_rgbeauty.sql. Se ejecuta una sola vez (MySQL Workbench o consola).
-- Antes, respalda la base:  mysqldump -u root -p RGbeauty > respaldo.sql
--
-- Qué hace y por qué:
--   1. Tipos acotados en Usuarios: email VARCHAR(254), contrasena CHAR(60)
--      (largo fijo del hash bcrypt) y rol ENUM('Admin','Empleado'), para que
--      MySQL valide el dominio y se pueda indexar el correo.
--   2. Correo único: MySQL impide cuentas repetidas por sí mismo.
--   3. CHECK de stock no negativo en Productos.
--   4. Índices en Productos.fecha_vencimiento y Productos.marca, usados por los
--      filtros de vencidos, por vencer y marca del catálogo.
--   5. Se quitan los índices UNIQUE que duplicaban la clave primaria.
-- -----------------------------------------------------------------------------
USE `RGbeauty`;

-- Revisión previa: las dos consultas deben devolver 0 filas. Si alguna devuelve
-- datos, corrígelos antes de seguir (el ALTER fallaría).
SELECT LOWER(TRIM(email)) AS correo_repetido, COUNT(*) AS veces
  FROM Usuarios GROUP BY LOWER(TRIM(email)) HAVING COUNT(*) > 1;
SELECT idProductos, nombre, stock_actual FROM Productos WHERE stock_actual < 0;

-- 1 y 2. Usuarios
UPDATE Usuarios SET email = LOWER(TRIM(email)) WHERE idUsuarios > 0;
ALTER TABLE `Usuarios`
  MODIFY `nombre` VARCHAR(120) NOT NULL,
  MODIFY `email` VARCHAR(254) NOT NULL,
  MODIFY `contrasena` CHAR(60) NOT NULL,
  MODIFY `rol` ENUM('Admin', 'Empleado') NOT NULL,
  DROP INDEX `idUsuarios_UNIQUE`,
  ADD UNIQUE INDEX `email_UNIQUE` (`email`);

-- 3, 4 y 5. Productos
ALTER TABLE `Productos`
  DROP INDEX `idProductos_UNIQUE`,
  ADD INDEX `idx_productos_vencimiento` (`fecha_vencimiento`),
  ADD INDEX `idx_productos_marca` (`marca`),
  ADD CONSTRAINT `chk_productos_stock_no_negativo` CHECK (`stock_actual` >= 0);

-- 5. Auditorías
ALTER TABLE `Auditoria_edicion` DROP INDEX `idAuditoria_UNIQUE`;
ALTER TABLE `Auditoria_registro` DROP INDEX `idAuditoria_registro_UNIQUE`;

-- Comprobación
SHOW INDEX FROM Usuarios;
SHOW INDEX FROM Productos;
