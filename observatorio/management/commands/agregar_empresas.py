"""Transforma as tabelas de trabalho em agregados por bairro e grava nas tabelas do site (mapa e panorama das empresas).

Atualiza só o que vem do CNPJ (empresas ativas, tipos de negócio, porte, seções, atividades, aberturas, idade, série anual com saídas por
motivo, série mensal da cidade, sobrevivência por coorte, capital social) e os setores da cidade (grupo da CNAE: série anual e sobrevivência).
População, renda e emprego não mudam. Sem estabelecimentos carregados, não faz nada. Uso: agregar_empresas"""
from datetime import date

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import agregacao


class Command(BaseCommand):
    help = __doc__

    @transaction.atomic
    def handle(self, *a, **o):
        competencias = list(m.EstabelecimentoTrabalho.objects.order_by().values_list('competencia', flat=True).distinct())
        if not competencias:
            raise CommandError('Sem estabelecimentos carregados (rode carregar_cnpj e geocodificar).')
        competencia = competencias[0]
        sem_bairro = m.EstabelecimentoTrabalho.objects.filter(bairro_codigo='').count()
        if sem_bairro == m.EstabelecimentoTrabalho.objects.count():
            raise CommandError('Nenhum estabelecimento com bairro: rode geocodificar antes.')
        bairros = {b.codigo: b for b in m.Bairro.objects.all()}

        por_bairro, resumo, por_cnae, perfil_setorial = agregacao.agregar_mapa(competencia)
        for cod, b in bairros.items():
            d = por_bairro.get(cod)
            b.ativas = d['ativas'] if d else 0
            b.aberturas_12m = d['aberturas_12m'] if d else 0
            b.idade_media_empresas = round(d['soma_idade'] / d['com_inicio'], 1) if d and d['com_inicio'] else None
            b.portes = {str(k): v for k, v in d['portes'].items()} if d else {}
            b.secoes = dict(d['secoes']) if d else {}
            b.atividades_top = d['atividades'].most_common(5) if d else []
            b.mei_negocio = d['mei_negocio'] if d else 0
            b.mei_servico = d['mei_servico'] if d else 0
            b.outros_cadastros = d['outros'] if d else 0
            b.filiais = d['filiais'] if d else 0
        m.EmpresasBairroAtividade.objects.all().delete()
        atividades = {x.codigo: x for x in m.Atividade.objects.all()}
        linhas = []
        for cod, cnaes in por_cnae.items():
            for cnae, n in cnaes.items():
                if cnae not in atividades:
                    atividades[cnae] = m.Atividade.objects.create(codigo=cnae, descricao='Sem descrição na tabela da CNAE')
                linhas.append(m.EmpresasBairroAtividade(bairro=bairros[cod], atividade=atividades[cnae], ativas=n))
        m.EmpresasBairroAtividade.objects.bulk_create(linhas, batch_size=5000)
        m.ResumoCidade.objects.update_or_create(chave='perfil_cnpj_bairro_setor', defaults={'dados': {
            'competencia': competencia,
            'colunas': ['bairro', 'grupo_cnae', 'regime', 'porte', 'estabelecimentos'],
            'porte': {'0': 'Não informado', '2': 'Microempresa', '3': 'Empresa de pequeno porte', '4': 'Demais'},
            'linhas': [[*chave, n] for chave, n in sorted(perfil_setorial.items())],
        }})

        B, meta, grupos = agregacao.agregar_panorama(competencia)
        m.SerieEmpresasAno.objects.all().delete()
        serie = []
        for cod, b in bairros.items():
            x = B[cod]
            b.pan_idade, b.pan_portes, b.pan_secoes = x['idade'], x['portes'], x['secoes']
            b.pan_idade_media, b.capital_mediano, b.capital_ajustado = x['idade_media'], x['cap_med'], x['cap_aj']
            for i, ano in enumerate(meta['anos']):
                serie.append(m.SerieEmpresasAno(bairro=b, ano=ano, ativas=x['est'][i], aberturas=x['ab'][i], saidas=x['sai'][i], mei=x['mei'][i],
                                                mei_aberturas=x['mei_ab'][i], mei_saidas=x['mei_sai'][i], simples=x['sn'][i],
                                                mei_servico=x['mei_srv'][i], mei_desenquadradas=x['mei_desenq'][i],
                                                saidas_encerramento=x['sai_enc'][i], saidas_administrativas=x['sai_adm'][i],
                                                saidas_reorganizacao=x['sai_reorg'][i], outros_cadastros=x['outros'][i]))
            b.save(update_fields=['ativas', 'aberturas_12m', 'idade_media_empresas', 'portes', 'secoes', 'atividades_top', 'mei_negocio',
                                  'mei_servico', 'outros_cadastros', 'filiais', 'pan_idade',
                                  'pan_portes', 'pan_secoes', 'pan_idade_media', 'capital_mediano', 'capital_ajustado'])
        m.SerieEmpresasAno.objects.bulk_create(serie)

        mapa = m.ResumoCidade.objects.get(chave='mapa')
        mapa.dados = {**mapa.dados, **resumo, 'gerado_em': date.today().isoformat()}
        mapa.save()
        m.ResumoCidade.objects.update_or_create(chave='setores', defaults={'dados': {'competencia': competencia, 'anos': meta['anos'],
                                                                                      'horizontes': list(agregacao.SOBREVIVENCIA_ANOS),
                                                                                      'grupos': grupos}})
        pan = m.ResumoCidade.objects.get(chave='panorama')
        pan.dados = {**pan.dados, **meta, 'gerado_em': date.today().strftime('%d/%m/%Y')}
        pan.save()
        m.EdicaoDados.objects.update_or_create(fonte='cnpj', defaults={'referencia': competencia, 'descricao': 'Empresas ativas, séries anual e mensal',
                                                                       'gerada_em': date.today()})
        cache.clear()
        self.stdout.write(self.style.SUCCESS(
            f'{competencia}: {resumo["total_ativas"]:,} empresas ativas ({resumo["ativas_sem_bairro"]:,} sem bairro) de {resumo["total_cadastros"]:,} CNPJs ativos; {len(linhas):,} linhas bairro×atividade; '
            f'{len(serie):,} linhas de série.'))
