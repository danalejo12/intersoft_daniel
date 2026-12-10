/* Utilidades e interacciones de interfaz para el panel ERP de InterSoft.
   Incluye efectos visuales (spotlight, ripple), feedback de envío de formularios,
   cierre de avisos, filtrado de módulos ERP, gavetas y contadores de permisos,
   control del menú lateral (dock), selector de tema y utilidades declarativas. */

/**
 * Inicializa las interacciones principales del panel ERP respetando la
 * preferencia de movimiento reducido del usuario.
 */
(() => {
  const sinAnimacion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // 1. Efecto spotlight que sigue el cursor sobre tarjetas ERP, KPIs y Roles
  if (!sinAnimacion) {
    /**
     * Registra el seguimiento del puntero sobre cada tarjeta para actualizar las coordenadas CSS.
     */
    document.querySelectorAll(".erp-modulo-card, .kpi, .rol-card").forEach((el) => {
      /**
       * Actualiza las variables CSS --mx y --my según la posición relativa del cursor.
       * @param {PointerEvent} ev - Evento de movimiento del puntero.
       */
      el.addEventListener("pointermove", (ev) => {
        const rect = el.getBoundingClientRect();
        el.style.setProperty("--mx", `${ev.clientX - rect.left}px`);
        el.style.setProperty("--my", `${ev.clientY - rect.top}px`);
      });
    });
  }

  // 2. Efecto ripple al pulsar botones y enlaces con clase .boton
  if (!sinAnimacion) {
    /**
     * Genera una onda visual (ripple) al hacer clic en botones o enlaces con clase .boton.
     * @param {MouseEvent} ev - Evento de clic en el documento.
     */
    document.addEventListener("click", (ev) => {
      const btn = ev.target.closest("button, .boton");
      // Excluye controles compactos, deshabilitados o con transición propia
      if (
        !btn ||
        btn.classList.contains("dock-salir") ||
        btn.classList.contains("mensaje-cerrar") ||
        btn.classList.contains("erp-chip") ||
        btn.classList.contains("boton-hamburguesa") ||
        btn.disabled
      ) {
        return;
      }
      // Calcula diámetro y centro de la onda respecto al botón pulsado
      const rect = btn.getBoundingClientRect();
      const diametro = Math.max(rect.width, rect.height);
      const onda = document.createElement("span");
      onda.className = "ripple-efecto";
      onda.style.width = `${diametro}px`;
      onda.style.height = `${diametro}px`;
      onda.style.left = `${ev.clientX - rect.left - diametro / 2}px`;
      onda.style.top = `${ev.clientY - rect.top - diametro / 2}px`;
      btn.querySelectorAll(".ripple-efecto").forEach((n) => n.remove());
      btn.appendChild(onda);
      window.setTimeout(() => onda.remove(), 600);
    });
  }

  // 3. Feedback de carga al enviar formularios POST (evita doble envío)
  /**
   * Marca el botón de envío como cargando en formularios POST para prevenir envíos duplicados.
   * @param {SubmitEvent} ev - Evento de envío del formulario.
   */
  document.addEventListener("submit", (ev) => {
    const form = ev.target;
    if (!(form instanceof HTMLFormElement) || ev.defaultPrevented) return;
    if ((form.method || "get").toLowerCase() !== "post") return;
    const disparador = ev.submitter || form.querySelector('button[type="submit"]:not(.dock-salir)');
    if (!disparador || disparador.classList.contains("dock-salir")) return;
    // Si ya está en proceso de envío, cancela el segundo submit
    if (disparador.classList.contains("cargando")) {
      ev.preventDefault();
      return;
    }
    disparador.classList.add("cargando");
  });

  // 4. Botón para cerrar mensajes flash informativos
  /**
   * Agrega un botón de cierre accesible a cada mensaje flash que no sea de tipo alert.
   */
  document.querySelectorAll(".mensaje").forEach((msg) => {
    if (msg.getAttribute("role") === "alert") return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "mensaje-cerrar";
    btn.setAttribute("aria-label", "Cerrar aviso");
    btn.textContent = "×";
    /**
     * Inicia la animación de salida del aviso y lo elimina del DOM al finalizar.
     */
    btn.addEventListener("click", () => {
      msg.classList.add("saliendo");
      window.setTimeout(() => msg.remove(), 240);
    });
    msg.appendChild(btn);
  });

  // 5. Filtro instantáneo por categoría y búsqueda en Gestión ERP
  const erpGrid = document.getElementById("erp-grid");
  if (erpGrid) {
    const tarjetas = Array.from(erpGrid.querySelectorAll(".erp-modulo-card"));
    const chips = Array.from(document.querySelectorAll(".erp-chip"));
    const buscador = document.getElementById("erp-buscar-modulos");
    const estadoVacio = document.getElementById("erp-sin-resultados");
    let categoriaActiva = "todas";

    /**
     * Filtra las tarjetas de módulos ERP combinando la categoría activa y el texto buscado.
     */
    const aplicarFiltro = () => {
      const q = (buscador ? buscador.value : "").trim().toLowerCase();
      let visibles = 0;
      tarjetas.forEach((card) => {
        const cat = card.dataset.categoria || "";
        const texto = (card.dataset.texto || "").toLowerCase();
        const coincideCat = categoriaActiva === "todas" || cat === categoriaActiva;
        const coincideTxt = !q || texto.includes(q);
        const mostrar = coincideCat && coincideTxt;
        card.hidden = !mostrar;
        if (mostrar) visibles += 1;
      });
      // Muestra u oculta el mensaje de estado vacío según los resultados visibles
      if (estadoVacio) estadoVacio.hidden = visibles > 0;
    };

    /**
     * Configura el cambio de categoría activa al pulsar cada chip de filtro.
     */
    chips.forEach((chip) => {
      /**
       * Activa el chip seleccionado, actualiza aria-pressed y vuelve a filtrar la cuadrícula.
       */
      chip.addEventListener("click", () => {
        chips.forEach((c) => {
          c.classList.remove("activo");
          c.setAttribute("aria-pressed", "false");
        });
        chip.classList.add("activo");
        chip.setAttribute("aria-pressed", "true");
        categoriaActiva = chip.dataset.categoria || "todas";
        aplicarFiltro();
      });
    });

    if (buscador) {
      /**
       * Ejecuta el filtrado en tiempo real mientras el usuario escribe en el buscador.
       */
      buscador.addEventListener("input", aplicarFiltro);
    }
  }

  // 6. Menú hamburguesa en cuadros de Roles y Permisos (colapsa/expande sin saturar la vista)
  /**
   * Abre o cierra la gaveta asociada a un botón de acordeón y actualiza sus atributos ARIA.
   * @param {HTMLElement} btn - Botón que controla la gaveta mediante aria-controls.
   * @param {boolean} [forzarEstado] - Estado explícito opcional (true para abrir, false para cerrar).
   */
  const alternarGaveta = (btn, forzarEstado) => {
    const idGaveta = btn.getAttribute("aria-controls");
    const gaveta = idGaveta ? document.getElementById(idGaveta) : null;
    if (!gaveta) return;
    const abrir = typeof forzarEstado === "boolean" ? forzarEstado : gaveta.hidden;
    gaveta.hidden = !abrir;
    btn.setAttribute("aria-expanded", abrir ? "true" : "false");
    const contenedor = btn.closest(".rol-card, .equipo-permiso-grupo");
    if (contenedor) {
      contenedor.classList.toggle("abierto", abrir);
    }
  };

  /**
   * Delega los clics para abrir/cerrar gavetas de roles, expandir/contraer todos y marcar módulos.
   * @param {MouseEvent} ev - Evento de clic en el documento.
   */
  document.addEventListener("click", (ev) => {
    const btnHamb = ev.target.closest("[data-hamburguesa]");
    if (btnHamb) {
      ev.preventDefault();
      alternarGaveta(btnHamb);
      return;
    }

    // Permite expandir o colapsar el grupo haciendo clic en toda la cabecera
    const cabeceraGrupo = ev.target.closest(".equipo-grupo-cabecera");
    if (cabeceraGrupo && !ev.target.closest("button")) {
      const btn = cabeceraGrupo.querySelector("[data-hamburguesa]");
      if (btn) alternarGaveta(btn);
      return;
    }

    // Expande todos si al menos uno está cerrado; de lo contrario, los contrae todos
    const btnTodos = ev.target.closest("[data-toggle-todos]");
    if (btnTodos) {
      const selector = btnTodos.dataset.toggleTodos;
      const botones = Array.from(document.querySelectorAll(selector));
      const algunoCerrado = botones.some((b) => b.getAttribute("aria-expanded") !== "true");
      botones.forEach((b) => alternarGaveta(b, algunoCerrado));
      btnTodos.textContent = algunoCerrado ? "Contraer todos" : "Expandir todos";
      return;
    }

    // Alterna la selección de todos los permisos dentro de un módulo y recalcula el contador
    const btnMarcar = ev.target.closest("[data-marcar-modulo]");
    if (btnMarcar) {
      const grupo = btnMarcar.closest(".equipo-permiso-grupo");
      if (!grupo) return;
      const checks = Array.from(grupo.querySelectorAll('input[type="checkbox"][name="permisos"]'));
      const todosMarcados = checks.every((c) => c.checked);
      checks.forEach((c) => {
        c.checked = !todosMarcados;
      });
      actualizarContadorGrupo(grupo);
    }
  });

  // 7. Contador en vivo de permisos seleccionados por módulo en Crear/Editar Rol
  /**
   * Recalcula y muestra el total de permisos seleccionados frente al total disponible en un módulo.
   * @param {HTMLElement} grupo - Contenedor del grupo de permisos del módulo.
   */
  const actualizarContadorGrupo = (grupo) => {
    const checks = Array.from(grupo.querySelectorAll('input[type="checkbox"][name="permisos"]'));
    const marcados = checks.filter((c) => c.checked).length;
    const badge = grupo.querySelector("[data-contador-permisos]");
    if (badge) {
      badge.textContent = `${marcados} / ${checks.length}`;
      badge.className = `badge ${marcados > 0 ? "info" : "neutro"}`;
    }
  };

  /**
   * Inicializa los contadores de permisos y escucha cambios en cada grupo de módulo.
   */
  document.querySelectorAll(".equipo-permiso-grupo").forEach((grupo) => {
    actualizarContadorGrupo(grupo);
    /**
     * Actualiza el contador cuando cambia cualquier checkbox del módulo.
     */
    grupo.addEventListener("change", () => actualizarContadorGrupo(grupo));
  });
})();

