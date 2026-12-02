/* Interruptor día / noche del panel y de la consola de plataforma.
   El tema inicial lo pone tema-init.js en <head> (sin parpadeo); aquí solo se cambia y se recuerda.
   Usa la misma preferencia ("intersoft-tema") que el marketplace. */
(function () {
  var raiz = document.documentElement;
  var sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Vincula todos los botones con atributo `data-tema-boton` presentes en la vista
  document.querySelectorAll("[data-tema-boton]").forEach(function (boton) {
    /**
     * Sincroniza los atributos de accesibilidad (`aria-checked` y `title`) del botón con el tema actual.
     * @returns {void}
     */
    function pintar() {
      var oscuro = raiz.getAttribute("data-tema") === "oscuro";
      boton.setAttribute("aria-checked", oscuro ? "true" : "false");
      boton.title = oscuro ? "Cambiar a modo día" : "Cambiar a modo noche";
    }

    /**
     * Alterna entre modo claro y oscuro, aplica transición suave si está permitida y persiste la preferencia.
     */
    boton.addEventListener("click", function () {
      var nuevo = raiz.getAttribute("data-tema") === "oscuro" ? "claro" : "oscuro";
      if (!sinMovimiento) {
        raiz.classList.add("cambiando-tema");
        window.setTimeout(function () { raiz.classList.remove("cambiando-tema"); }, 500);
      }
      raiz.setAttribute("data-tema", nuevo);
      try { localStorage.setItem("intersoft-tema", nuevo); } catch (e) { /* modo privado: solo dura la visita */ }
      pintar();
    });
    pintar();
  });
})();
