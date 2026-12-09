"""Carrega a RAIS (MTE) de `var/fontes/rais/AAAA/`: perfil de quem trabalha, remuneração, vínculos por setor e, por bairro, vínculos, estabelecimentos
e remuneração média estimados pelo CEP do estabelecimento.

Os 7z são lidos em fluxo, sem descompactar em disco, guardando só Porto Alegre (município 431490); só o município do estabelecimento vale (vínculos que
apenas trabalham em Porto Alegre por estabelecimento de fora não entram). Nada de vínculo individual é gravado: só totais. O bairro vem do CEP
(`manage.py carregar_enderecos` e, de preferência, `carregar_cnpj` + `geocodificar` antes). Bairro que não atinge o mínimo fica "sem informação".
Uso: carregar_rais [--ano 2025]"""
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import emprego


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--ano', type=int, help='Ano-base (padrão: o mais recente em var/fontes/rais).')

    @transaction.atomic
    def handle(self, *a, **o):
        base = Path(settings.FONTES_DIR) / 'rais'
        anos = sorted((int(p.name) for p in base.iterdir() if p.name.isdigit()), reverse=True) if base.is_dir() else []
        ano = o['ano'] or (anos[0] if anos else None)
        if not ano:
            raise CommandError('Nenhuma RAIS baixada em var/fontes/rais; rode baixar_fontes rais.')
        pasta = base / str(ano)
        estab, vinc = pasta / 'RAIS_ESTAB_PUB.7z', pasta / 'RAIS_VINC_PUB_SUL.7z'
        for arq in (estab, vinc):
            if not arq.is_file():
                raise CommandError(f'{arq} não existe; rode baixar_fontes rais.')
        self.stdout.write(f'RAIS {ano}: lendo estabelecimentos…')
        self.estoque = {}
        grupos, n_estab, empregadores = emprego.ler_estabelecimentos(estab, self.estoque)
        self.stdout.write(f'  {n_estab:,} estabelecimentos de Porto Alegre, {empregadores:,} com vínculo ativo. Lendo vínculos (arquivo grande)…')
        r = emprego.ler_vinculos(vinc)
        self.stdout.write(f'  {r["lidas"]:,} linhas lidas; {r["ativos"]:,} vínculos ativos ({r["publicos"]:,} na administração pública; natureza '
                          f'{"lida do arquivo" if r["natureza_no_arquivo"] else "ausente, usada a seção O"}); {r["so_trabalho"]:,} só trabalham em Porto Alegre e foram descartados.')
        if not r['ativos']:
            raise CommandError('Nenhum vínculo ativo de Porto Alegre encontrado: layout ou município diferente do esperado.')
        secoes = list(m.Secao.objects.values_list('letra', flat=True))
        painel = emprego.montar_painel(r, n_estab, ano, secoes)
        bairros = {b.codigo: b for b in m.Bairro.objects.exclude(geom=None)}
        estimado, cobertura = emprego.estimar_bairros(grupos, r['celulas'], bairros)
        self.empregadores_grupo = emprego.empregadores_por_grupo(grupos)
        self.gravar(ano, painel, estimado, bairros, empregadores, cobertura)
        self.stdout.write(self.style.SUCCESS(
            f'RAIS {ano} gravada: {painel["ativos"]:,} vínculos, {estimado.__len__()} de {len(bairros)} bairros com estimativa.'))

    def gravar(self, ano, p, estimado, bairros, empregadores, cobertura):
        hoje = date.today()
        m.ResumoCidade.objects.update_or_create(chave='emprego', defaults={'dados': {
            'gerado_em': hoje.strftime('%d/%m/%Y'), 'ano_rais': ano, 'vinculos_ativos': p['ativos'], 'estabelecimentos': p['estabelecimentos'],
            'empregadores': empregadores, 'vinculos_publicos': p['publicos'], 'cobertura_bairros': cobertura, 'massa': p['massa']}})
        # Vínculos CLT ativos em 31/12 no Brasil, no RS e em Porto Alegre: denominador do saldo do CAGED na conjuntura comparada.
        m.ResumoCidade.objects.update_or_create(chave='estoque_clt', defaults={'dados': {'ano': ano, **self.estoque}})
        # Massa salarial mensal por seção (cidade, observada) e por bairro e seção (estimada pelo CEP e pela remuneração esperada).
        m.ResumoCidade.objects.update_or_create(chave='massa_setores', defaults={'dados': {
            letra: d['massa'] for letra, d in p['setores'].items() if d.get('massa')}})
        m.ResumoCidade.objects.update_or_create(chave='massa_bairros', defaults={'dados': {
            cod: v['massa_secoes'] for cod, v in estimado.items() if v.get('massa_secoes')}})
        m.ResumoCidade.objects.update_or_create(chave='remuneracao', defaults={'dados': p['resumo']})
        m.ResumoCidade.objects.update_or_create(chave='emprego_grupos', defaults={'dados': {
            g: {**d, 'empregadores': (self.empregadores_grupo.get(g) or [None])[0]} for g, d in p['grupos'].items()}})
        if p['resumo_privado']:
            m.ResumoCidade.objects.update_or_create(chave='remuneracao_privada', defaults={'dados': p['resumo_privado']})
        else:
            m.ResumoCidade.objects.filter(chave='remuneracao_privada').delete()
        tipos = ['sexo', 'faixa_etaria', 'escolaridade', 'tempo_emprego', 'faixas_sm', 'rem_sexo', 'rem_tempo']
        m.DistribuicaoCidade.objects.filter(tipo__in=tipos).delete()
        linhas = []
        for tipo in ('sexo', 'faixa_etaria', 'escolaridade', 'tempo_emprego'):
            linhas += [m.DistribuicaoCidade(tipo=tipo, ordem=i, rotulo=r, valor=v) for i, (r, v) in enumerate(p['perfil'][tipo])]
        linhas += [m.DistribuicaoCidade(tipo='faixas_sm', ordem=i, rotulo=r, valor=v) for i, (r, v) in enumerate(p['faixas_sm'])]
        linhas += [m.DistribuicaoCidade(tipo='rem_sexo', ordem=i, rotulo=r, valor=a, valor2=b) for i, (r, a, b) in enumerate(p['rem_sexo'])]
        linhas += [m.DistribuicaoCidade(tipo='rem_tempo', ordem=i, rotulo=r, valor=a) for i, (r, a) in enumerate(p['rem_tempo'])]
        m.DistribuicaoCidade.objects.bulk_create(linhas)
        secoes = {s.letra: s for s in m.Secao.objects.all()}
        for letra, d in p['setores'].items():
            setor, _ = m.SetorEmprego.objects.get_or_create(secao=secoes[letra])
            setor.vinculos = d.get('vinculos')
            setor.rem_vinculos, setor.rem_media, setor.rem_mediana = d.get('rem_n'), d.get('rem_media'), d.get('rem_mediana')
            setor.save()
        m.EmpregoBairro.objects.all().delete()
        m.EmpregoBairro.objects.bulk_create([
            m.EmpregoBairro(bairro=bairros[cod], ano=ano, vinculos=v['vinculos'], estabelecimentos=v['estabelecimentos'], remuneracao_media=v['media'],
                            vinculos_privados=v['privados'], secoes=v['secoes'])
            for cod, v in estimado.items()])
        m.EdicaoDados.objects.update_or_create(fonte='rais', defaults={'referencia': str(ano), 'descricao': 'Vínculos ativos em 31/12', 'gerada_em': hoje})
        cache.clear()
