"""Carrega o limite de Porto Alegre e a malha oficial de bairros (IBGE, Censo 2022) a partir de `var/fontes/malha/`.

Só Porto Alegre (IBGE 4314902): feições de outros municípios são ignoradas antes de ler a geometria. Cada bairro é recortado ao limite.
Atualiza os bairros existentes (mesmo código IBGE) sem apagar população, renda nem empresas, e guarda a geometria simplificada que o mapa usa.
Uso: carregar_malha [--pasta var/fontes/malha]"""
from pathlib import Path

from django.conf import settings
from django.contrib.gis.gdal import DataSource
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon, Polygon
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from observatorio import models as m

IBGE = '4314902'


def campo(f, *candidatos):
    nomes = {n.lower(): n for n in f.fields}
    for c in candidatos:
        if c.lower() in nomes:
            return f.get(nomes[c.lower()])
    return None


def multipoligono(g):
    if g is None or g.empty:
        return None
    if isinstance(g, Polygon):
        return MultiPolygon(g, srid=4326)
    if isinstance(g, MultiPolygon):
        return g
    poligonos = [x for x in getattr(g, '__iter__', lambda: [])() if isinstance(x, Polygon) and not x.empty]
    return MultiPolygon(*poligonos, srid=4326) if poligonos else None


def shp(pasta, nome):
    achado = next((Path(pasta) / nome).rglob('*.shp'), None)
    if achado is None:
        raise CommandError(f'Shapefile de {nome} não encontrado em {pasta}/{nome}.')
    return achado


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--pasta', default=str(Path(settings.FONTES_DIR) / 'malha'))

    @transaction.atomic
    def handle(self, *a, **o):
        pasta = o['pasta']
        geoms = []
        for f in DataSource(str(shp(pasta, 'municipio')))[0]:
            if str(campo(f, 'cd_mun', 'codigo_ibge') or '') == IBGE:
                geoms.append(GEOSGeometry(f.geom.wkt, srid=f.geom.srid or 4326).transform(4326, clone=True))
        if not geoms:
            raise CommandError('Malha municipal sem feição de Porto Alegre.')
        uniao = geoms[0]
        for g in geoms[1:]:
            uniao = uniao.union(g)
        limite = multipoligono(uniao if uniao.valid else uniao.buffer(0))
        m.LimiteMunicipal.objects.all().delete()
        m.LimiteMunicipal.objects.create(geom=limite, referencia='IBGE malha municipal 2025')
        preparado = limite.prepared

        novos = atualizados = descartados = 0
        for f in DataSource(str(shp(pasta, 'bairros')))[0]:
            codigo = str(campo(f, 'cd_bairro', 'codigo') or '')
            if not codigo.startswith(IBGE):  # filtro por código ANTES de ler a geometria
                continue
            g = GEOSGeometry(f.geom.wkt, srid=f.geom.srid or 4326).transform(4326, clone=True)
            if not g.valid:
                g = g.buffer(0)
            recorte = g if preparado.covers(g) else g.intersection(limite)
            poly = multipoligono(recorte)
            if poly is None:
                descartados += 1
                continue
            _, criado = m.Bairro.objects.update_or_create(codigo=codigo, defaults={
                'nome': str(campo(f, 'nm_bairro', 'nome') or ''), 'geom': poly, 'area_km2': 0, 'geometria': {}})
            novos += criado
            atualizados += not criado
        with connection.cursor() as c:  # área e geometria simplificada (mesma regra do mapa: tolerância 0,0002° e 5 casas)
            c.execute("""UPDATE observatorio_bairro SET area_km2 = round((ST_Area(geom::geography) / 1e6)::numeric, 3),
                                geometria = ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.0002), 5)::jsonb
                         WHERE geom IS NOT NULL""")
        self.stdout.write(self.style.SUCCESS(f'Limite carregado; bairros: {novos} novos, {atualizados} atualizados, {descartados} descartados.'))