// Menú lateral: se superpone suavemente sin mover el contenido y solo aplica en la página actual.
/**
 * Controla la apertura y cierre del menú lateral (dock) mediante clic externo y tecla Escape.
 */
(() => {
  const boton = document.querySelector("[data-dock-expandir]");
  const dock = document.querySelector(".dock");
  if (!boton || !dock) return;
  const raiz = document.documentElement;

  /**
   * Sincroniza los atributos ARIA y el tooltip del botón según si el dock está abierto.
   */
  const pintar = () => {
    const abierto = raiz.classList.contains("dock-abierto");
    boton.setAttribute("aria-expanded", String(abierto));
    const texto = abierto ? "Contraer menú" : "Mostrar nombres del menú";
    boton.setAttribute("aria-label", texto);
    boton.title = texto;
  };

  /**
   * Alterna el estado expandido del dock al pulsar el botón controlador.
   * @param {MouseEvent} ev - Evento de clic.
   */
  boton.addEventListener("click", (ev) => {
    ev.stopPropagation();
    raiz.classList.toggle("dock-abierto");
    pintar();
  });

  /**
   * Cierra el dock si el usuario hace clic fuera de su contenedor.
   * @param {MouseEvent} ev - Evento de clic en el documento.
   */
  document.addEventListener("click", (ev) => {
    if (raiz.classList.contains("dock-abierto") && !dock.contains(ev.target)) {
      raiz.classList.remove("dock-abierto");
      pintar();
    }
  });

  /**
   * Cierra el dock al presionar la tecla Escape.
   * @param {KeyboardEvent} ev - Evento de teclado en el documento.
   */
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && raiz.classList.contains("dock-abierto")) {
      raiz.classList.remove("dock-abierto");
      pintar();
    }
  });
  pintar();
})();

