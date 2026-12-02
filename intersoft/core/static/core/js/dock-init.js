/* Inicialización temprana de la barra lateral (dock) en <head> para evitar saltos visuales al cargar. */
// La barra lateral inicia contraída al cargar una página para que todas conserven el layout quieto.
(function () {
  // Asegura que la clase de estado abierto no permanezca activa tras navegaciones o historial
  document.documentElement.classList.remove("dock-abierto");
})();
