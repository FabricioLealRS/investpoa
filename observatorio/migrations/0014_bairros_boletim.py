from django.db import migrations, models


def copiar(apps, schema_editor):
    Perfil = apps.get_model('observatorio', 'PerfilUsuario')
    for p in Perfil.objects.all():
        ids = [b for b in (p.bairro_1_id, p.bairro_2_id) if b]
        if ids:
            p.bairros_boletim.add(*ids)


def voltar(apps, schema_editor):
    Perfil = apps.get_model('observatorio', 'PerfilUsuario')
    for p in Perfil.objects.all():
        ids = list(p.bairros_boletim.order_by('nome').values_list('pk', flat=True)[:2])
        p.bairro_1_id = ids[0] if ids else None
        p.bairro_2_id = ids[1] if len(ids) > 1 else None
        p.save(update_fields=['bairro_1', 'bairro_2'])


class Migration(migrations.Migration):
    dependencies = [('observatorio', '0013_inscricao_boletim')]

    operations = [
        migrations.AddField(
            model_name='perfilusuario', name='bairros_boletim',
            field=models.ManyToManyField(blank=True, help_text='Bairros do boletim: cada um ganha meia página, em quantas páginas forem precisas.', related_name='+', to='observatorio.bairro'),
        ),
        migrations.RunPython(copiar, voltar),
        migrations.RemoveField(model_name='perfilusuario', name='bairro_1'),
        migrations.RemoveField(model_name='perfilusuario', name='bairro_2'),
    ]