// Toggle de tema Claro / Oscuro sincronizado con el Marketplace (intersoft-tema)
/**
 * Gestiona el selector de tema claro/oscuro del panel y lo persiste en localStorage.
 */
(() => {
  const btn = document.querySelector("[data-panel-tema]");
  if (!btn) return;
  const root = document.documentElement;
  const lbl = btn.querySelector("[data-panel-tema-label]");

  /**
   * Actualiza la etiqueta y el estado accesible del botón de tema.
   */
  const pintar = () => {
    const oscuro = root.getAttribute("data-tema") === "oscuro";
    btn.setAttribute("aria-pressed", String(oscuro));
    btn.setAttribute("aria-label", oscuro ? "Cambiar a tema claro" : "Cambiar a tema oscuro");
    if (lbl) lbl.textContent = oscuro ? "Oscuro" : "Claro";
  };

  /**
   * Alterna entre tema claro y oscuro y guarda la preferencia en localStorage.
   */
  btn.addEventListener("click", () => {
    const siguiente = root.getAttribute("data-tema") === "oscuro" ? "claro" : "oscuro";
    root.setAttribute("data-tema", siguiente);
    try { localStorage.setItem("intersoft-tema", siguiente); } catch (e) {}
    pintar();
  });
  pintar();
})();

