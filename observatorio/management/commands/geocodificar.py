"""Dá coordenada aos estabelecimentos pelo endereço (CNEFE e eixos, tudo local) e grava o bairro que contém o ponto.

Cada endereço distinto é resolvido uma vez e guardado em `GeocodificacaoEndereco`. O bairro vale só para ponto exato ou face de logradouro
(o centro do CEP não localiza bairro): sem ponto válido, o estabelecimento fica "sem bairro identificado", sem inventar.
Uso: geocodificar [--refazer]"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from observatorio import models as m
from observatorio.extracao import geocodificacao as geo


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--refazer', action='store_true', help='Descartar o cache e recalcular tudo.')

    def handle(self, *a, **o):
        if o['refazer']:
            m.GeocodificacaoEndereco.objects.all().delete()
        self.stdout.write('Carregando índices locais (CNEFE e eixos)…')
        indice = geo.IndiceLocal()
        with connection.cursor() as c:
            c.execute("""SELECT cep, numero, logradouro, count(*) FROM observatorio_estabelecimentotrabalho
                         GROUP BY 1, 2, 3 ORDER BY 4 DESC""")
            chaves = c.fetchall()
            c.execute('SELECT cep, numero, cod_logradouro, logradouro FROM observatorio_geocodificacaoendereco')
            em_cache = {(r[0], r[1], r[3]) for r in c.fetchall()}
        novos, metodos, total = [], Counter(), 0
        for cep, numero, logradouro, n in chaves:
            total += n
            if (cep, numero, logradouro) in em_cache:
                continue
            achado = geo.resolver_local(indice, cep=cep, numero=numero, logradouro=logradouro)
            if achado:
                x, y, precisao, metodo = achado
                novos.append((cep, numero, '', logradouro, x, y, precisao, metodo,
                              str(geo.CONFIANCA_METODO.get(metodo, geo.CONFIANCA[precisao]))))
                metodos[metodo] += n
        self.guardar(novos)
        with connection.cursor() as c:
            c.execute("""UPDATE observatorio_estabelecimentotrabalho t SET geom = g.geom, geo_precisao = g.precisao
                         FROM observatorio_geocodificacaoendereco g
                         WHERE t.cep = g.cep AND t.numero = g.numero AND t.logradouro = g.logradouro AND g.cod_logradouro = ''""")
            com_ponto = c.rowcount
        com_bairro = self.atribuir_bairros()
        self.stdout.write(self.style.SUCCESS(
            f'{com_ponto:,} de {total:,} estabelecimentos com ponto ({len(chaves):,} endereços distintos, {len(novos):,} resolvidos agora). '
            f'Por método: {dict(metodos)}. Com bairro: {com_bairro:,}; sem bairro identificado: {total - com_bairro:,}.'))

    def guardar(self, novos):
        if not novos:
            return
        with transaction.atomic(), connection.cursor() as c:
            c.execute('CREATE TEMP TABLE _gc (cep text, numero text, cod text, logradouro text, lon float8, lat float8, precisao text, metodo text, '
                      'conf numeric) ON COMMIT DROP')
            with c.cursor.copy('COPY _gc FROM STDIN') as copia:
                for linha in novos:
                    copia.write_row(linha)
            c.execute("""INSERT INTO observatorio_geocodificacaoendereco (cep, numero, cod_logradouro, logradouro, geom, precisao, metodo, confianca)
                         SELECT cep, numero, cod, logradouro, ST_SetSRID(ST_MakePoint(lon, lat), 4326), precisao, metodo, conf FROM _gc
                         ON CONFLICT (cep, numero, cod_logradouro, logradouro) DO UPDATE
                         SET geom = EXCLUDED.geom, precisao = EXCLUDED.precisao, metodo = EXCLUDED.metodo, confianca = EXCLUDED.confianca""")

    def atribuir_bairros(self):
        """Bairro da malha que contém o ponto (ST_Covers), um UPDATE por bairro; só precisões que localizam bairro."""
        with connection.cursor() as c:
            c.execute("UPDATE observatorio_estabelecimentotrabalho SET bairro_codigo = '' WHERE bairro_codigo <> ''")
            for b in m.Bairro.objects.exclude(geom=None):
                c.execute("""UPDATE observatorio_estabelecimentotrabalho e SET bairro_codigo = %s
                             FROM observatorio_bairro b WHERE b.id = %s AND e.geom IS NOT NULL AND e.geo_precisao = ANY(%s)
                               AND e.bairro_codigo = '' AND ST_Covers(b.geom, e.geom)""", [b.codigo, b.id, list(geo.PRECISOES_POR_BAIRRO)])
            c.execute("SELECT count(*) FROM observatorio_estabelecimentotrabalho WHERE bairro_codigo <> ''")
            return c.fetchone()[0]
