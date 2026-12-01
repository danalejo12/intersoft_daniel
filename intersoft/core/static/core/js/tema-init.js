/* Inicialización temprana del tema visual ("claro" u "oscuro") en <head> para evitar parpadeo antes del primer pintado. */
(function () {
  var tema;
  // Intenta leer la preferencia guardada en localStorage (puede fallar en modo privado estricto)
  try {
    tema = localStorage.getItem("intersoft-tema");
  } catch (e) {}
  // Si no hay preferencia válida guardada, usa el esquema de color del sistema operativo
  if (tema !== "claro" && tema !== "oscuro") {
    tema = window.matchMedia("(prefers-color-scheme: dark)").matches ? "oscuro" : "claro";
  }
  document.documentElement.setAttribute("data-tema", tema);
})();