// Utilidades declarativas (sin manejadores inline en HTML): auto-envío, imprimir, confirmar y deducciones ERP
/**
 * Registra manejadores delegados para atributos declarativos en el DOM del panel.
 */
(() => {
  /**
   * Envía automáticamente el formulario cuando cambia un select marcado con data-auto-enviar.
   * @param {Event} ev - Evento change en el documento.
   */
  document.addEventListener("change", (ev) => {
    const sel = ev.target.closest("select[data-auto-enviar]");
    if (sel && sel.form) sel.form.submit();
  });

  /**
   * Solicita confirmación al usuario antes de enviar formularios con atributo data-confirmar.
   * @param {SubmitEvent} ev - Evento submit en fase de captura.
   */
  document.addEventListener("submit", (ev) => {
    const form = ev.target;
    if (!(form instanceof HTMLFormElement)) return;
    const msg = form.dataset.confirmar;
    if (msg && !window.confirm(msg)) {
      ev.preventDefault();
    }
  }, true);

  /**
   * Atiende botones y enlaces declarativos de confirmación, impresión y cálculo de deducciones.
   * @param {MouseEvent} ev - Evento de clic en el documento.
   */
  document.addEventListener("click", (ev) => {
    const btnConfirm = ev.target.closest("button[data-confirmar], a[data-confirmar]");
    if (btnConfirm) {
      const msg = btnConfirm.dataset.confirmar;
      if (msg && !window.confirm(msg)) {
        ev.preventDefault();
        return;
      }
    }
    if (ev.target.closest("[data-imprimir]")) {
      window.print();
      return;
    }
    // Calcula las deducciones de nómina estándar (8%: 4% salud + 4% pensión) sobre el IBC (base + adicionales)
    if (ev.target.closest("[data-calcular-deducciones]")) {
      const base = parseFloat(document.getElementById("id_base")?.value || "0") || 0;
      const adicionales = parseFloat(document.getElementById("id_adicionales")?.value || "0") || 0;
      const ibc = base + Math.max(0, adicionales);
      const ded = document.getElementById("id_deducciones");
      if (ibc > 0 && ded) {
        ded.value = (Math.round(ibc * 0.08 * 100) / 100).toFixed(2);
      }
    }
  });

  // Garantiza acceso por teclado a regiones de tablas con desplazamiento horizontal (WCAG 2.1.1)
  const hacerTablasEnfocables = () => {
    document.querySelectorAll(".tabla-desplazable, .tabla-wrap").forEach((el) => {
      if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
    });
    document.querySelectorAll("table.tabla").forEach((tabla) => {
      if (!tabla.closest(".tabla-desplazable, .tabla-wrap") && !tabla.hasAttribute("tabindex")) {
        tabla.setAttribute("tabindex", "0");
      }
    });
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", hacerTablasEnfocables);
  } else {
    hacerTablasEnfocables();
  }

  // Sincroniza aria-invalid con :user-invalid sin anuncios prematuros al cargar (WCAG 4.1.2)
  const marcados = new WeakSet();
  const sincronizarAriaInvalido = (el) => {
    if (!el || !el.matches?.("input, select, textarea")) return;
    if (el.type === "hidden" || el.disabled) return;
    const invalido = el.matches(":user-invalid");
    if (invalido) {
      el.setAttribute("aria-invalid", "true");
      marcados.add(el);
    } else if (marcados.has(el) || el.getAttribute("aria-invalid") !== "true") {
      el.setAttribute("aria-invalid", "false");
      marcados.delete(el);
    }
  };
  const iniciarValidacionAccesible = () => {
    document.querySelectorAll(".campo.con-error :is(input, select, textarea)").forEach((el) => {
      if (el.type !== "hidden") el.setAttribute("aria-invalid", "true");
    });
    document.querySelectorAll("input, select, textarea").forEach((el) => sincronizarAriaInvalido(el));
    const primerError = document.querySelector(".campo.con-error :is(input:not([type='hidden']), select, textarea)");
    if (primerError && (!document.activeElement || document.activeElement === document.body)) {
      primerError.focus({ preventScroll: false });
    }
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciarValidacionAccesible);
  } else {
    iniciarValidacionAccesible();
  }
  document.addEventListener("blur", (ev) => sincronizarAriaInvalido(ev.target), true);
  document.addEventListener("input", (ev) => {
    if (ev.target?.hasAttribute?.("aria-invalid")) sincronizarAriaInvalido(ev.target);
  });
  document.addEventListener("change", (ev) => sincronizarAriaInvalido(ev.target), true);
  document.addEventListener("invalid", (ev) => sincronizarAriaInvalido(ev.target), true);
  document.addEventListener("reset", (ev) => {
    setTimeout(() => {
      if (ev.target?.elements) [...ev.target.elements].forEach((el) => sincronizarAriaInvalido(el));
    });
  }, true);
})();

// Menús desplegables del panel (<details data-desplegable>, como la campana de notificaciones):
// se cierran al hacer clic fuera, con Esc o al abrir otro, igual que en la tienda
(() => {
  const menus = () => document.querySelectorAll("details[data-desplegable]");
  document.addEventListener("click", (ev) => {
    menus().forEach((menu) => {
      if (menu.open && !menu.contains(ev.target)) menu.open = false;
    });
  });
  document.addEventListener("toggle", (ev) => {
    const abierto = ev.target;
    if (!(abierto instanceof HTMLDetailsElement) || !abierto.open || !abierto.hasAttribute("data-desplegable")) return;
    menus().forEach((menu) => { if (menu !== abierto) menu.open = false; });
  }, true);
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape") return;
    menus().forEach((menu) => {
      if (menu.open) {
        menu.open = false;
        menu.querySelector("summary")?.focus();
      }
    });
  });
})();
