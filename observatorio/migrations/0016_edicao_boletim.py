from django.db import migrations, models

INICIO = '2026-01'


def trazer_enviadas(apps, schema_editor):
    """Edições já enviadas (com conteúdo guardado) passam a ser edições publicadas, desde 01/2026."""
    Envio = apps.get_model('observatorio', 'BoletimEnvio')
    Edicao = apps.get_model('observatorio', 'EdicaoBoletim')
    for e in Envio.objects.exclude(conteudo={}).filter(concluido_em__isnull=False).order_by('iniciado_em'):
        mes = (e.conteudo or {}).get('ref_caged') or ''
        if len(mes) == 7 and mes >= INICIO:
            Edicao.objects.update_or_create(mes=mes, defaults={'conteudo': {**e.conteudo, 'mes': mes, 'assunto': e.assunto}})


class Migration(migrations.Migration):
    dependencies = [('observatorio', '0015_execucao_reprocessar')]

    operations = [
        migrations.CreateModel(
            name='EdicaoBoletim',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mes', models.CharField(help_text='AAAA-MM do mês a que os dados se referem.', max_length=7, unique=True)),
                ('conteudo', models.JSONField(default=dict)),
                ('publicada_em', models.DateTimeField(auto_now_add=True)),
                ('atualizada_em', models.DateTimeField(auto_now=True)),
            ],
            options={'verbose_name': 'edição do boletim', 'verbose_name_plural': 'edições do boletim', 'ordering': ['-mes']},
        ),
        migrations.RunPython(trazer_enviadas, migrations.RunPython.noop),
    ]
