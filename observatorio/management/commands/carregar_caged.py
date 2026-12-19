"""Carrega o Novo CAGED (MTE) de `var/fontes/caged/`: admissões e desligamentos de Porto Alegre por mês e, nos últimos 12 meses, por setor.

Os 7z mensais são lidos em fluxo, sem descompactar em disco, guardando só o município 431490. MOV e FOR (declarações fora do prazo) somam; EXC (exclusões)
retira a movimentação original. Meses com poucos registros (início incompleto da série) ficam de fora. O saldo conta movimentações, não estoque de empregos.
Guarda também admissões e desligamentos por seção em todos os meses (setores_mensal). Também guarda, nos últimos 12 meses, admissões e desligamentos por grupo da CNAE e o salário mediano de admissão (cidade, seção e grupo;
sem trabalho intermitente; mediana só com 30 admissões ou mais). Nos mesmos 12 meses, admissões, desligamentos e salário mediano de admissão
por ocupação (CBO 2002) de Porto Alegre. Para a conjuntura comparada, soma também o saldo mensal do RS e do Brasil (o arquivo é nacional).
Para o boletim de conjuntura de qualquer mês, guarda também, para cada mês com 12 meses de dados (caged_janelas), a janela dos 12 meses até ele: salário mediano
de admissão (cidade e seção) e as ocupações; e a mediana de admissão de cada mês (salario_mensal). Só totais são gravados. Uso: carregar_caged (ou atualizar_caged, que também regrava os arquivos de dados)"""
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
MAX_OCUPACOES = 60


class Command(BaseCommand):
    help = __doc__

    @transaction.atomic
    def handle(self, *a, **o):
        pasta = Path(settings.FONTES_DIR) / 'caged'
        arquivos = sorted(p for p in pasta.glob('CAGED*.7z') if re.fullmatch(r'CAGED(MOV|FOR|EXC)\d{6}\.7z', p.name)) if pasta.is_dir() else []
        if not arquivos:
            raise CommandError('Nenhum arquivo CAGED em var/fontes/caged; rode baixar_fontes caged.')
        total = defaultdict(int)  # (mês, seção, grupo, saldo) → movimentações
        salarios = {}  # (mês, seção, grupo) → salários de admissão
        extra = {}  # saldo do RS e do Brasil por mês; ocupações (CBO) de Porto Alegre
        for arq in arquivos:
            tipo = arq.name[5:8]
            for chave, n in emprego.ler_caged(arq, tipo, salarios, extra).items():
                total[chave] += n
            self.stdout.write(f'  {arq.name}')
        por_mes = defaultdict(lambda: [0, 0])
        mov_mes = defaultdict(int)
        for (mes, secao, grupo, saldo), n in total.items():
            mov_mes[mes] += n
        meses = sorted(mes for mes, n in mov_mes.items() if n >= MIN_MOVIMENTOS_MES)
        ultimos = set(meses[-12:])
        setores = defaultdict(lambda: [0, 0])
        grupos = defaultdict(lambda: [0, 0])
        for (mes, secao, grupo, saldo), n in total.items():
            if mes not in meses:
                continue
            por_mes[mes][0 if saldo == 1 else 1] += n
            if mes in ultimos:
                setores[secao][0 if saldo == 1 else 1] += n
                if grupo.isdigit():
                    grupos[grupo][0 if saldo == 1 else 1] += n
        # Admissões e desligamentos por seção em cada mês (para o boletim de qualquer mês, não só o mais recente).
        setores_mensal = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        for (mes, secao, grupo, saldo), n in total.items():
            if mes in meses:
                setores_mensal[secao][f'{mes[:4]}-{mes[4:]}'][0 if saldo == 1 else 1] += n
        sal_secao, sal_grupo, sal_cidade = defaultdict(list), defaultdict(list), []
        for (mes, secao, grupo), v in salarios.items():
            if mes in ultimos:
                sal_secao[secao] += v
                sal_grupo[grupo] += v
                sal_cidade += v
        mediana = lambda v: round(emprego.percentil(sorted(v), .5)) if len(v) >= emprego.MIN_VINCULOS else None
        m.ResumoCidade.objects.update_or_create(chave='caged_setores', defaults={'dados': {
            'inicio': f'{meses[-12][:4]}-{meses[-12][4:]}' if len(meses) >= 12 else None, 'fim': f'{meses[-1][:4]}-{meses[-1][4:]}' if meses else None,
            'salario_admissao_cidade': mediana(sal_cidade),
            'salario_admissao_secao': {k: mediana(v) for k, v in sal_secao.items() if mediana(v) is not None},
            'grupos': {g: [adm, des, mediana(sal_grupo.get(g, []))] for g, (adm, des) in grupos.items()},
            'setores_mensal': {s: dict(v) for s, v in setores_mensal.items()}}})
        # Ocupações (CBO 2002) que mais contrataram nos últimos 12 meses em Porto Alegre.
        cbo = defaultdict(lambda: [0, 0])
        for (mes, ocup, saldo), n in extra.get('cbo', {}).items():
            if mes in ultimos:
                cbo[ocup][0 if saldo == 1 else 1] += n
        sal_cbo = defaultdict(list)
        for (mes, ocup), v in extra.get('cbo_sal', {}).items():
            if mes in ultimos:
                sal_cbo[ocup] += v
        ocupacoes = sorted(([o, adm, des, mediana(sal_cbo.get(o, []))] for o, (adm, des) in cbo.items()), key=lambda x: -x[1])
        # Todas as ocupações, para a Rê responder sobre qualquer profissão (a página usa só as primeiras, acima).
        m.ResumoCidade.objects.update_or_create(chave='caged_ocupacoes_todas', defaults={'dados': {
            'inicio': f'{meses[-12][:4]}-{meses[-12][4:]}' if len(meses) >= 12 else None, 'fim': f'{meses[-1][:4]}-{meses[-1][4:]}' if meses else None,
            'ocupacoes': ocupacoes}})
        grandes = defaultdict(lambda: [0, 0])
        for o, (adm, des) in cbo.items():
            grandes[o[0]][0] += adm
            grandes[o[0]][1] += des
        m.ResumoCidade.objects.update_or_create(chave='caged_ocupacoes', defaults={'dados': {
            'inicio': f'{meses[-12][:4]}-{meses[-12][4:]}' if len(meses) >= 12 else None, 'fim': f'{meses[-1][:4]}-{meses[-1][4:]}' if meses else None,
            'ocupacoes': ocupacoes[:MAX_OCUPACOES], 'n_ocupacoes': len(ocupacoes),
            'grandes_grupos': {g: v for g, v in sorted(grandes.items())}}})
        _gravar_janelas(meses, salarios, extra, mediana)
        # Saldo mensal de Porto Alegre, do RS e do Brasil (mesmos meses e mesmas regras de MOV, FOR e EXC).
        uf = extra.get('uf', {})
        saldo = lambda esc, mes: uf.get((mes, esc, 1), 0) - uf.get((mes, esc, -1), 0)
        m.ResumoCidade.objects.update_or_create(chave='caged_comparacao', defaults={'dados': {
            'meses': [f'{x[:4]}-{x[4:]}' for x in meses], 'poa': [por_mes[x][0] - por_mes[x][1] for x in meses],
            'rs': [saldo('rs', x) for x in meses], 'br': [saldo('br', x) for x in meses]}})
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


