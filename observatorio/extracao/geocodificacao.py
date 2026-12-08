"""Geocodificação local de endereços de Porto Alegre, da camada mais precisa para a mais genérica. Método copiado de outra plataforma.

 1. `ponto_exato`      CNEFE: mesmo CEP e mesmo número (vários pontos do mesmo número viram a média);
 2. `face_logradouro`  eixos de logradouros: código de logradouro + número, interpolado no segmento cuja faixa (ímpar/par) contém o número;
                       sem código, pelo nome da rua; número fora da faixa, a ponta mais próxima (até TOLERANCIA_FAIXA);
 3. `cep`              centro dos endereços do CEP no CNEFE (último recurso; não localiza bairro).
Tudo roda aqui, sem rede e sem enviar endereço a terceiros (a parte de serviços externos da plataforma de origem não foi copiada).
Todo ponto é conferido contra o limite oficial de Porto Alegre; o que cair fora é descartado."""
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal

from django.contrib.gis.geos import Point

from .. import models as m

CONFIANCA = {'ponto_exato': Decimal('0.950'), 'face_logradouro': Decimal('0.800'), 'cep': Decimal('0.400')}
CONFIANCA_METODO = {'eixos-codigo-faixa-proxima': Decimal('0.600'), 'eixos-nome-numero': Decimal('0.750')}
TOLERANCIA_FAIXA = 60  # números além da faixa do segmento que ainda aceitamos como "próximo"
PRECISOES_POR_BAIRRO = ('ponto_exato', 'face_logradouro')  # o centro do CEP não localiza bairro


def numero_inteiro(texto):
    """'1505' -> 1505; 'S/N', '', '0' -> None; '123A' -> 123."""
    achado = re.match(r'\s*(\d{1,6})', str(texto or ''))
    return (int(achado[1]) if achado else 0) or None


TIPOS = {'RUA': 'R', 'AVENIDA': 'AV', 'TRAVESSA': 'TRAV', 'BECO': 'BC', 'PRACA': 'PCA', 'ESTRADA': 'ESTR', 'ACESSO': 'AC', 'ALAMEDA': 'AL',
         'PASSAGEM': 'PSG', 'LARGO': 'LG', 'VIELA': 'VE', 'PARQUE': 'PRQ', 'VIA': 'VIA', 'DIRETRIZ': 'DIR', 'VIADUTO': 'VDT'}
CODIGOS_DE_TIPO = set(TIPOS.values()) | {'TRVS', 'RP', 'VA', 'LAGO', 'ESP', 'RTL', 'VTC', 'I', 'VP', 'LE'}


def simples(texto):
    s = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', s)).strip()


def tipo_e_nome(logradouro):
    """'Avenida DR NILO PECANHA' -> ('AV', 'DR NILO PECANHA'); sem tipo reconhecido -> ('', nome inteiro)."""
    partes = simples(logradouro).split(' ', 1)
    if len(partes) == 2:
        if partes[0] in TIPOS:
            return TIPOS[partes[0]], partes[1]
        if partes[0] in CODIGOS_DE_TIPO:
            return partes[0], partes[1]
    return '', simples(logradouro)


def so_digitos(texto):
    return re.sub(r'\D', '', str(texto or ''))


_limite = {}


def limite_preparado():
    if 'p' not in _limite:
        limite = m.LimiteMunicipal.objects.order_by('-id').first()
        if limite is None:
            raise RuntimeError('Limite municipal não carregado (rode carregar_malha).')
        _limite['p'] = limite.geom.prepared
    return _limite['p']


def dentro_do_limite(x, y):
    return limite_preparado().covers(Point(x, y, srid=4326))


