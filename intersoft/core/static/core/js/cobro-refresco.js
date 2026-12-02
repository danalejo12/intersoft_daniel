/* Refresco automático de la vista de cobro pendiente para consultar nuevamente el estado de la transacción. */
(function () {
  // Recarga la URL actual sin parámetros tras 8 segundos para verificar la confirmación del pago
  setTimeout(function () {
    window.location.replace(window.location.pathname);
  }, 8000);
})();
