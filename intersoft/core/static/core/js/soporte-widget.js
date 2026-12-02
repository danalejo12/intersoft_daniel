/* Widget de encuesta NPS del área de soporte: clasifica el puntaje seleccionado (detractor, pasivo o promotor) y adapta el mensaje y placeholder. */
(function () {
  var form = document.getElementById("nps-form");
  if (!form) return;

  var estado = document.getElementById("nps-estado");
  var comentario = document.getElementById("nps-comentario");
  var radios = form.querySelectorAll('input[name="puntaje"]');

  // Mensajes contextuales según la categoría NPS estándar (0-6, 7-8, 9-10)
  var mensajes = {
    detractor: "Gracias por tu sinceridad. ¿Qué deberíamos mejorar?",
    pasivo: "¡Gracias! ¿Qué nos falta para llegar al 10?",
    promotor: "¡Qué alegría! ¿Qué es lo que más valoras de InterSoft?"
  };

  radios.forEach(function (radio) {
    /**
     * Actualiza el texto de estado y la sugerencia del campo de comentario al cambiar la calificación NPS.
     */
    radio.addEventListener("change", function () {
      var val = parseInt(radio.value, 10);
      var grupo = val <= 6 ? "detractor" : val <= 8 ? "pasivo" : "promotor";
      if (estado) {
        estado.textContent = "Puntaje elegido: " + val + "/10 · " + mensajes[grupo];
      }
      if (comentario) {
        comentario.placeholder = mensajes[grupo] + " (opcional)";
      }
    });
  });
})();
