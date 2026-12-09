"""Grava, por bairro, o que a página "Bairros" usa além do que já está no banco: faixas de idade dos moradores e massa de renda (Censo 2022)
e quantos endereços de cada tipo o Cadastro Nacional de Endereços para Fins Estatísticos (CNEFE, Censo 2022) registra no bairro
(domicílios, comércio e serviços, escolas, saúde, templos).

Lê arquivos que já estão em `var/fontes/` (não baixa nada): demografia do Censo (`var/fontes/censo`) e o CNEFE de Porto Alegre
(`var/fontes/cnefe`). O bairro de cada setor censitário vem do código de bairro do IBGE no arquivo básico do Censo, e a massa de renda
(responsáveis × renda média) do arquivo de renda do responsável. O endereço do CNEFE entra no bairro do seu setor censitário; só quando o setor não está na malha de 2022 usa a coordenada do endereço dentro do polígono do bairro.
Só contagens por bairro são gravadas: nenhum endereço, coordenada ou nome sai daqui.
Uso: carregar_potencial"""
import csv
import io
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao.ibge_csv import numero, registros_poa

# Demografia do Censo 2022: V01031 a V01041 = pessoas de 0-4, 5-9, 10-14, 15-19, 20-24, 25-29, 30-39, 40-49, 50-59, 60-69 e 70+ anos.
FAIXAS = (('0 a 14 anos', ('V01031', 'V01032', 'V01033')), ('15 a 29 anos', ('V01034', 'V01035', 'V01036')),
          ('30 a 59 anos', ('V01037', 'V01038', 'V01039')), ('60 anos ou mais', ('V01040', 'V01041')))
# CNEFE, campo COD_ESPECIE.
ESPECIES = {'1': 'domicilios', '2': 'domicilios', '4': 'ensino', '5': 'saude', '6': 'comercio', '8': 'religioso'}


class Command(BaseCommand):
    help = __doc__

    def arquivo(self, pasta, prefixo):
        achados = sorted((Path(settings.FONTES_DIR) / pasta).glob(f'{prefixo}*.zip'))
        if not achados:
            raise CommandError(f'Arquivo {prefixo}* não encontrado em var/fontes/{pasta}.')
        return achados[-1]

    @transaction.atomic
    def handle(self, *a, **o):
        codigos = set(m.Bairro.objects.values_list('codigo', flat=True))
        setores = {}  # setor censitário -> código do bairro
        for r in registros_poa(self.arquivo('censo', 'Agregados_por_setores_basico')):
            b = (r.get('CD_BAIRRO') or '').strip()
            if b in codigos:
                setores[r['CD_SETOR']] = b
        if not setores:
            raise CommandError('Nenhum setor do arquivo básico do Censo caiu num bairro conhecido; confira a malha de bairros.')
        dados = {c: {'idade': None, 'massa_renda': None, 'enderecos': Counter()} for c in codigos}

        for r in registros_poa(self.arquivo('censo', 'Agregados_por_setores_renda')):
            b = setores.get(r['CD_SETOR'])
            resp, media = numero(r.get('V06001')), numero(r.get('V06004'))
            if b and resp is not None and media is not None:
                dados[b]['massa_renda'] = (dados[b]['massa_renda'] or 0) + resp * media

        idade = defaultdict(lambda: [0.0] * len(FAIXAS))
        for r in registros_poa(self.arquivo('censo', 'Agregados_por_setores_demografia')):
            b = setores.get(r['CD_SETOR'])
            v = [[numero(r.get(c)) for c in cols] for _, cols in FAIXAS]
            if b and all(x is not None for g in v for x in g):  # setor com sigilo em alguma faixa fica fora (nunca zero)
                for i, g in enumerate(v):
                    idade[b][i] += sum(g)
        for c, v in idade.items():
            dados[c]['idade'] = [round(x) for x in v]

        poligonos = [(b.codigo, b.geom.prepared) for b in m.Bairro.objects.exclude(geom=None)]
        por_coordenada = fora = 0
        with zipfile.ZipFile(self.arquivo('cnefe', '4314902')) as z:
            membro = next(i for i in z.infolist() if i.filename.lower().endswith('.csv'))
            with z.open(membro) as bruto:
                leitor = csv.reader(io.TextIOWrapper(bruto, encoding='utf-8', errors='replace', newline=''), delimiter=';')
                cab = [c.strip().upper() for c in next(leitor)]
                i_set, i_esp, i_lat, i_lon = (cab.index(c) for c in ('COD_SETOR', 'COD_ESPECIE', 'LATITUDE', 'LONGITUDE'))
                for r in leitor:
                    tipo = ESPECIES.get(r[i_esp].strip())
                    if not tipo:
                        continue
                    bairro = setores.get(r[i_set][:15])
                    if bairro is None:
                        lat, lon = numero(r[i_lat]), numero(r[i_lon])
                        if lat is not None and lon is not None:
                            p = Point(lon, lat, srid=4326)
                            bairro = next((c for c, g in poligonos if g.contains(p)), None)
                        if bairro is None:
                            fora += 1
                            continue
                        por_coordenada += 1
                    dados[bairro]['enderecos'][tipo] += 1

        saida = {c: {'idade': d['idade'], 'massa_renda': round(d['massa_renda']) if d['massa_renda'] else None,
                     'enderecos': dict(d['enderecos']) or None} for c, d in dados.items()}
        m.ResumoCidade.objects.update_or_create(chave='potencial', defaults={'dados': {
            'faixas_idade': [f for f, _ in FAIXAS], 'referencia_censo': '2022', 'bairros': saida}})
        cache.clear()
        total = sum((d['enderecos'] for d in dados.values()), Counter())
        self.stdout.write(self.style.SUCCESS(
            f'Potencial gravado para {len(saida)} bairros; endereços do CNEFE: {dict(total)} '
            f'({por_coordenada} pela coordenada, {fora} fora dos bairros).'))
