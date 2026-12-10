from django.db import migrations, models


def actualizar_preferencias(apps, schema_editor):
    usuario = apps.get_model("core", "Usuario")
    usuario.objects.filter(diseno="figma").update(diseno="iphone")
    usuario.objects.filter(diseno="clasico").update(diseno="figma")


def revertir_preferencias(apps, schema_editor):
    usuario = apps.get_model("core", "Usuario")
    usuario.objects.filter(diseno="figma").update(diseno="clasico")
    usuario.objects.filter(diseno="iphone").update(diseno="figma")


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0042_preferencia_diseno_usuario"),
    ]

    operations = [
        migrations.RunPython(actualizar_preferencias, revertir_preferencias),
        migrations.AlterField(
            model_name="usuario",
            name="diseno",
            field=models.CharField(
                choices=[
                    ("figma", "Figma · diseño sencillo"),
                    ("iphone", "iPhone · interfaz de main"),
                ],
                default="iphone",
                max_length=10,
                verbose_name="diseño visual",
            ),
        ),
    ]
