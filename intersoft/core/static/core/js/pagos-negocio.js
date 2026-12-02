/* Interacciones de la vista de configuración de pagos del negocio: copia de URL webhook y confirmación al eliminar credenciales de Wompi. */
(function () {
  var btnCopiar = document.getElementById("btn-copiar-webhook");
  var urlEl = document.getElementById("webhook-url-texto");
  if (btnCopiar && urlEl) {
    /**
     * Copia al portapapeles la URL del webhook configurada y muestra confirmación temporal en el botón.
     */
    btnCopiar.addEventListener("click", function () {
      var texto = (urlEl.textContent || "").trim();
      if (!texto) return;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(texto).then(function () {
          btnCopiar.textContent = "¡Copiada!";
          setTimeout(function () { btnCopiar.textContent = "Copiar URL"; }, 2200);
        });
      }
    });
  }

  var formBorrar = document.getElementById("form-borrar-pagos");
  if (formBorrar) {
    /**
     * Solicita confirmación explícita al usuario antes de enviar el formulario de borrado de llaves Wompi.
     * @param {SubmitEvent} ev - Evento de envío del formulario.
     */
    formBorrar.addEventListener("submit", function (ev) {
      var msg = formBorrar.dataset.confirmar || "¿Borrar tus llaves de Wompi?";
      // Cancela el envío si el usuario rechaza la acción destructiva
      if (!window.confirm(msg)) {
        ev.preventDefault();
      }
    });
  }
})();
