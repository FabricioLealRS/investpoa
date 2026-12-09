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
