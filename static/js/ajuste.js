/* Vista previa en vivo del ajuste de stock (no guarda nada: solo calcula). */
(function () {
  var form = document.getElementById('formAjuste');
  if (!form) return;
  var productos = JSON.parse(document.getElementById('datosProductos').textContent);
  var porId = {};
  productos.forEach(function (p) { porId[p.id] = p; });

  var select = form.querySelector('select[name="producto"]');
  var cantidad = form.querySelector('input[name="cantidad"]');
  var ayuda = document.getElementById('ayudaCantidad');
  var info = document.getElementById('infoProducto');
  var prev = document.getElementById('vistaPrevia');
  var q = function (sel) { return prev.querySelector(sel); };
  var MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

  function unidades(n) { return n + (Math.abs(n) === 1 ? ' unidad' : ' unidades'); }
  function fecha(iso) { var p = iso.split('-'); return p[2] + ' ' + MESES[+p[1] - 1] + ' ' + p[0]; }
  function valor(nombre) { var r = form.querySelector('input[name="' + nombre + '"]:checked'); return r ? r.value : null; }

  function actualizar() {
    var p = porId[select.value];
    q('[data-vacio]').hidden = !!p;
    q('[data-lleno]').hidden = !p;
    info.hidden = !p;
    if (!p) return;

    info.querySelector('[data-vence]').textContent = fecha(p.vence);
    info.querySelector('[data-badge-bajo]').hidden = !p.bajo;

    var tipo = valor('tipo') || 'sumar';
    var c = parseInt(cantidad.value, 10);
    var valida = c > 0;
    var variacion = valida ? (tipo === 'sumar' ? c : -c) : 0;
    var resultado = p.stock + variacion;
    var motivo = valor('motivo');

    q('[data-actual]').textContent = unidades(p.stock);
    q('[data-actual-2]').textContent = unidades(p.stock);
    q('[data-motivo]').textContent = motivo || 'Movimiento';
    q('[data-variacion]').textContent = valida ? (variacion > 0 ? '+' : '−') + unidades(Math.abs(variacion)) : '—';
    q('[data-resultado]').textContent = resultado < 0 ? '—' : resultado;

    var estado = q('[data-estado]'), html = '';
    if (resultado < 0) {
      html = '<span class="badge rg-badge rg-badge-danger">Supera el stock disponible</span>';
    } else if (resultado <= window.RG_STOCK_CRITICO) {
      html = '<span class="badge rg-badge rg-badge-warning"><span class="rg-dot"></span> ' +
        (p.bajo ? 'Se mantiene el stock bajo' : 'Quedará en stock bajo') + '</span>';
    } else if (p.bajo) {
      html = '<span class="badge rg-badge rg-badge-success">Sale del stock bajo</span>';
    }
    estado.innerHTML = html;

    if (ayuda) {
      ayuda.textContent = !valida ? 'Indica cuántas unidades entran o salen.'
        : tipo === 'sumar' ? 'Se sumará ' + c + ' a las ' + unidades(p.stock) + ' disponibles.'
        : 'Se restará ' + c + ' de las ' + unidades(p.stock) + ' disponibles.';
    }
  }

  // Al cambiar de producto se recarga para mostrar su auditoría.
  select.addEventListener('change', function () {
    var url = new URL(window.location.href);
    if (select.value) url.searchParams.set('producto', select.value); else url.searchParams.delete('producto');
    window.location.href = url.toString();
  });
  form.addEventListener('input', actualizar);
  form.addEventListener('change', actualizar);
  actualizar();
})();
