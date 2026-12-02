/* Inicialización temprana del tema en la consola de plataforma: traduce la preferencia global ("oscuro"/"claro") a "dark"/"light" en `data-tema`. */
(function () {
  // Lee la clave compartida con el resto de la plataforma sin fallar en contextos restringidos
  try {
    var temaGlobal = localStorage.getItem("intersoft-tema");
    if (temaGlobal === "oscuro") {
      document.documentElement.dataset.tema = "dark";
    } else if (temaGlobal === "claro") {
      document.documentElement.dataset.tema = "light";
    }
  } catch (e) {}
})();
