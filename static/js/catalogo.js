/* Catálogo: búsqueda y filtros en tiempo real, sin recargar la página.
   Pide la misma página al servidor y reemplaza solo la zona de resultados. */
(function () {
  var form = document.getElementById('formBuscar');
  var resultados = document.getElementById('resultados');
  if (!form || !resultados || !window.fetch) return;

  var buscar = document.getElementById('buscar');
  var marca = document.getElementById('filtroMarca');
  var estado = document.getElementById('filtroEstado');
  var espera = null;
  var peticion = null;

  function urlDelFormulario() {
    var params = new URLSearchParams();
    if (buscar.value.trim()) params.set('q', buscar.value.trim());
    if (marca.value) params.set('marca', marca.value);
    if (estado.value && estado.value !== 'todos') params.set('estado', estado.value);
    var texto = params.toString();
    return form.action.split('?')[0] + (texto ? '?' + texto : '');
  }

  function cargar(url) {
    if (peticion) peticion.abort();
    peticion = new AbortController();
    resultados.setAttribute('aria-busy', 'true');
    resultados.style.opacity = '.6';
    fetch(url, { signal: peticion.signal, headers: { 'X-Requested-With': 'fetch' } })
      .then(function (r) {
        if (r.redirected || !r.ok) { window.location.href = url; throw new Error('recarga'); }
        return r.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var nuevo = doc.getElementById('resultados');
        if (!nuevo) { window.location.href = url; return; }
        resultados.innerHTML = nuevo.innerHTML;
        history.replaceState(null, '', url);
      })
      .catch(function (e) { if (e.name !== 'AbortError') console.debug(e); })
      .finally(function () {
        resultados.removeAttribute('aria-busy');
        resultados.style.opacity = '';
      });
  }

  // Mientras se escribe: espera una pausa breve para no consultar en cada tecla
  buscar.addEventListener('input', function () {
    clearTimeout(espera);
    espera = setTimeout(function () { cargar(urlDelFormulario()); }, 250);
  });

  marca.addEventListener('change', function () { cargar(urlDelFormulario()); });

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    clearTimeout(espera);
    cargar(urlDelFormulario());
  });

  // Chips de estado y paginación dentro de los resultados
  resultados.addEventListener('click', function (ev) {
    var enlace = ev.target.closest('a.rg-chip');
    if (!enlace || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
    ev.preventDefault();
    var url = new URL(enlace.href, window.location.href);
    estado.value = url.searchParams.get('estado') || 'todos';
    cargar(url.pathname + url.search);
  });
})();
