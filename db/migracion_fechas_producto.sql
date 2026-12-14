-- =====================================================================
-- RG Beauty Spa · Fechas de compra y de elaboración en Productos
--
-- Agrega dos columnas para la trazabilidad de cada producto:
--   * fecha_elaboracion: la que trae el envase (opcional).
--   * fecha_compra: el día en que el spa recibió el producto.
-- Los productos registrados antes quedan con NULL y se pueden completar
-- una sola vez desde "Editar producto".
--
-- Ejecutar una vez, después de esquema_rgbeauty.sql y optimizacion_indices.sql.
-- También lo hace `python manage.py actualizar_bd` (MySQL o SQLite).
-- =====================================================================

USE `RGbeauty`;

ALTER TABLE `Productos`
  ADD COLUMN `fecha_elaboracion` DATE NULL AFTER `fecha_vencimiento`,
  ADD COLUMN `fecha_compra` DATE NULL AFTER `fecha_elaboracion`,
  -- Para listar compras por período (informe de uso y de vencidos)
  ADD INDEX `idx_productos_compra` (`fecha_compra`),
  -- Orden lógico de las fechas. La regla "no posterior a hoy" la valida la
  -- aplicación, porque MySQL no admite CURDATE() dentro de un CHECK.
  ADD CONSTRAINT `chk_productos_fechas` CHECK (
    (`fecha_elaboracion` IS NULL OR `fecha_elaboracion` < `fecha_vencimiento`)
    AND (`fecha_elaboracion` IS NULL OR `fecha_compra` IS NULL OR `fecha_elaboracion` <= `fecha_compra`)
  );

-- Verificación
DESCRIBE `Productos`;
