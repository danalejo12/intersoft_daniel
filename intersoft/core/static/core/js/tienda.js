/* Mejoras progresivas del Marketplace público (tienda).
   Sin este archivo todos los formularios y enlaces siguen funcionando normalmente.
   Incluye sombra dinámica de barra, aparición escalonada de tarjetas, avisos y carrito AJAX,
   controles de cantidad, prevención de doble envío, sondeo de pago Wompi, modo día/noche,
   desplegables, autoenvío de ordenamiento, galería, autocompletado accesible y filtro de categorías. */

/**
 * Inicializa todos los módulos interactivos de la tienda pública.
 */
(function () {
  "use strict";

  var sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- Sombra de la barra y aparición de tarjetas ----------
  /**
   * Activa la sombra en la barra superior cuando el centinela sale del viewport.
   */
  function iniciarBarra() {
    var barra = document.querySelector(".barra");
    var centinela = document.getElementById("centinela-barra");
    if (!barra || !centinela || !("IntersectionObserver" in window)) {
      return;
    }
    /**
     * Observa el centinela superior para alternar la clase .con-sombra en la barra.
     */
    new IntersectionObserver(function (entradas) {
      barra.classList.toggle("con-sombra", !entradas[0].isIntersecting);
    }).observe(centinela);
  }

  /**
   * Anima la entrada escalonada de tarjetas al hacerse visibles en pantalla.
   */
  function iniciarTarjetas() {
    if (sinMovimiento || !("IntersectionObserver" in window)) {
      return;
    }
    var RETRASO_MS = 60;
    var MAXIMO_ESCALONES = 7;
    /**
     * Aplica un retardo escalonado a cada tarjeta que entra en pantalla y deja de observarla.
     */
    var observador = new IntersectionObserver(function (entradas, observer) {
      var orden = 0;
      entradas.forEach(function (entrada) {
        if (!entrada.isIntersecting) {
          return;
        }
        entrada.target.style.setProperty("--retraso", Math.min(orden, MAXIMO_ESCALONES) * RETRASO_MS + "ms");
        entrada.target.classList.remove("oculta");
        entrada.target.classList.add("visible");
        observer.unobserve(entrada.target);
        orden += 1;
      });
    });
    document.querySelectorAll(".tarjeta").forEach(function (tarjeta) {
      tarjeta.classList.add("oculta");
      observador.observe(tarjeta);
    });
  }

  // ---------- Avisos flotantes ----------
  /**
   * Muestra una notificación flotante temporal y agrega enlace al carrito si la acción fue exitosa.
   * @param {string} mensaje - Texto informativo o de error.
   * @param {boolean} correcto - Indica si la operación tuvo éxito.
   */
  function avisar(mensaje, correcto) {
    var contenedor = document.getElementById("avisos");
    if (!contenedor) {
      return;
    }
    var aviso = document.createElement("div");
    aviso.className = "aviso" + (correcto ? " aviso-ok" : " aviso-alerta");
    var texto = document.createElement("span");
    texto.textContent = mensaje;  // textContent: el nombre del producto nunca se interpreta como HTML
    aviso.appendChild(texto);
    if (correcto) {
      var enlace = document.createElement("a");
      enlace.href = document.querySelector("[data-carrito]").getAttribute("href");
      enlace.textContent = "Ver carrito";
      aviso.appendChild(enlace);
    }
    contenedor.appendChild(aviso);
    window.setTimeout(function () { aviso.remove(); }, 4500);
  }

  /**
   * Actualiza la insignia numérica del carrito en la barra y reinicia su animación de rebote.
   * @param {number} cantidad - Total de unidades en el carrito.
   */
  function pintarCarrito(cantidad) {
    var contador = document.querySelector("[data-carrito-cantidad]");
    if (!contador) {
      return;
    }
    contador.textContent = cantidad;
    contador.hidden = !cantidad;
    contador.classList.remove("rebote");
    void contador.offsetWidth;  // reinicia la animación aunque ya se haya usado
    contador.classList.add("rebote");
  }

  // ---------- Añadir al carrito sin salir de la página ----------
  /**
   * Intercepta los formularios [data-agregar] para añadir al carrito vía fetch sin recargar.
   */
  function iniciarAgregar() {
    /**
     * Envía por AJAX los formularios de agregar al carrito (excepto "comprar ahora").
     * @param {SubmitEvent} evento - Evento submit delegado en el documento.
     */
    document.addEventListener("submit", function (evento) {
      var formulario = evento.target;
      if (!formulario.matches("[data-agregar]")) {
        return;
      }
      if (evento.submitter && evento.submitter.name === "comprar_ahora") {
        return;
      }
      evento.preventDefault();
      var boton = evento.submitter || formulario.querySelector("button[type=submit]");
      var etiqueta = boton.querySelector("span") || boton;
      var textoOriginal = etiqueta.textContent;
      boton.disabled = true;
      etiqueta.textContent = "Añadiendo…";

      fetch(formulario.action, {
        method: "POST",
        body: new FormData(formulario),
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest" },
      }).then(function (respuesta) {
        return respuesta.json();
      }).then(function (datos) {
        avisar(datos.mensaje, datos.ok);
        pintarCarrito(datos.cantidad_total);
        etiqueta.textContent = datos.ok ? "¡Añadido!" : textoOriginal;
        window.setTimeout(function () {
          etiqueta.textContent = textoOriginal;
          boton.disabled = false;
        }, 1200);
      }).catch(function () {
        formulario.submit();  // si falla la red o el JSON, se envía de la forma normal
      });
    });
  }

  // ---------- Botones + y − ----------
  /**
   * Vincula los selectores de cantidad [data-cantidad] con sus botones + / − y autoenvío en carrito.
   */
  function iniciarCantidades() {
    document.querySelectorAll("[data-cantidad]").forEach(function (selector) {
      var campo = selector.querySelector("input");
      var formulario = selector.closest("form");
      /**
       * Ajusta la cantidad dentro del rango permitido [0..99] y dispara el evento change.
       * @param {number} diferencia - Incremento o decremento (+1 o -1).
       */
      function cambiar(diferencia) {
        var valor = Math.min(Math.max((parseInt(campo.value, 10) || 1) + diferencia, 0), 99);
        // Solo en el carrito se puede llegar a 0, que significa quitar el producto
        if (valor === 0 && !formulario.matches("[data-auto-enviar]")) {
          return;
        }
        campo.value = valor;
        campo.dispatchEvent(new Event("change", { bubbles: true }));
      }
      /**
       * Disminuye en una unidad la cantidad del campo.
       */
      selector.querySelector("[data-menos]").addEventListener("click", function () { cambiar(-1); });
      /**
       * Aumenta en una unidad la cantidad del campo.
       */
      selector.querySelector("[data-mas]").addEventListener("click", function () { cambiar(1); });
      if (formulario.matches("[data-auto-enviar]")) {
        /**
         * Envía automáticamente la actualización de cantidad en la vista del carrito.
         */
        campo.addEventListener("change", function () { formulario.submit(); });
      }
    });
  }

  // ---------- Evita crear dos pedidos con un doble clic ----------
  /**
   * Deshabilita el botón de envío en formularios [data-un-envio] tras iniciar el submit.
   */
  function iniciarEnvioUnico() {
    /**
     * Desactiva el botón de envío tras el submit para evitar pedidos duplicados por doble clic.
     */
    document.querySelectorAll("[data-un-envio]").forEach(function (formulario) {
      formulario.addEventListener("submit", function () {
        var boton = formulario.querySelector("button[type=submit]");
        window.setTimeout(function () {
          boton.disabled = true;
          boton.textContent = "Guardando tu pedido…";
        }, 0);
      });
    });
  }

  // ---------- Espera el resultado del pago mientras se paga en la pestaña de Wompi ----------
  /**
   * Realiza sondeo periódico del estado del pedido mientras el cliente paga en Wompi.
   */
  function iniciarEsperaPago() {
    var zona = document.querySelector("[data-esperar-pago]");
    if (!zona) {
      return;
    }
    var INTERVALO_MS = 5000;
    var MAXIMO_MS = 15 * 60 * 1000;
    var estadoInicial = zona.dataset.estado;
    var temporizador = null;
    var inicio = 0;
    var consultando = false;

    /**
     * Consulta al servidor el estado actual del pago y recarga si cambió respecto al inicial.
     */
    function consultar() {
      if (consultando) {
        return;
      }
      consultando = true;
      fetch(zona.dataset.url, { credentials: "same-origin" })
        .then(function (respuesta) { return respuesta.json(); })
        .then(function (datos) {
          if (datos.estado !== estadoInicial) {
            window.location.reload();
          }
        })
        .catch(function () { /* se reintenta en la siguiente vuelta */ })
        .finally(function () { consultando = false; });
    }

    /**
     * Inicia el temporizador de sondeo hasta un máximo de 15 minutos.
     */
    function vigilar() {
      if (temporizador) {
        return;
      }
      inicio = Date.now();
      temporizador = window.setInterval(function () {
        if (Date.now() - inicio > MAXIMO_MS) {
          window.clearInterval(temporizador);
          temporizador = null;
          return;
        }
        consultar();
      }, INTERVALO_MS);
    }

    var formulario = document.querySelector("[data-pagar]");
    // Al enviar el formulario hacia Wompi, muestra el texto de espera e inicia el sondeo
    if (formulario) {
      formulario.addEventListener("submit", function () {
        var texto = document.querySelector("[data-espera-texto]");
        if (texto) {
          texto.hidden = false;
        }
        vigilar();
      });
    }
    // Al volver de la pestaña de Wompi se revisa de inmediato, sin esperar la siguiente vuelta
    /**
     * Consulta el estado del pago apenas la pestaña vuelve a ser visible.
     */
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && temporizador) {
        consultar();
      }
    });
    if (zona.hasAttribute("data-activo")) {
      vigilar();
    }
  }

  // ---------- Modo día / noche ----------
  // El tema inicial lo pone un script en <head> (sin parpadeo); aquí solo se cambia y se recuerda.
  /**
   * Gestiona el interruptor de modo día/noche en la tienda y persiste la elección en localStorage.
   */
  function iniciarTema() {
    var raiz = document.documentElement;
    var boton = document.querySelector("[data-tema-boton]");
    if (!boton) {
      return;
    }
    /**
     * Sincroniza el estado aria-checked y el título accesible del botón de tema.
     */
    function pintar() {
      var oscuro = raiz.getAttribute("data-tema") === "oscuro";
      boton.setAttribute("aria-checked", oscuro ? "true" : "false");
      boton.title = oscuro ? "Cambiar a modo día" : "Cambiar a modo noche";
    }
    /**
     * Alterna el tema activo con transición temporal y guarda la preferencia.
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
  }

  // ---------- Menús desplegables (<details>): se cierran al hacer clic fuera o con Esc ----------
  /**
   * Cierra los elementos <details data-desplegable> al hacer clic fuera o pulsar Escape.
   */
  function iniciarDesplegables() {
    var menus = document.querySelectorAll("[data-desplegable]");
    /**
     * Cierra cualquier menú desplegable abierto si el clic ocurrió fuera de él.
     * @param {MouseEvent} evento - Evento de clic en el documento.
     */
    document.addEventListener("click", function (evento) {
      menus.forEach(function (menu) {
        if (menu.open && !menu.contains(evento.target)) {
          menu.open = false;
        }
      });
    });
    /**
     * Cierra menús desplegables abiertos al pulsar Escape y devuelve el foco al summary.
     * @param {KeyboardEvent} evento - Evento de teclado en el documento.
     */
    document.addEventListener("keydown", function (evento) {
      if (evento.key !== "Escape") {
        return;
      }
      menus.forEach(function (menu) {
        if (menu.open) {
          menu.open = false;
          menu.querySelector("summary").focus();
        }
      });
    });
  }

  // ---------- "Ordenar por" se aplica al elegir, sin botón ----------
  /**
   * Envía automáticamente el formulario cuando cambia un selector dentro de [data-autoenvio].
   */
  function iniciarAutoenvio() {
    document.querySelectorAll("[data-autoenvio] select").forEach(function (selector) {
      /**
       * Dispara el envío del formulario padre al cambiar la opción de ordenamiento.
       */
      selector.addEventListener("change", function () { selector.form.submit(); });
    });
  }

  // ---------- Galería: la miniatura elegida pasa a la foto grande ----------
  /**
   * Cambia la imagen principal del producto al hacer clic en sus miniaturas.
   */
  function iniciarGaleria() {
    var principal = document.querySelector("[data-galeria-principal]");
    if (!principal) {
      return;
    }
    var miniaturas = document.querySelectorAll("[data-galeria-foto]");
    miniaturas.forEach(function (mini) {
      /**
       * Actualiza la miniatura activa y realiza la transición hacia la nueva imagen principal.
       * @param {MouseEvent} evento - Evento de clic sobre la miniatura.
       */
      mini.addEventListener("click", function (evento) {
        evento.preventDefault();
        miniaturas.forEach(function (m) { m.removeAttribute("aria-current"); });
        mini.setAttribute("aria-current", "true");
        principal.classList.add("cambiando");
        window.setTimeout(function () {
          principal.src = mini.getAttribute("href");
          principal.classList.remove("cambiando");
        }, sinMovimiento ? 0 : 150);
      });
    });
  }

  // ---------- Sugerencias del buscador (autocompletar accesible) ----------
  /**
   * Inicializa el autocompletado accesible para el buscador de productos y tiendas.
   */
  function iniciarSugerencias() {
    var formulario = document.querySelector("[data-sugerencias]");
    if (!formulario || !window.fetch) {
      return;
    }
    var campo = formulario.querySelector('input[name="q"]');
    var lista = document.getElementById("sugerencias");
    var url = formulario.getAttribute("data-sugerencias");
    var ESPERA_MS = 180;
    var temporizador = null;
    var pedido = 0;
    var activa = -1;

    /**
     * Obtiene todas las opciones actualmente renderizadas en la lista de sugerencias.
     * @returns {NodeListOf<Element>} Elementos con role="option".
     */
    function opciones() { return lista.querySelectorAll('[role="option"]'); }
    /**
     * Oculta el panel de sugerencias y limpia los atributos ARIA de selección activa.
     */
    function cerrar() {
      lista.hidden = true;
      campo.setAttribute("aria-expanded", "false");
      campo.removeAttribute("aria-activedescendant");
      activa = -1;
    }
    /**
     * Marca una opción como activa de forma circular para navegación por teclado.
     * @param {number} indice - Índice objetivo dentro de las opciones visibles.
     */
    function marcar(indice) {
      var todas = opciones();
      if (!todas.length) { return; }
      activa = (indice + todas.length) % todas.length;
      todas.forEach(function (o, i) { o.setAttribute("aria-selected", i === activa ? "true" : "false"); });
      campo.setAttribute("aria-activedescendant", todas[activa].id);
      todas[activa].scrollIntoView({ block: "nearest" });
    }
    /**
     * Crea un enlace de opción accesible para el listado de autocompletado.
     * @param {string} id - Identificador único de la opción.
     * @param {string} enlace - URL de destino.
     * @param {Function} contenido - Callback encargado de poblar el nodo <a>.
     * @returns {HTMLAnchorElement} Elemento de opción construido.
     */
    function opcion(id, enlace, contenido) {
      var a = document.createElement("a");
      a.id = id;
      a.href = enlace;
      a.className = "sugerencia";
      a.setAttribute("role", "option");
      a.setAttribute("aria-selected", "false");
      contenido(a);
      return a;
    }
    /**
     * Construye el encabezado de sección dentro del desplegable de sugerencias.
     * @param {string} texto - Título de la sección (Productos o Tiendas).
     * @returns {HTMLParagraphElement} Elemento de encabezado.
     */
    function titulo(texto) {
      var t = document.createElement("p");
      t.className = "sugerencias-titulo";
      t.textContent = texto;
      return t;
    }
    // Todo se arma con textContent: los nombres nunca se interpretan como HTML
    /**
     * Renderiza los grupos de productos, tiendas y el enlace de búsqueda completa.
     * @param {{productos: Array<Object>, negocios: Array<Object>}} datos - Respuesta del servidor.
     */
    function pintar(datos) {
      lista.textContent = "";
      if (datos.productos.length) {
        lista.appendChild(titulo("Productos"));
        datos.productos.forEach(function (p, i) {
          lista.appendChild(opcion("sug-p-" + i, p.url, function (a) {
            var foto = document.createElement(p.imagen ? "img" : "span");
            foto.className = "sugerencia-foto";
            if (p.imagen) { foto.src = p.imagen; foto.alt = ""; foto.loading = "lazy"; }
            var texto = document.createElement("span");
            texto.className = "sugerencia-texto";
            var nombre = document.createElement("strong");
            nombre.textContent = p.nombre;
            var negocio = document.createElement("small");
            negocio.textContent = p.negocio;
            texto.appendChild(nombre);
            texto.appendChild(negocio);
            var precio = document.createElement("span");
            precio.className = "sugerencia-precio";
            precio.textContent = p.precio;
            a.appendChild(foto);
            a.appendChild(texto);
            a.appendChild(precio);
          }));
        });
      }
      if (datos.negocios.length) {
        lista.appendChild(titulo("Tiendas"));
        datos.negocios.forEach(function (n, i) {
          lista.appendChild(opcion("sug-n-" + i, n.url, function (a) {
            var texto = document.createElement("span");
            texto.className = "sugerencia-texto";
            var nombre = document.createElement("strong");
            nombre.textContent = n.nombre;
            texto.appendChild(nombre);
            a.appendChild(texto);
          }));
        });
      }
      lista.appendChild(opcion("sug-todo", formulario.action + "?q=" + encodeURIComponent(campo.value.trim()), function (a) {
        a.classList.add("sugerencia-todo");
        a.textContent = "Ver todos los resultados para «" + campo.value.trim() + "»";
      }));
      lista.hidden = false;
      campo.setAttribute("aria-expanded", "true");
      activa = -1;
    }
    /**
     * Consulta sugerencias al servidor descartando respuestas de peticiones obsoletas.
     */
    function buscar() {
      var q = campo.value.trim();
      if (q.length < 2) { cerrar(); return; }
      // El contador incremental evita condiciones de carrera si una respuesta lenta llega tarde
      var numero = ++pedido;
      fetch(url + "?q=" + encodeURIComponent(q), { headers: { "X-Requested-With": "XMLHttpRequest" } })
        .then(function (r) { return r.json(); })
        .then(function (datos) { if (numero === pedido) { pintar(datos); } })
        .catch(cerrar);
    }
    /**
     * Programa la búsqueda con retardo al escribir en el campo principal.
     */
    campo.addEventListener("input", function () {
      window.clearTimeout(temporizador);
      temporizador = window.setTimeout(buscar, ESPERA_MS);
    });
    /**
     * Controla navegación con flechas, Escape y Enter sobre las sugerencias desplegadas.
     * @param {KeyboardEvent} e - Evento de teclado en el campo de búsqueda.
     */
    campo.addEventListener("keydown", function (e) {
      if (lista.hidden) { return; }
      if (e.key === "ArrowDown") { e.preventDefault(); marcar(activa + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); marcar(activa - 1); }
      else if (e.key === "Escape") { cerrar(); }
      else if (e.key === "Enter" && activa >= 0) { e.preventDefault(); window.location.href = opciones()[activa].href; }
    });
    /**
     * Cierra la lista de sugerencias si el usuario hace clic fuera del formulario de búsqueda.
     * @param {MouseEvent} e - Evento de clic en el documento.
     */
    document.addEventListener("click", function (e) { if (!formulario.contains(e.target)) { cerrar(); } });
  }

  iniciarTema();
  iniciarDesplegables();
  iniciarAutoenvio();
  iniciarSugerencias();
  iniciarGaleria();
  iniciarBarra();
  iniciarTarjetas();
  iniciarAgregar();
  iniciarCantidades();
  iniciarEnvioUnico();
  iniciarEsperaPago();
})();


