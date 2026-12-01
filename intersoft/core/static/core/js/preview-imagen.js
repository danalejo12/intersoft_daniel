/* Vista previa inmediata de imágenes seleccionadas en formularios de productos, logos o banners mediante FileReader. */
(function () {
  // Inicializa cada bloque declarado con `data-preview-imagen` y sus IDs asociados en dataset
  document.querySelectorAll("[data-preview-imagen]").forEach(function (cfg) {
    var input = document.getElementById(cfg.dataset.previewInput || "");
    var preview = document.getElementById(cfg.dataset.previewTarget || "");
    var nombre = document.getElementById(cfg.dataset.previewNombre || "");
    var alt = cfg.dataset.previewAlt || "Vista previa";
    if (!input || !preview || !nombre) return;

    /**
     * Lee el archivo seleccionado por el usuario y actualiza el nombre y la miniatura en el DOM.
     */
    input.addEventListener("change", function () {
      var archivo = input.files && input.files[0];
      if (!archivo) return;
      nombre.textContent = archivo.name;
      var lector = new FileReader();
      // Construye la etiqueta <img> usando createElement para evitar inyección en atributos
      lector.onload = function (ev) {
        preview.innerHTML = "";
        var img = document.createElement("img");
        img.src = ev.target.result;
        img.alt = alt;
        preview.appendChild(img);
      };
      lector.readAsDataURL(archivo);
    });
  });
})();
