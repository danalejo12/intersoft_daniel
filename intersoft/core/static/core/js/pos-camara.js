/* Escáner de códigos de barras y QR mediante cámara web y BarcodeDetector para el buscador del punto de venta (POS). */
(function () {
  var btnAbrir = document.getElementById("pos-escanear-camara");
  var dialogo = document.getElementById("pos-camara-dialogo");
  var video = document.getElementById("pos-camara-video");
  var estado = document.getElementById("pos-camara-estado");
  var btnCerrar = document.getElementById("pos-camara-cerrar");
  var inputBuscar = document.getElementById("pos-buscar");

  if (!btnAbrir || !dialogo || !video || !inputBuscar) return;

  var streamActivo = null;
  var escaneando = false;
  var ultimoTick = 0;

  /**
   * Detiene el ciclo de detección y libera todas las pistas de video activas de la cámara.
   * @returns {void}
   */
  function detenerCamara() {
    escaneando = false;
    if (streamActivo) {
      streamActivo.getTracks().forEach(function (t) { t.stop(); });
      streamActivo = null;
    }
    video.srcObject = null;
  }

  /**
   * Detiene la cámara y cierra el diálogo modal del escáner si está abierto.
   * @returns {void}
   */
  function cerrar() {
    detenerCamara();
    if (dialogo.open) dialogo.close();
  }

  /**
   * Abre el modal, solicita permiso de cámara trasera e inicia el bucle de detección con BarcodeDetector.
   * @returns {Promise<void>}
   */
  async function iniciarEscaneo() {
    if (!dialogo.open) dialogo.showModal();
    // Verifica disponibilidad de getUserMedia (requiere contexto seguro HTTPS o localhost)
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (estado) estado.textContent = "Este navegador o conexión no permite usar la cámara (requiere HTTPS).";
      return;
    }

    if (estado) estado.textContent = "Abriendo cámara…";
    try {
      streamActivo = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false
      });
      video.srcObject = streamActivo;
      await video.play();
    } catch (err) {
      if (estado) estado.textContent = "No se pudo acceder a la cámara. Revisa los permisos del navegador.";
      return;
    }

    // Valida soporte nativo de la API BarcodeDetector en el navegador
    if (!("BarcodeDetector" in window)) {
      if (estado) estado.textContent = "Cámara activa, pero este navegador no soporta detección automática de códigos (usa Chrome/Edge en Android).";
      return;
    }

    var detector = new window.BarcodeDetector({
      formats: ["ean_13", "ean_8", "code_128", "code_39", "upc_a", "upc_e", "qr_code"]
    });
    escaneando = true;
    if (estado) estado.textContent = "Apunta el código de barras dentro del recuadro…";

    /**
     * Bucle animado limitado (~180 ms entre lecturas) que detecta códigos y los envía al buscador del POS.
     * @param {number} ahora - Marca de tiempo provista por `requestAnimationFrame`.
     * @returns {Promise<void>}
     */
    async function ciclo(ahora) {
      if (!escaneando) return;
      if (ahora - ultimoTick >= 180 && video.readyState >= 2) {
        ultimoTick = ahora;
        try {
          var codigos = await detector.detect(video);
          if (codigos && codigos.length > 0 && codigos[0].rawValue) {
            var valor = codigos[0].rawValue.trim();
            cerrar();
            // Simula escritura y Enter sobre el campo de búsqueda para disparar la adición al carrito
            inputBuscar.value = valor;
            inputBuscar.focus();
            inputBuscar.dispatchEvent(new Event("input", { bubbles: true }));
            inputBuscar.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
            return;
          }
        } catch (e) {}
      }
      window.requestAnimationFrame(ciclo);
    }
    window.requestAnimationFrame(ciclo);
  }

  /** Inicia la cámara y el escaneo al pulsar el botón del POS. */
  btnAbrir.addEventListener("click", iniciarEscaneo);
  /** Cierra el modal y apaga la cámara al pulsar el botón cerrar. */
  if (btnCerrar) btnCerrar.addEventListener("click", cerrar);
  /** Garantiza liberar la cámara si el usuario cierra el diálogo con Escape. */
  dialogo.addEventListener("close", detenerCamara);
})();
