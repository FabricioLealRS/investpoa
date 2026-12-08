"""Carrega o Novo CAGED (MTE) de `var/fontes/caged/`: admissões e desligamentos de Porto Alegre por mês e, nos últimos 12 meses, por setor.

Os 7z mensais são lidos em fluxo, sem descompactar em disco, guardando só o município 431490. MOV e FOR (declarações fora do prazo) somam; EXC (exclusões)
retira a movimentação original. Meses com poucos registros (início incompleto da série) ficam de fora. O saldo conta movimentações, não estoque de empregos.
Só totais são gravados. Uso: carregar_caged"""
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import emprego

MIN_MOVIMENTOS_MES = 5000


class Command(BaseCommand):
    help = __doc__

    @transaction.atomic
    def handle(self, *a, **o):
        pasta = Path(settings.FONTES_DIR) / 'caged'
        arquivos = sorted(p for p in pasta.glob('CAGED*.7z') if re.fullmatch(r'CAGED(MOV|FOR|EXC)\d{6}\.7z', p.name)) if pasta.is_dir() else []
        if not arquivos:
            raise CommandError('Nenhum arquivo CAGED em var/fontes/caged; rode baixar_fontes caged.')
        total = defaultdict(int)  # (mês, seção, saldo) → movimentações
        for arq in arquivos:
            tipo = arq.name[5:8]
            for chave, n in emprego.ler_caged(arq, tipo).items():
                total[chave] += n
            self.stdout.write(f'  {arq.name}')
        por_mes = defaultdict(lambda: [0, 0])
        mov_mes = defaultdict(int)
        for (mes, secao, saldo), n in total.items():
            mov_mes[mes] += n
        meses = sorted(mes for mes, n in mov_mes.items() if n >= MIN_MOVIMENTOS_MES)
        ultimos = set(meses[-12:])
        setores = defaultdict(lambda: [0, 0])
        for (mes, secao, saldo), n in total.items():
            if mes not in meses:
                continue
            por_mes[mes][0 if saldo == 1 else 1] += n
            if mes in ultimos:
                setores[secao][0 if saldo == 1 else 1] += n
        m.MovimentoCaged.objects.all().delete()
        m.MovimentoCaged.objects.bulk_create([m.MovimentoCaged(mes=f'{x[:4]}-{x[4:]}', admissoes=por_mes[x][0], desligamentos=por_mes[x][1]) for x in meses])
        secoes = {s.letra: s for s in m.Secao.objects.all()}
        m.SetorEmprego.objects.update(caged_admissoes_12m=None, caged_desligamentos_12m=None)
        for letra, (adm, desl) in setores.items():
            if letra in secoes:
                se, _ = m.SetorEmprego.objects.get_or_create(secao=secoes[letra])
                se.caged_admissoes_12m, se.caged_desligamentos_12m = adm, desl
                se.save()
        m.EdicaoDados.objects.update_or_create(fonte='caged', defaults={
            'referencia': f'{meses[-1][:4]}-{meses[-1][4:]}' if meses else '', 'descricao': 'Admissões e desligamentos por mês', 'gerada_em': date.today()})
        cache.clear()
        self.stdout.write(self.style.SUCCESS(f'{len(meses)} meses ({meses[0]} a {meses[-1]}).' if meses else 'Nenhum mês com registros suficientes.'))
