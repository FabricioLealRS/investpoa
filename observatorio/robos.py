"""Bloqueio de robôs de inteligência artificial.

Buscadores comuns (Googlebot, Bingbot, DuckDuckBot, Applebot, YandexBot) continuam liberados nas
páginas públicas. Os robôs de IA da lista abaixo recebem `Disallow: /` no robots.txt e, se mesmo
assim chegarem, levam 403 em qualquer rota (menos /robots.txt).

Para atualizar: acrescente ou tire nomes em ROBOS_IA. O nome é o que aparece no User-Agent do robô
(a comparação ignora maiúsculas e procura o nome dentro do User-Agent). Tome cuidado para que o nome
novo não seja pedaço do User-Agent de um buscador comum (por exemplo, nunca "Googlebot" ou "bot").
"""
from django.conf import settings
from django.http import HttpResponse, JsonResponse

ROBOS_IA = (
    "GPTBot", "ChatGPT-User", "OAI-SearchBot",
    "ClaudeBot", "Claude-User", "Claude-SearchBot", "anthropic-ai", "Claude-Web",
    "Google-Extended", "GoogleOther", "Google-CloudVertexBot",
    "CCBot", "PerplexityBot", "Perplexity-User", "Bytespider", "Applebot-Extended",
    "Meta-ExternalAgent", "Meta-ExternalFetcher", "FacebookBot", "Amazonbot",
    "cohere-ai", "cohere-training-data-crawler", "Diffbot", "Omgilibot", "Omgili",
    "ImagesiftBot", "YouBot", "Timpibot", "AI2Bot", "Ai2Bot-Dolma", "DuckAssistBot",
    "MistralAI-User", "img2dataset", "Kangaroo Bot", "PanguBot", "Scrapy",
    "webzio-extended", "iaskspider", "VelenPublicWebCrawler", "TurnitinBot",
    "OAI-AdsBot", "Crawl4AI", "FirecrawlAgent",
)
_ROBOS_MIN = tuple(r.lower() for r in ROBOS_IA)

# Rotas que nenhum robô deve visitar. A gestão fica de fora de propósito: citar o prefixo dela aqui o
# tornaria público; ela recebe noindex pelo cabeçalho X-Robots-Tag no middleware.
FECHADAS = ("/api/", "/dados/", "/entrar", "/cadastrar", "/mudar-senha", "/perfil", "/sair",
            "/boletim/bairros", "/boletim/cancelar/")


def robots_txt(request):
    linhas = []
    for robo in ROBOS_IA:
        linhas += [f"User-agent: {robo}", "Disallow: /", ""]
    linhas += ["User-agent: *"] + [f"Disallow: {r}" for r in FECHADAS] + ["Allow: /", ""]
    return HttpResponse("\n".join(linhas), content_type="text/plain; charset=utf-8")


def ai_txt(request):
    return HttpResponse("User-Agent: *\nDisallow: /\n", content_type="text/plain; charset=utf-8")


def tdmrep_json(request):
    return JsonResponse([{"location": "/", "tdm-reservation": 1}], safe=False)


def eh_robo_ia(user_agent: str) -> bool:
    ua = (user_agent or "").lower()
    return any(r in ua for r in _ROBOS_MIN)


class BloqueioRobosIA:
    """403 para robôs de IA e X-Robots-Tag em todas as respostas."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.gestao = "/" + settings.GESTAO_URL

    def __call__(self, request):
        caminho = request.path
        if caminho != "/robots.txt" and eh_robo_ia(request.META.get("HTTP_USER_AGENT", "")):
            return HttpResponse("Acesso não permitido a robôs de inteligência artificial.\n",
                                status=403, content_type="text/plain; charset=utf-8")
        resposta = self.get_response(request)
        if caminho.startswith(("/api/", "/dados/", self.gestao)):
            resposta["X-Robots-Tag"] = "noindex, nofollow, noai, noimageai"
        else:
            resposta["X-Robots-Tag"] = "noai, noimageai"
        return resposta