/* Selector moderno de categorías en el buscador */
/**
 * Sincroniza el menú de filtro por categoría con el campo oculto y envía el formulario al elegir.
 */
(function () {
  var hidden = document.getElementById("buscador-categoria");
  var menu = document.querySelector(".buscador-filtro-menu");
  if (!hidden || !menu) return;
  var texto = menu.querySelector("[data-filtro-texto]");
  var form = menu.closest("form");
  /**
   * Actualiza la categoría seleccionada, cierra el menú y envía el formulario de búsqueda.
   * @param {MouseEvent} ev - Evento de clic dentro del menú de categorías.
   */
  menu.addEventListener("click", function (ev) {
    var boton = ev.target.closest("[data-filtro-valor]");
    if (!boton) return;
    var valor = boton.getAttribute("data-filtro-valor") || "";
    hidden.value = valor;
    if (texto) texto.textContent = valor || "Todas";
    menu.querySelectorAll(".buscador-filtro-opcion").forEach(function (b) {
      b.classList.toggle("activa", b === boton);
    });
    menu.removeAttribute("open");
    if (form) form.submit();
  });
})();

/* Confirmación declarativa en formularios de la tienda */
/**
 * Solicita confirmación antes de enviar formularios de tienda con el atributo data-confirmar.
 */
