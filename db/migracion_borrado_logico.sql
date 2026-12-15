-- =====================================================================
-- RG Beauty Spa · Eliminar productos sin perder su auditoría
--
-- Antes, eliminar un producto borraba su fila de Productos y las auditorías
-- quedaban con Productos_idProductos en NULL (ON DELETE SET NULL): el historial
-- seguía, pero sin saber de qué producto era.
--
-- Ahora el producto se marca como eliminado (borrado lógico) y la fila se queda:
--   * eliminado_en: fecha y hora en que se eliminó (NULL = sigue en el inventario).
--   * Las claves foráneas de las auditorías pasan a ON DELETE RESTRICT, para que
--     tampoco se pueda borrar desde Workbench un producto que tiene historial.
--
-- Ejecutar una vez. También lo hace `python manage.py actualizar_bd`.
-- Los movimientos de productos borrados ANTES de este cambio no se pueden
-- recuperar desde MySQL (su producto ya no existe); en Firestore conservan
-- el nombre en el campo producto_nombre.
-- =====================================================================

USE `RGbeauty`;

ALTER TABLE `Productos`
  ADD COLUMN `eliminado_en` DATETIME(6) NULL AFTER `fecha_compra`,
  ADD INDEX `idx_productos_eliminado` (`eliminado_en`);

ALTER TABLE `Auditoria_edicion`
  DROP FOREIGN KEY `fk_Auditoria_Productos1`;
ALTER TABLE `Auditoria_edicion`
  ADD CONSTRAINT `fk_Auditoria_Productos1`
    FOREIGN KEY (`Productos_idProductos`) REFERENCES `Productos` (`idProductos`)
    ON DELETE RESTRICT ON UPDATE NO ACTION;

ALTER TABLE `Auditoria_registro`
  DROP FOREIGN KEY `fk_Auditoria_registro_Productos1`;
ALTER TABLE `Auditoria_registro`
  ADD CONSTRAINT `fk_Auditoria_registro_Productos1`
    FOREIGN KEY (`Productos_idProductos`) REFERENCES `Productos` (`idProductos`)
    ON DELETE RESTRICT ON UPDATE NO ACTION;

-- Verificación: debe mostrar RESTRICT en las dos auditorías
SELECT TABLE_NAME, CONSTRAINT_NAME, DELETE_RULE
FROM information_schema.REFERENTIAL_CONSTRAINTS
WHERE CONSTRAINT_SCHEMA = 'RGbeauty' AND REFERENCED_TABLE_NAME = 'Productos';
