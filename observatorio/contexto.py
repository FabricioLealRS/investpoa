from . import identidade
from . import models as m


def edicoes(request):
    """Data de referência de cada fonte carregada (cnpj, rais, caged, censo, malha), para o botão "i" das páginas (static/info.js).
    Avaliada só quando o template usa a variável."""
    def ler():
        try:
            return {e.fonte: e.referencia for e in m.EdicaoDados.objects.all()}
        except Exception:
            return {}
    return {'edicoes_dados': ler}


def assistente(request):
    """Conversa aberta e análise da Rê (camadas 2 e 3) ficam escondidas enquanto INVESTPOA_ASSISTENTE_AVANCADO não for 1."""
    from .roteador import AVANCADO
    return {'assistente_avancado': AVANCADO}


def marca(request):
    """Nome do produto e controlador dos dados (observatorio/identidade.py), para qualquer template."""
    return {'produto': identidade.PRODUTO, 'controlador': identidade.CONTROLADOR}
