/* Animación de pantalla de bienvenida tras iniciar sesión: saludo horario, nombre letra por letra, chispas y cierre automático o manual. */
(function () {
  var raiz = document.getElementById("bienvenida");
  if (!raiz) return;

  // Calcula el saludo según la hora local y formatea la fecha actual en español
  var ahora = new Date();
  var hora = ahora.getHours();
  document.getElementById("bv-saludo").textContent =
    hora < 12 ? "Buenos días" : hora < 19 ? "Buenas tardes" : "Buenas noches";
  document.getElementById("bv-fecha").textContent =
    ahora.toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });

  // Letra por letra con textContent: el nombre nunca se interpreta como HTML
  var caja = document.getElementById("bv-nombre");
  var nombre = raiz.dataset.nombre || "";
  caja.textContent = "";
  caja.setAttribute("aria-label", nombre);
  Array.from(nombre).forEach(function (c, i) {
    var s = document.createElement("span");
    s.className = "bv-letra";
    s.setAttribute("aria-hidden", "true");
    s.style.setProperty("--i", i);
    s.textContent = c === " " ? " " : c;
    caja.appendChild(s);
  });

  // Genera 26 partículas decorativas con posición, desplazamiento y duración aleatorios
  for (var k = 0; k < 26; k++) {
    var p = document.createElement("span");
    p.className = "bv-chispa";
    p.setAttribute("aria-hidden", "true");
    p.style.left = (8 + Math.random() * 84) + "%";
    p.style.top = (35 + Math.random() * 55) + "%";
    p.style.setProperty("--x", (Math.random() * 80 - 40) + "px");
    p.style.setProperty("--d", (3 + Math.random() * 3).toFixed(2) + "s");
    p.style.setProperty("--r", (Math.random() * 2.5).toFixed(2) + "s");
    raiz.appendChild(p);
  }

  var cerrado = false;

  /**
   * Inicia la transición de salida de la pantalla de bienvenida y la elimina del DOM.
   * @returns {void}
   */
  function cerrar() {
    if (cerrado) return;
    cerrado = true;
    raiz.classList.add("bv-sale");
    document.removeEventListener("keydown", tecla);
    setTimeout(function () { raiz.remove(); }, 950);
  }

  /**
   * Cierra la bienvenida al presionar Escape, Enter o barra espaciadora.
   * @param {KeyboardEvent} e - Evento de teclado capturado en el documento.
   * @returns {void}
   */
  function tecla(e) {
    if (e.key === "Escape" || e.key === "Enter" || e.key === " ") cerrar();
  }

  /** Cierra la bienvenida al hacer clic en cualquier punto del contenedor. */
  raiz.addEventListener("click", cerrar);
  /** Escucha atajos de teclado para descartar la animación de bienvenida. */
  document.addEventListener("keydown", tecla);
  // Cierre automático después de 4.2 segundos si el usuario no interactúa antes
  setTimeout(cerrar, 4200);
})();
