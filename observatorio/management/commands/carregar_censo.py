"""Carrega o Censo 2022 (IBGE) por setor censitário de Porto Alegre e rateia por área para os bairros: população, domicílios, renda média do
responsável e % de 20 a 59 anos. Lê de `var/fontes/censo/` (básico, demografia e renda do responsável) e da malha de setores em `var/fontes/malha/setores`.

Cada setor entra inteiro no bairro do seu código IBGE (os setores do Censo 2022 são desenhados dentro dos bairros do IBGE, a mesma malha
usada aqui); só setor sem bairro conhecido é rateado pela área de interseção (ST_Intersection), como no método copiado de outra plataforma. A renda do bairro é a média dos setores ponderada
pelos responsáveis; o % de 20 a 59 anos, a razão das somas. Setor sem dado fica sem dado (nunca zero). Só números agregados; nenhum microdado.
Uso: carregar_censo"""
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.gis.gdal import DataSource
from django.contrib.gis.geos import GEOSGeometry
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from observatorio import models as m
from observatorio.extracao import geocodificacao as geo
from observatorio.extracao.ibge_csv import IBGE, numero, registros_poa
from observatorio.management.commands.carregar_malha import campo, multipoligono, shp

IDADE_20_59 = ('V01035', 'V01036', 'V01037', 'V01038', 'V01039')


class Command(BaseCommand):
    help = __doc__

    def arquivo(self, prefixo):
        achados = sorted((Path(settings.FONTES_DIR) / 'censo').glob(f'{prefixo}*.zip'))
        if not achados:
            raise CommandError(f'Arquivo {prefixo}* do Censo não encontrado em var/fontes/censo; rode baixar_fontes censo.')
        return achados[-1]

    @transaction.atomic
    def handle(self, *a, **o):
        basico = {r['CD_SETOR']: r for r in registros_poa(self.arquivo('Agregados_por_setores_basico'))}
        demografia = {r['CD_SETOR']: r for r in registros_poa(self.arquivo('Agregados_por_setores_demografia'))}
        renda = {r['CD_SETOR']: r for r in registros_poa(self.arquivo('Agregados_por_setores_renda'))}
        if not basico:
            raise CommandError('Arquivo básico sem registros de Porto Alegre.')
        limite = geo.limite_preparado()
        m.SetorCensitario.objects.all().delete()
        lote, sem_geom, sem_pessoas = [], 0, 0
        for f in DataSource(str(shp(Path(settings.FONTES_DIR) / 'malha', 'setores')))[0]:
            codigo = str(campo(f, 'cd_setor', 'codigo') or '')
            if not codigo.startswith(IBGE):  # filtro antes de ler a geometria
                continue
            b = basico.get(codigo)
            pessoas = numero(b.get('V0001')) if b else None
            if pessoas is None:
                sem_pessoas += 1
                continue
            g = GEOSGeometry(f.geom.wkt, srid=f.geom.srid or 4326).transform(4326, clone=True)
            if not g.valid:
                g = g.buffer(0)
            poly = multipoligono(g if limite.covers(g) else g.intersection(m.LimiteMunicipal.objects.latest('id').geom))
            if poly is None:
                sem_geom += 1
                continue
            r = renda.get(codigo, {})
            resp, media = numero(r.get('V06001')), numero(r.get('V06004'))
            faixas = [numero((demografia.get(codigo) or {}).get(v)) for v in IDADE_20_59]
            tem_idade = all(x is not None for x in faixas)
            lote.append(m.SetorCensitario(
                codigo=codigo, bairro_ibge=(b.get('CD_BAIRRO') or '').strip(), pessoas=pessoas, domicilios=numero(b.get('V0007')) or 0,
                responsaveis=resp or 0, massa_renda=(resp * media) if resp is not None and media is not None else 0,
                pop_20a59=sum(faixas) if tem_idade else 0, pop_com_idade=pessoas if tem_idade else 0, geom=poly))
        m.SetorCensitario.objects.bulk_create(lote, batch_size=1000)
        self.stdout.write(f'  {len(lote)} setores ({sem_pessoas} sem população informada; {sem_geom} sem geometria).')
        self.ratear()

    def ratear(self):
        with connection.cursor() as c:
            c.execute("""
                WITH w AS (
                    SELECT b.id AS bid, s.pessoas, s.domicilios, s.responsaveis, s.massa_renda, s.pop_20a59, s.pop_com_idade,
                           CASE WHEN s.bairro_ibge IN (SELECT codigo FROM observatorio_bairro)
                                THEN CASE WHEN s.bairro_ibge = b.codigo THEN 1.0 ELSE 0.0 END
                                ELSE ST_Area(ST_Intersection(b.geom, s.geom)) / NULLIF(ST_Area(s.geom), 0) END AS peso
                      FROM observatorio_bairro b JOIN observatorio_setorcensitario s
                        ON (s.bairro_ibge = b.codigo OR ST_Intersects(b.geom, s.geom)))
                SELECT bid, coalesce(sum(pessoas * peso), 0), coalesce(sum(domicilios * peso), 0),
                       sum(massa_renda * peso) / NULLIF(sum(responsaveis * peso), 0),
                       sum(pop_20a59 * peso) / NULLIF(sum(pop_com_idade * peso), 0)
                  FROM w GROUP BY bid""")
            linhas = {r[0]: r for r in c.fetchall()}
            c.execute('SELECT coalesce(sum(pessoas), 0), coalesce(sum(responsaveis), 0), coalesce(sum(massa_renda), 0), '
                      'coalesce(sum(pop_20a59), 0), coalesce(sum(pop_com_idade), 0) FROM observatorio_setorcensitario')
            pessoas, resp, massa, pa, pd = c.fetchone()
        for b in m.Bairro.objects.all():
            _, pes, dom, renda, pct = linhas.get(b.id, (b.id, 0, 0, None, None))
            b.populacao, b.domicilios = round(pes), round(dom)
            b.renda_media = round(renda) if renda else None
            b.pct_20a59 = round(100 * pct, 1) if pct else None
            b.save(update_fields=['populacao', 'domicilios', 'renda_media', 'pct_20a59'])
        mapa = m.ResumoCidade.objects.get(chave='mapa')
        mapa.dados = {**mapa.dados, 'populacao': round(pessoas), 'renda_media_cidade': round(massa / resp) if resp else None,
                      'pct_20a59_cidade': round(100 * pa / pd, 1) if pd else None}
        mapa.save()
        m.EdicaoDados.objects.update_or_create(fonte='censo', defaults={
            'referencia': '2022', 'descricao': 'Censo 2022, por setor censitário, somado pelo código de bairro do IBGE', 'gerada_em': date.today()})
        cache.clear()
        self.stdout.write(self.style.SUCCESS(f'Bairros atualizados: população total {round(pessoas):,}; '
                                             f'renda média da cidade R$ {round(massa / resp) if resp else 0:,}.'))