(function () {
  /**
   * Intercepta el envío y cancela la acción si el usuario rechaza el diálogo de confirmación.
   * @param {SubmitEvent} ev - Evento submit delegado.
   */
  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    if (!(form instanceof HTMLFormElement)) return;
    var msg = form.getAttribute("data-confirmar");
    if (msg && !window.confirm(msg)) {
      ev.preventDefault();
    }
  });
})();


// Fase 2: feedback de carga en formularios de checkout (evita doble envío)
/**
 * Añade estado visual de carga y bloqueo de doble envío en formularios de checkout.
 */
(function () {
  /**
   * Marca el botón submit con .cargando y aria-busy para evitar envíos repetidos.
   * @param {SubmitEvent} ev - Evento submit delegado en el documento.
   */
  document.addEventListener("submit", function (ev) {
    var form = ev.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-un-envio")) return;
    var btn = ev.submitter || form.querySelector('button[type="submit"]');
    if (!btn) return;
    if (btn.classList.contains("cargando")) {
      ev.preventDefault();
      return;
    }
    btn.classList.add("cargando");
    btn.setAttribute("aria-busy", "true");
  });
})();

/**
 * Sincroniza aria-invalid con :user-invalid sin disparar errores prematuros antes de interactuar.
 */
(function () {
  var marcados = new WeakSet();

  /**
   * Actualiza aria-invalid en un control según :user-invalid respetando errores del servidor.
   * @param {Element} el - Control de formulario a evaluar.
   */
  function sincronizar(el) {
    if (!el || !el.matches || !el.matches("input, select, textarea")) return;
    if (el.type === "hidden" || el.disabled) return;
    if (el.matches(":user-invalid")) {
      el.setAttribute("aria-invalid", "true");
      marcados.add(el);
    } else if (marcados.has(el) || el.getAttribute("aria-invalid") !== "true") {
      el.setAttribute("aria-invalid", "false");
      marcados.delete(el);
    }
  }

  /**
   * Inicializa aria-invalid="false" por defecto y enfoca el primer campo con error del servidor.
   */
  function iniciar() {
    document.querySelectorAll(".campo.con-error input, .campo.con-error select, .campo.con-error textarea").forEach(function (el) {
      if (el.type !== "hidden") el.setAttribute("aria-invalid", "true");
    });
    document.querySelectorAll("input, select, textarea").forEach(sincronizar);
    var primero = document.querySelector(".campo.con-error input:not([type='hidden']), .campo.con-error select, .campo.con-error textarea");
    if (primero && (!document.activeElement || document.activeElement === document.body)) {
      primero.focus({ preventScroll: false });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
  document.addEventListener("blur", function (ev) { sincronizar(ev.target); }, true);
  document.addEventListener("input", function (ev) {
    if (ev.target && ev.target.hasAttribute && ev.target.hasAttribute("aria-invalid")) sincronizar(ev.target);
  });
  document.addEventListener("change", function (ev) { sincronizar(ev.target); }, true);
  document.addEventListener("invalid", function (ev) { sincronizar(ev.target); }, true);
  document.addEventListener("reset", function (ev) {
    window.setTimeout(function () {
      if (ev.target && ev.target.elements) {
        Array.prototype.forEach.call(ev.target.elements, sincronizar);
      }
    });
  }, true);
})();
