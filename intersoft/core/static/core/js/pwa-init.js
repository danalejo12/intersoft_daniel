/* Registro del Service Worker de InterSoft para habilitar capacidades PWA sin bloquear la carga inicial. */
(function () {
  // Registra el Service Worker solo si el navegador soporta la API
  if ("serviceWorker" in navigator) {
    /** Registra `/sw.js` una vez completada la carga de la página, ignorando errores silenciosamente. */
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }
})();
