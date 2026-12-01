/* Controles de la vista de ticket imprimible: cierre de ventana, impresión manual/automática y bloqueo de doble envío de correo. */
(function () {
  var btnCerrar = document.getElementById("ticket-cerrar");
  var btnImprimir = document.getElementById("ticket-imprimir");

  /** Cierra la pestaña o ventana emergente del ticket al pulsar el botón cerrar. */
  if (btnCerrar) btnCerrar.addEventListener("click", function () { window.close(); });
  /** Lanza el diálogo nativo de impresión al pulsar el botón imprimir. */
  if (btnImprimir) btnImprimir.addEventListener("click", function () { window.print(); });
  // Dispara impresión automática al terminar de cargar cuando la plantilla lo solicita
  if (document.body.dataset.autoImprimir === "1") {
    /** Imprime automáticamente el ticket al finalizar la carga de la ventana. */
    window.addEventListener("load", function () { window.print(); });
  }
  var formCorreo = document.querySelector(".form-correo");
  if (formCorreo) {
    /**
     * Deshabilita el botón de envío tras enviar el formulario de correo para evitar duplicados.
     */
    formCorreo.addEventListener("submit", function () {
      var btn = formCorreo.querySelector('button[type="submit"]');
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Enviando…";
      }
    });
  }
})();