class IndiceLocal:
    """Índices em memória do CNEFE e dos eixos (carregados uma vez)."""

    def __init__(self):
        self.cep_numero = defaultdict(list)
        soma_cep = defaultdict(lambda: [0.0, 0.0, 0])
        for cep, num, x, y in m.EnderecoCNEFE.objects.exclude(cep='').values_list('cep', 'num_endereco', 'longitude', 'latitude').iterator(chunk_size=50000):
            n = numero_inteiro(num)
            if n:
                self.cep_numero[(cep, n)].append((x, y))
            a = soma_cep[cep]
            a[0] += x
            a[1] += y
            a[2] += 1
        self.cep_centro = {c: (a[0] / a[2], a[1] / a[2], a[2]) for c, a in soma_cep.items()}
        self.eixos = defaultdict(list)
        self.nome_cdlog = defaultdict(set)
        self._so_nome = defaultdict(set)
        for e in m.EixoLogradouro.objects.iterator(chunk_size=5000):
            nome = simples(e.nome)
            self.nome_cdlog[(e.tipo, nome)].add(e.cdlog)
            self._so_nome[nome].add(e.cdlog)
            self.eixos[e.cdlog].append(((e.imp_ini, e.imp_fin), (e.par_ini, e.par_fin), e.geom))

    def por_cep_numero(self, cep, numero):
        pontos = self.cep_numero.get((so_digitos(cep)[:8], numero_inteiro(numero)))
        if not pontos:
            return None
        return sum(p[0] for p in pontos) / len(pontos), sum(p[1] for p in pontos) / len(pontos)

    def por_eixo(self, codigo_logradouro, numero):
        n = numero_inteiro(numero)
        if not n:
            return None
        impar = n % 2 == 1
        melhor = None
        for faixa_impar, faixa_par, linha in self.eixos.get(str(codigo_logradouro).strip(), ()):
            ini, fim = faixa_impar if impar else faixa_par
            if not ini and not fim:
                continue
            baixo, alto = min(ini, fim), max(ini, fim)
            if baixo <= n <= alto:
                fracao = 0.5 if alto == baixo else (n - ini) / (fim - ini)
                if melhor is None or (alto - baixo) < melhor[0]:
                    melhor = (alto - baixo, linha, min(max(fracao, 0.0), 1.0))
        if melhor is None:
            return None
        ponto = melhor[1].interpolate_normalized(melhor[2])
        return ponto.x, ponto.y

    def por_eixo_proximo(self, codigo_logradouro, numero):
        """Número fora de todas as faixas do logradouro: usa a ponta do segmento mais próxima (até TOLERANCIA_FAIXA)."""
        n = numero_inteiro(numero)
        if not n:
            return None
        impar = n % 2 == 1
        melhor = None
        for faixa_impar, faixa_par, linha in self.eixos.get(str(codigo_logradouro).strip(), ()):
            ini, fim = faixa_impar if impar else faixa_par
            if not ini and not fim:
                continue
            baixo, alto = min(ini, fim), max(ini, fim)
            folga = baixo - n if n < baixo else n - alto
            if 0 < folga <= TOLERANCIA_FAIXA and (melhor is None or folga < melhor[0]):
                melhor = (folga, linha, 0.0 if (n < baixo) == (ini <= fim) else 1.0)
        if melhor is None:
            return None
        ponto = melhor[1].interpolate_normalized(melhor[2])
        return ponto.x, ponto.y

    def por_nome(self, logradouro, numero, cep=''):
        """Eixo pelo nome da rua quando não há código. Com vários candidatos, vale o único que cobre o número ou o mais próximo do CEP (até 3 km)."""
        tipo, nome = tipo_e_nome(logradouro)
        codigos = self.nome_cdlog.get((tipo, nome)) if tipo else None
        if not codigos:
            codigos = self._so_nome.get(nome)
        if not codigos:
            return None
        pontos = [p for p in (self.por_eixo(c, numero) for c in sorted(codigos)) if p]
        if len(pontos) == 1:
            return pontos[0]
        centro = self.centro_do_cep(cep)
        if len(pontos) > 1 and centro:
            ref = Point(*centro, srid=4326).transform(31982, clone=True)
            dist = lambda p: Point(*p, srid=4326).transform(31982, clone=True).distance(ref)
            ordenados = sorted(pontos, key=dist)
            if dist(ordenados[0]) < 3000:
                return ordenados[0]
        return None

    def centro_do_cep(self, cep):
        c = self.cep_centro.get(so_digitos(cep)[:8])
        return (c[0], c[1]) if c else None


def resolver_local(indice, *, cep='', numero='', codigo_logradouro='', logradouro=''):
    """(lon, lat, precisao, metodo) ou None. Só devolve pontos dentro de Porto Alegre."""
    tentativas = (
        ('ponto_exato', 'cnefe-cep-numero', lambda: indice.por_cep_numero(cep, numero)),
        ('face_logradouro', 'eixos-codigo-numero', lambda: indice.por_eixo(codigo_logradouro, numero) if codigo_logradouro else None),
        ('face_logradouro', 'eixos-codigo-faixa-proxima', lambda: indice.por_eixo_proximo(codigo_logradouro, numero) if codigo_logradouro else None),
        ('face_logradouro', 'eixos-nome-numero', lambda: indice.por_nome(logradouro, numero, cep) if logradouro and not codigo_logradouro else None),
        ('cep', 'cnefe-centro-do-cep', lambda: indice.centro_do_cep(cep)),
    )
    for precisao, metodo, buscar in tentativas:
        achado = buscar()
        if achado and dentro_do_limite(*achado):
            return achado[0], achado[1], precisao, metodo
    return None
