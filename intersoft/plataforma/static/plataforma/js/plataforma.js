/* Comportamiento interactivo de la consola de plataforma: interruptor de tema claro/oscuro y drawer lateral accesible en móviles. */
(function () {
  var root = document.documentElement;
  var storageKey = "intersoft-tema";

  // 1. Toggle Claro / Oscuro respetando prefers-color-scheme
  var mediaDark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var btnTema = document.querySelector("[data-plat-tema]");

  /**
   * Determina el tema efectivo actual ("light" o "dark") a partir del atributo `data-tema` o la preferencia del sistema.
   * @returns {"light"|"dark"} Tema activo en la consola de plataforma.
   */
  function temaEfectivo() {
    var guardado = root.dataset.tema;
    if (guardado === "light" || guardado === "dark") return guardado;
    return mediaDark && mediaDark.matches ? "dark" : "light";
  }

  /**
   * Actualiza los atributos ARIA y la etiqueta visible del botón de cambio de tema.
   * @returns {void}
   */
  function actualizarBotonTema() {
    if (!btnTema) return;
    var esOscuro = temaEfectivo() === "dark";
    btnTema.setAttribute("aria-pressed", esOscuro ? "true" : "false");
    btnTema.setAttribute("aria-label", esOscuro ? "Cambiar a tema claro" : "Cambiar a tema oscuro");
    var lbl = btnTema.querySelector("[data-plat-tema-label]");
    if (lbl) lbl.textContent = esOscuro ? "Oscuro" : "Claro";
  }

  if (btnTema) {
    actualizarBotonTema();
    /**
     * Alterna entre tema claro y oscuro, actualiza `data-tema` y guarda la preferencia en formato global.
     */
    btnTema.addEventListener("click", function () {
      var siguiente = temaEfectivo() === "dark" ? "light" : "dark";
      root.dataset.tema = siguiente;
      // Persiste usando "oscuro"/"claro" para mantener compatibilidad con el panel y marketplace
      try {
        localStorage.setItem(storageKey, siguiente === "dark" ? "oscuro" : "claro");
      } catch (e) {}
      actualizarBotonTema();
    });
  }

  /** Reacciona a cambios del esquema de color del sistema cuando el usuario no ha forzado uno manual. */
  if (mediaDark && typeof mediaDark.addEventListener === "function") {
    mediaDark.addEventListener("change", actualizarBotonTema);
  }

  // 2. Drawer lateral en pantallas pequeñas
  var sidebar = document.getElementById("plat-sidebar");
  var backdrop = document.querySelector("[data-plat-backdrop]");
  var btnAbrir = document.querySelector("[data-plat-menu]");
  var btnCerrar = document.querySelector("[data-plat-cerrar]");

  /**
   * Abre o cierra el menú lateral móvil, sincronizando el fondo, `aria-expanded` y el foco accesible.
   * @param {boolean} abierto - Indica si el drawer debe mostrarse abierto.
   * @returns {void}
   */
  function setDrawer(abierto) {
    if (!sidebar) return;
    sidebar.classList.toggle("abierto", abierto);
    if (backdrop) backdrop.hidden = !abierto;
    if (btnAbrir) btnAbrir.setAttribute("aria-expanded", abierto ? "true" : "false");
    // Gestiona el retorno del foco entre el botón disparador y el botón de cierre del drawer
    if (abierto && btnCerrar) {
      btnCerrar.focus();
    } else if (!abierto && btnAbrir && document.activeElement && sidebar.contains(document.activeElement)) {
      btnAbrir.focus();
    }
  }

  if (btnAbrir) {
    /** Alterna la visibilidad del drawer lateral al pulsar el botón del menú móvil. */
    btnAbrir.addEventListener("click", function () {
      var abierto = sidebar && sidebar.classList.contains("abierto");
      setDrawer(!abierto);
    });
  }
  if (btnCerrar) {
    /** Cierra el drawer lateral al pulsar el botón de cierre. */
    btnCerrar.addEventListener("click", function () { setDrawer(false); });
  }
  if (backdrop) {
    /** Cierra el drawer lateral al hacer clic sobre el fondo oscurecido. */
    backdrop.addEventListener("click", function () { setDrawer(false); });
  }
  /** Cierra el drawer lateral si está abierto cuando se presiona la tecla Escape. */
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && sidebar && sidebar.classList.contains("abierto")) {
      setDrawer(false);
    }
  });
})();
