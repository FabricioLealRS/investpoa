"""Pontos de referência da cidade (hospitais, escolas, universidades…) para o mapa. Fonte: OpenStreetMap (dados abertos,
ODbL). São equipamentos e locais públicos de referência: não têm relação com o cadastro de empresas."""

import re

_SAUDE_PUBLICA = re.compile(r'\b(UBS|ESF|UPA|CS|PA|CAPS)\b|posto de sa|unidade b[aá]sica|unidade de sa|centro de sa|pronto atendimento|pronto-atendimento', re.I)

# id: (nome no painel, cor, filtros Overpass)
CATEGORIAS = {
    'hospitais': ('Hospitais', '#d62839', ['["amenity"="hospital"]']),
    'saude': ('Postos e unidades de saúde', '#e5707e', ['["amenity"="clinic"]', '["healthcare"="centre"]']),
    'escolas': ('Escolas', '#f4a300', ['["amenity"="school"]']),
    'universidades': ('Universidades e faculdades', '#6a3fb5', ['["amenity"="university"]', '["amenity"="college"]']),
    'creches': ('Creches e educação infantil', '#f0c24b', ['["amenity"="kindergarten"]']),
    'transporte': ('Terminais, estações e aeroporto', '#0a8f6a', ['["amenity"="bus_station"]', '["railway"="station"]',
                                                                  '["aeroway"="aerodrome"]', '["amenity"="ferry_terminal"]']),
    'seguranca': ('Polícia e bombeiros', '#2a4fa8', ['["amenity"="police"]', '["amenity"="fire_station"]']),
    'governo': ('Órgãos públicos', '#546178', ['["amenity"="townhall"]', '["amenity"="courthouse"]']),
    'parques': ('Parques e praças', '#2e9e48', ['["leisure"="park"]["name"]']),
    'cultura': ('Museus, teatros e estádios', '#c2410c', ['["tourism"="museum"]', '["amenity"="theatre"]', '["leisure"="stadium"]']),
    'compras': ('Shoppings e mercados públicos', '#0e86c8', ['["shop"="mall"]', '["amenity"="marketplace"]']),
}


def consulta(categoria):
    """Consulta Overpass de uma categoria só (várias consultas pequenas, para não sobrecarregar o servidor)."""
    filtros = CATEGORIAS[categoria][2]
    return ('[out:json][timeout:60];area["name"="Porto Alegre"]["admin_level"="8"]->.a;(' +
            ''.join(f'nwr{f}(area.a);' for f in filtros) + ');out center tags;')


def classificar(tags):
    """Categoria de um elemento do OpenStreetMap (a primeira que combina, na ordem acima)."""
    a, h, l = tags.get('amenity'), tags.get('healthcare'), tags.get('leisure')
    nome = tags.get('name', '')
    if a == 'hospital':
        return 'hospitais'
    if a == 'clinic' or h == 'centre':
        # só unidades públicas de atenção básica e pronto atendimento; clínicas particulares ficam de fora
        return 'saude' if _SAUDE_PUBLICA.search(nome) else None
    if a == 'school':
        return 'escolas'
    if a in ('university', 'college'):
        return 'universidades'
    if a == 'kindergarten':
        return 'creches'
    if a in ('bus_station', 'ferry_terminal') or tags.get('railway') == 'station' or tags.get('aeroway') == 'aerodrome':
        return 'transporte'
    if a in ('police', 'fire_station'):
        return 'seguranca'
    if a in ('townhall', 'courthouse'):
        return 'governo'
    if l == 'park':
        return 'parques'
    if tags.get('tourism') == 'museum' or a == 'theatre' or l == 'stadium':
        return 'cultura'
    if tags.get('shop') == 'mall' or a == 'marketplace':
        return 'compras'
    return None
