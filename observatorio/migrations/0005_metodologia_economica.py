from django.db import migrations, models


def campo_int(rotulo):
    return models.PositiveIntegerField(rotulo, null=True, blank=True)


class Migration(migrations.Migration):

    dependencies = [
        ('observatorio', '0004_censo_e_nivel_cnefe'),
    ]

    operations = [
        migrations.AddField('estabelecimentotrabalho', 'matriz',
                            models.BooleanField(default=True, help_text='Identificador matriz (1) ou filial (2) do arquivo de estabelecimentos.')),
        migrations.AddField('estabelecimentotrabalho', 'motivo_situacao',
                            models.CharField(blank=True, max_length=2, help_text='Código do motivo da situação cadastral (tabela Motivos da Receita).')),
        migrations.AddField('empresatrabalho', 'natureza',
                            models.CharField(blank=True, max_length=4, help_text='Natureza jurídica (código de 4 dígitos da Receita).')),
        migrations.AddField('bairro', 'mei_negocio', campo_int('MEI de negócio próprio ativos')),
        migrations.AddField('bairro', 'mei_servico', campo_int('MEI de prestação de serviço a empresas ativos')),
        migrations.AddField('bairro', 'outros_cadastros', campo_int('outros CNPJs ativos (condomínios, entidades, órgãos)')),
        migrations.AddField('bairro', 'filiais', campo_int('empresas ativas que são filiais')),
        migrations.AddField('serieempresasano', 'mei_servico', campo_int('MEI de prestação de serviço a empresas ativos')),
        migrations.AddField('serieempresasano', 'mei_desenquadradas', campo_int('saíram do MEI e seguiram ativas')),
        migrations.AddField('serieempresasano', 'saidas_encerramento', campo_int('saídas por encerramento declarado')),
        migrations.AddField('serieempresasano', 'saidas_administrativas', campo_int('saídas administrativas (de ofício, inapta, suspensa)')),
        migrations.AddField('serieempresasano', 'saidas_reorganizacao', campo_int('saídas por reorganização')),
        migrations.AddField('serieempresasano', 'outros_cadastros', campo_int('outros CNPJs ativos no fim do ano')),
        migrations.AlterField('empregobairro', 'remuneracao_media',
                              campo_int('remuneração esperada pela composição de atividades (R$)')),
        migrations.AddField('empregobairro', 'vinculos_privados', campo_int('vínculos fora da administração pública')),
        migrations.AddField('empregobairro', 'secoes', models.JSONField('vínculos por seção da CNAE', default=dict, blank=True)),
    ]
