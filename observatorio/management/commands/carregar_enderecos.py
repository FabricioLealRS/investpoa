"""Carrega o CNEFE (IBGE, Censo 2022) e os eixos de logradouros (DataPOA) que servem de base à geocodificação local.

CNEFE: `var/fontes/cnefe/4314902_PORTO_ALEGRE.zip`; só endereços com coordenada dentro do limite. Eixos: shapefile em `var/fontes/eixos/`.
Recarregar substitui as tabelas. Uso: carregar_enderecos [--so cnefe|eixos]"""
import csv
import io
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib.gis.gdal import CoordTransform, DataSource, GDALException, SpatialReference
from django.contrib.gis.geos import GEOSGeometry, LineString, MultiLineString, Point
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import geocodificacao as geo

IBGE = '4314902'
TM_POA = ('PROJCS["TM-POA",GEOGCS["GCS_SIRGAS_2000",DATUM["D_SIRGAS_2000",SPHEROID["GRS_1980",6378137.0,298.257222101]],PRIMEM["Greenwich",0.0],'
          'UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["False_Easting",300000.0],'
          'PARAMETER["False_Northing",5000000.0],PARAMETER["Central_Meridian",-51.0],PARAMETER["Scale_Factor",0.999995],'
          'PARAMETER["Latitude_Of_Origin",0.0],UNIT["Meter",1.0]]')


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--so', choices=['cnefe', 'eixos'], action='append')

    def handle(self, *a, **o):
        etapas = o['so'] or ['cnefe', 'eixos']
        if 'cnefe' in etapas:
            self.cnefe()
        if 'eixos' in etapas:
            self.eixos()

    @transaction.atomic
    def cnefe(self):
        caminho = Path(settings.FONTES_DIR) / 'cnefe' / '4314902_PORTO_ALEGRE.zip'
        if not caminho.is_file():
            raise CommandError(f'{caminho} não existe; rode baixar_fontes cnefe.')
        m.EnderecoCNEFE.objects.all().delete()
        lidas = fora = sem = 0
        lote = []
        with zipfile.ZipFile(caminho) as z:
            membro = next(i for i in z.infolist() if not i.is_dir())
            with z.open(membro) as bruto:
                for linha in csv.DictReader(io.TextIOWrapper(bruto, encoding='utf-8-sig', newline=''), delimiter=';'):
                    lidas += 1
                    if linha['COD_MUNICIPIO'] != IBGE:
                        fora += 1
                        continue
                    try:
                        lat, lon = float(linha['LATITUDE']), float(linha['LONGITUDE'])
                    except (ValueError, KeyError):
                        sem += 1
                        continue
                    if not geo.dentro_do_limite(lon, lat):
                        fora += 1
                        continue
                    nv = (linha.get('NV_GEO_COORD') or '').strip()
                    lote.append(m.EnderecoCNEFE(cep=linha['CEP'].strip(), num_endereco=linha['NUM_ENDERECO'].strip()[:12], longitude=lon, latitude=lat,
                                                nv_geo_coord=int(nv) if nv.isdigit() else None))
                    if len(lote) >= 20000:
                        m.EnderecoCNEFE.objects.bulk_create(lote)
                        lote = []
        m.EnderecoCNEFE.objects.bulk_create(lote)
        self.stdout.write(self.style.SUCCESS(f'CNEFE: {lidas:,} linhas, {m.EnderecoCNEFE.objects.count():,} guardadas; {fora:,} fora do limite; {sem:,} sem coordenada.'))

    @transaction.atomic
    def eixos(self):
        achado = next((Path(settings.FONTES_DIR) / 'eixos').rglob('*.shp'), None) if (Path(settings.FONTES_DIR) / 'eixos').is_dir() else None
        if achado is None:
            raise CommandError('Shapefile dos eixos não encontrado em var/fontes/eixos; rode baixar_fontes eixos.')
        camada = DataSource(str(achado))[0]
        origem = camada.srs if camada.srs else SpatialReference(TM_POA)
        transformacao = CoordTransform(origem, SpatialReference(4326))
        m.EixoLogradouro.objects.all().delete()
        lote, linhas, fora, sem_geom = [], 0, 0, 0
        for f in camada:
            cdlog = str(f.get('CDLOG') or '').strip()
            if not cdlog:
                continue
            try:
                ogr = f.geom.clone()
            except GDALException:  # segmento sem geometria no arquivo de origem
                sem_geom += 1
                continue
            ogr.transform(transformacao)
            g = GEOSGeometry(ogr.wkb, srid=4326)
            partes = list(g) if isinstance(g, MultiLineString) else [g]
            for parte in partes:
                if not isinstance(parte, LineString) or parte.empty:
                    continue
                if not geo.limite_preparado().intersects(parte):
                    fora += 1
                    continue
                lote.append(m.EixoLogradouro(
                    cdlog=cdlog, tipo=str(f.get('CDIDECAT') or '')[:20], nome=str(f.get('NMIDELOG') or '')[:200],
                    imp_ini=int(f.get('NRIMPINI') or 0), imp_fin=int(f.get('NRIMPFIN') or 0),
                    par_ini=int(f.get('NRPARINI') or 0), par_fin=int(f.get('NRPARFIN') or 0), geom=parte))
                linhas += 1
        m.EixoLogradouro.objects.bulk_create(lote, batch_size=5000)
        self.stdout.write(self.style.SUCCESS(f'Eixos: {linhas:,} segmentos guardados; {fora:,} fora do limite; {sem_geom:,} sem geometria.'))
