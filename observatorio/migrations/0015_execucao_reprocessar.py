from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('observatorio', '0014_bairros_boletim')]

    operations = [
        migrations.AddField(
            model_name='execucaodados', name='reprocessar',
            field=models.BooleanField(default=False, help_text='Refaz a carga da edição que já está no ar (só o cadastro CNPJ).'),
        ),
    ]
