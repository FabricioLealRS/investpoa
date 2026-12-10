"""Baixa do OpenStreetMap os pontos de referência de Porto Alegre (hospitais, escolas, universidades…) e grava no banco.
Só roda quando alguém pedir; substitui todos os pontos anteriores."""
import json
import time
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio import pontos

SERVIDORES = ['https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter',
              'https://overpass.kumi.systems/api/interpreter']


def baixar(categoria):
    corpo = urllib.parse.urlencode({'data': pontos.consulta(categoria)}).encode()
    ultimo = None
    for tentativa in range(2):
        for url in SERVIDORES:
            try:
                req = urllib.request.Request(url, data=corpo, headers={'User-Agent': 'investpoa-pontos'})
                with urllib.request.urlopen(req, timeout=45) as r:
                    return json.load(r)['elements']
            except Exception as e:  # servidor ocupado: tenta o próximo
                ultimo = e
        time.sleep(10)
    raise CommandError(f'OpenStreetMap indisponível para {categoria}: {ultimo}')


ARQUIVO = settings.BASE_DIR / 'extracao' / 'saida' / 'pontos.json'


class Command(BaseCommand):
    help = ('Carrega os pontos de referência da cidade. Sem opção, lê extracao/saida/pontos.json (já vem no projeto); '
            'com --baixar busca de novo no OpenStreetMap e atualiza esse arquivo.')

    def add_arguments(self, parser):
        parser.add_argument('--categorias', nargs='*', help='Com --baixar, só estas categorias (as outras do arquivo são mantidas).')
        parser.add_argument('--baixar', action='store_true', help='Busca no OpenStreetMap (lento: o servidor público limita pedidos).')

    def handle(self, *args, baixar=False, categorias=None, **opts):
        if baixar or not ARQUIVO.exists():
            lista = self.baixar_todos(categorias)
            ARQUIVO.write_text(json.dumps(lista, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        else:
            lista = json.loads(ARQUIVO.read_text(encoding='utf-8'))
        if not lista:
            raise CommandError('Nenhum ponto recebido; nada foi alterado.')
        novos = [m.PontoReferencia(osm=x[0], categoria=x[1], nome=x[2][:200], lat=x[3], lon=x[4]) for x in lista]
        with transaction.atomic():
            m.PontoReferencia.objects.all().delete()
            m.PontoReferencia.objects.bulk_create(novos)
        cache.delete('pontos_json')
        self.stdout.write(f'{len(novos)} pontos carregados.')

    def baixar_todos(self, categorias=None):
        quais = categorias or list(pontos.CATEGORIAS)
        antigos = json.loads(ARQUIVO.read_text(encoding='utf-8')) if ARQUIVO.exists() else []
        saida = [x for x in antigos if x[1] not in quais]
        vistos = {x[0] for x in saida}
        for categoria in quais:
            try:
                parte = baixar(categoria)
            except CommandError as e:  # uma categoria fora do ar não perde as outras: rode de novo só com ela
                self.stderr.write(f'  {categoria}: FALHOU ({e}). Repita com --baixar --categorias {categoria}')
                saida += [x for x in antigos if x[1] == categoria]
                continue
            self.stdout.write(f'  {categoria}: {len(parte)}')
            for e in parte:
                cat = pontos.classificar(e.get('tags', {}))
                lat = e.get('lat') or (e.get('center') or {}).get('lat')
                lon = e.get('lon') or (e.get('center') or {}).get('lon')
                osm = f"{e['type'][0]}{e['id']}"
                if cat and lat is not None and lon is not None and osm not in vistos:
                    vistos.add(osm)
                    saida.append([osm, cat, e['tags'].get('name') or '', round(lat, 6), round(lon, 6)])
            time.sleep(20)  # o servidor público limita pedidos seguidos
        return saida
