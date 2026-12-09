"""Aberturas de estabelecimentos por mês em Porto Alegre, no RS e no Brasil, a partir dos arquivos nacionais do CNPJ que já estão em
`var/fontes/cnpj/AAAA-MM/` (Estabelecimentos0-9.zip). Não baixa nada.

Para comparar os três recortes com a mesma regra, conta todos os estabelecimentos (matriz e filiais, qualquer natureza jurídica), pela data de
início de atividade, e os estabelecimentos ativos na edição. Por isso os números de Porto Alegre daqui são maiores que os de "empresas" do resto
do site, que deixam de fora condomínios, entidades, órgãos públicos e holdings. Grava só contagens, em panorama.comparacao.
Uso: comparar_aberturas [--competencia AAAA-MM]"""
import zipfile
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from observatorio import models as m

UF, RECEITA = b'RS', b'8801'
ANO_INICIAL = 2019
# Posições no arquivo de estabelecimentos da Receita (separador ";" com aspas).
SITUACAO, DATA_INICIO, COL_UF, COL_MUNICIPIO = 5, 10, 19, 20
ATIVA = b'02'


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--competencia', help='Edição AAAA-MM (padrão: a mais recente em var/fontes/cnpj).')

    def handle(self, *a, **o):
        base = Path(settings.FONTES_DIR) / 'cnpj'
        edicoes = sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
        comp = o['competencia'] or (edicoes[-1] if edicoes else None)
        arquivos = sorted((base / comp).glob('Estabelecimentos*.zip')) if comp else []
        if not arquivos:
            raise CommandError('Sem Estabelecimentos*.zip em var/fontes/cnpj; nada é baixado por este comando.')
        ano, mes = (int(x) for x in comp.split('-'))
        meses = [f'{a}-{mm:02d}' for a in range(ANO_INICIAL, ano + 1) for mm in range(1, 13) if (a, mm) <= (ano, mes)]
        idx = {x.replace('-', '').encode(): i for i, x in enumerate(meses)}
        ab = {k: [0] * len(meses) for k in ('br', 'rs', 'poa')}
        ativos = defaultdict(int)
        linhas = 0
        for arq in arquivos:
            with zipfile.ZipFile(arq) as z:
                with z.open(z.namelist()[0]) as f:
                    for linha in f:
                        c = linha.split(b'";"')
                        if len(c) < 21:
                            continue
                        linhas += 1
                        rs = c[COL_UF] == UF
                        poa = rs and c[COL_MUNICIPIO] == RECEITA
                        if c[SITUACAO] == ATIVA:
                            ativos['br'] += 1
                            if rs:
                                ativos['rs'] += 1
                                if poa:
                                    ativos['poa'] += 1
                        i = idx.get(c[DATA_INICIO][:6])
                        if i is not None:
                            ab['br'][i] += 1
                            if rs:
                                ab['rs'][i] += 1
                                if poa:
                                    ab['poa'][i] += 1
            self.stdout.write(f'  {arq.name}: {linhas:,} linhas até aqui')
        pan = m.ResumoCidade.objects.get(chave='panorama')
        pan.dados = {**pan.dados, 'comparacao': {'competencia': comp, 'meses': meses, 'aberturas': ab, 'ativos': dict(ativos),
                                                 'gerado_em': date.today().strftime('%d/%m/%Y')}}
        pan.save()
        cache.clear()
        self.stdout.write(self.style.SUCCESS(
            f'{comp}: {linhas:,} estabelecimentos lidos; ativos BR {ativos["br"]:,}, RS {ativos["rs"]:,}, Porto Alegre {ativos["poa"]:,}.'))
