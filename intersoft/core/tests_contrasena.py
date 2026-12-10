"""Mínimo y máximo de la contraseña en texto plano (LIMITE_CONTRASENA: 8 a 64 caracteres).

La columna `password` de Usuario guarda el hash, no la contraseña, y por eso no se recorta: aquí se prueba el límite
en el validador de settings, en el registro, en el equipo y en «recuperar contraseña» (HTML y servidor)."""
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase

from .forms_tienda import NuevaContrasenaForm, RegistroCompradorForm
from .models import Usuario
from .validadores import LIMITE_CONTRASENA

MINIMO, MAXIMO = LIMITE_CONTRASENA


def clave(n):
    """Contraseña aceptable (no común, sin repetir ni empezar en secuencia) de exactamente n caracteres."""
    return ("Vt9#kQ2m" + "Rz7!pL4x" * 10)[:n]


def codigos(valor):
    """Códigos de error que devuelve validate_password para `valor`."""
    try:
        validate_password(valor)
    except ValidationError as error:
        return [e.code for e in error.error_list]
    return []


class LimiteContrasenaTests(SimpleTestCase):
    def test_los_limites_son_8_y_64(self):
        self.assertEqual(LIMITE_CONTRASENA, (8, 64))

    def test_minimo_y_maximo_se_aceptan(self):
        validate_password(clave(MINIMO))
        validate_password(clave(MAXIMO))

    def test_minimo_menos_uno_y_maximo_mas_uno_se_rechazan(self):
        for n in (MINIMO - 1, MAXIMO + 1):
            self.assertIn("contrasena_longitud", codigos(clave(n)), n)

    def test_el_mensaje_dice_los_limites(self):
        with self.assertRaises(ValidationError) as error:
            validate_password(clave(MAXIMO + 1))
        self.assertIn(f"entre {MINIMO} y {MAXIMO}", " ".join(error.exception.messages))

    def test_el_hash_cabe_en_la_columna_de_128(self):
        # El hash de la contraseña más larga sigue cabiendo en Usuario.password
        largo = len(make_password(clave(MAXIMO)))
        self.assertLessEqual(largo, Usuario._meta.get_field("password").max_length)


class FormulariosConLimiteTests(TestCase):
    def datos_registro(self, contrasena):
        return {
            "first_name": "Ana", "last_name": "Pérez", "email": "ana.limite@gmail.com",
            "password1": contrasena, "password2": contrasena, "acepta_datos": True, "mayor_edad": True,
        }

    def test_registro_pone_minlength_y_maxlength(self):
        html = str(RegistroCompradorForm()["password1"])
        self.assertIn(f'minlength="{MINIMO}"', html)
        self.assertIn(f'maxlength="{MAXIMO}"', html)

    def test_registro_acepta_64_y_rechaza_65_en_password1(self):
        self.assertTrue(RegistroCompradorForm(self.datos_registro(clave(MAXIMO))).is_valid())
        form = RegistroCompradorForm(self.datos_registro(clave(MAXIMO + 1)))
        self.assertFalse(form.is_valid())
        self.assertIn("password1", form.errors)

    def test_recuperar_contrasena_pone_limites_y_los_valida(self):
        usuario = Usuario.objects.create_user(
            username="limite@test.co", email="limite@test.co", password=clave(12),
            first_name="Ana", last_name="Pérez",
        )
        html = str(NuevaContrasenaForm(usuario)["new_password1"])
        self.assertIn(f'maxlength="{MAXIMO}"', html)
        self.assertIn(f'minlength="{MINIMO}"', html)
        largo = clave(MAXIMO + 1)
        form = NuevaContrasenaForm(usuario, {"new_password1": largo, "new_password2": largo})
        self.assertFalse(form.is_valid())
