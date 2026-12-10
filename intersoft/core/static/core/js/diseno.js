/* Previsualiza el diseño real (Figma vs frontend de main), sincroniza controles sin mezclar el tema día/noche. */
(function () {
  var raiz = document.documentElement;
  var selectores = Array.prototype.slice.call(document.querySelectorAll("[data-diseno-selector]"));
  var hojasFigma = Array.prototype.slice.call(document.querySelectorAll("link[data-diseno-figma-css]"));
  var menus = Array.prototype.slice.call(document.querySelectorAll("details.opciones-interfaz"));

  function normalizar(valor) {
    return valor === "figma" ? "figma" : "iphone";
  }

  function posicionarMenu(menu) {
    var summary = menu.querySelector("summary");
    var panel = menu.querySelector(".opciones-interfaz-panel");
    if (summary) summary.setAttribute("aria-expanded", menu.open ? "true" : "false");
    if (!menu.open || !summary || !panel) return;
    var rect = summary.getBoundingClientRect();
    var ancho = Math.min(330, Math.max(240, window.innerWidth - 24));
    var izquierda = Math.min(window.innerWidth - ancho - 12, Math.max(12, rect.right - ancho));
    var arriba = Math.min(window.innerHeight - 180, Math.max(12, rect.bottom + 8));
    panel.style.left = Math.round(izquierda) + "px";
    panel.style.right = "auto";
    panel.style.top = Math.round(arriba) + "px";
    panel.style.width = Math.round(ancho) + "px";
  }

  function aplicar(valor, origen) {
    var diseno = normalizar(valor);
    raiz.setAttribute("data-diseno", diseno);
    hojasFigma.forEach(function (hoja) {
      hoja.disabled = diseno !== "figma";
    });
    selectores.forEach(function (selector) {
      if (selector !== origen) selector.value = diseno;
    });
    menus.forEach(posicionarMenu);
  }

  if (selectores.length || hojasFigma.length) {
    aplicar(raiz.getAttribute("data-diseno") || (selectores[0] && selectores[0].value));
    selectores.forEach(function (selector) {
      selector.addEventListener("change", function () {
        aplicar(selector.value, selector);
      });
    });
  }

  menus.forEach(function (menu) {
    menu.addEventListener("toggle", function () {
      posicionarMenu(menu);
    });
    posicionarMenu(menu);
  });

  window.addEventListener("resize", function () {
    menus.forEach(posicionarMenu);
  });
})();
