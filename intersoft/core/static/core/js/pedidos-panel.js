/* Envío automático de los filtros del panel de pedidos cuando cambia un selector marcado con `data-auto-enviar`. */
(function () {
  var form = document.getElementById("pedidos-filtros-form");
  if (!form) return;

  // Vincula cada selector de filtro automático para refrescar el listado al instante
  form.querySelectorAll("select[data-auto-enviar]").forEach(function (select) {
    /** Envía el formulario de filtros al seleccionar una nueva opción. */
    select.addEventListener("change", function () {
      form.submit();
    });
  });
})();