def _ym(mes):
    return f'{mes[:4]}-{mes[4:]}'


def _gravar_janelas(meses, salarios, extra, mediana):
    """Janela de 12 meses até cada mês: salário mediano de admissão (cidade e seção), ocupações (as MAX_OCUPACOES que mais admitiram) e grandes grupos.
    Também a mediana de admissão de cada mês, para a linha do tempo dos salários."""
    sal_mes_secao = defaultdict(lambda: defaultdict(list))
    for (mes, secao, grupo), v in salarios.items():
        sal_mes_secao[mes][secao] += v
    cbo_mes = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for (mes, ocup, saldo), n in extra.get('cbo', {}).items():
        cbo_mes[mes][ocup][0 if saldo == 1 else 1] += n
    sal_cbo_mes = extra.get('cbo_sal', {})
    mensal = {}
    for mes in meses:
        todos = [x for v in sal_mes_secao[mes].values() for x in v]
        mensal[_ym(mes)] = mediana(todos)
    janelas = {}
    for i in range(11, len(meses)):
        jan = meses[i - 11:i + 1]
        cidade, por_secao = [], defaultdict(list)
        cbo, sal_cbo = defaultdict(lambda: [0, 0]), defaultdict(list)
        for mes in jan:
            for secao, v in sal_mes_secao[mes].items():
                por_secao[secao] += v
                cidade += v
            for ocup, (adm, des) in cbo_mes[mes].items():
                cbo[ocup][0] += adm
                cbo[ocup][1] += des
        for (mes, ocup), v in sal_cbo_mes.items():
            if mes in jan:
                sal_cbo[ocup] += v
        ocupacoes = sorted(([o, adm, des, mediana(sal_cbo.get(o, []))] for o, (adm, des) in cbo.items()), key=lambda x: -x[1])
        grandes = defaultdict(lambda: [0, 0])
        for o, (adm, des) in cbo.items():
            grandes[o[0]][0] += adm
            grandes[o[0]][1] += des
        janelas[_ym(meses[i])] = {
            'inicio': _ym(jan[0]), 'salario_cidade': mediana(cidade),
            'salario_secao': {k: mediana(v) for k, v in por_secao.items() if mediana(v) is not None},
            'ocupacoes': ocupacoes[:MAX_OCUPACOES], 'n_ocupacoes': len(ocupacoes),
            'grandes_grupos': {g: v for g, v in sorted(grandes.items())}}
    m.ResumoCidade.objects.update_or_create(chave='caged_janelas', defaults={'dados': {'janelas': janelas, 'salario_mensal': mensal}})
