from django import template
from django.utils.safestring import mark_safe

from .. import boletim_visual

register = template.Library()


@register.simple_tag
def mapa_decorativo():
    """Mapa de Porto Alegre em tons claros, para fundos (já em cache dentro do módulo)."""
    return mark_safe(boletim_visual.mapa(cor_base='#ffffff22', contorno='#ffffff38', classe='mapa-fundo'))
