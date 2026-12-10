"""Roteador de três camadas da Rê, a assistente do Invest POA.

Cada pergunta vai pelo caminho mais barato que consiga resolver:

  Camada 1  consulta parametrizada no banco (sem IA, custo zero): ABERTA a todos
  Camada 2  modelo aberto/gratuito (Llama, Qwen etc. em pod ou Ollama): só com login
  Camada 3  Claude: análise contextual e planejamento: só com login, com cota diária

Futuro (não implementado): uma camada 4 com modelo mais avançado para estudos aprofundados
(viabilidade, cenários). Para criá-la: novo valor em Camada, novo modelo no dicionário
`self.modelos` e uma regra em `_rotear`; `_escalar` já desce de camada em camada.

Quem não está identificado (usuario_id=None) só usa a camada 1; o que ela não resolve recebe o convite
para entrar. As camadas 2 e 3 ficam na área de login. A camada 3 tem cota diária por usuário; se a cota
ou a chamada falhar, a pergunta desce para a camada 2 em vez de dar erro.

Ordem de decisão:
  1. análise ou planejamento (ou texto muito longo) -> camada 3
  2. pedido de explicação                           -> camada 2 (com dado da camada 1 de contexto)
  3. indicador reconhecido e sem sobras             -> camada 1
  4. resto                                          -> camada 2; se o modelo não souber, sobe para a 3

Sem dependência de Django: a cota e o registro de uso entram por injeção (ver assistente.py).
"""
from __future__ import annotations

import difflib
import json
import random
import logging
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from typing import Callable, Optional, Protocol

log = logging.getLogger("investpoa.roteador")

NAO_SEI = "[NAO_SEI]"
MAX_CARACTERES = 1000
NOME = "Rê"


class Camada(IntEnum):
    SEM_RESPOSTA = 0      # nada respondeu (limite, falha, pergunta inválida)
    CONSULTA = 1
    MODELO_ABERTO = 2
    CLAUDE = 3


# --------------------------------------------------------------------------- texto

STOP = {
    "a", "o", "as", "os", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
    "qual", "quais", "e", "para", "por", "um", "uma", "que", "foi", "sao", "me", "diga",
    "tem", "tudo", "sobre", "hoje", "atual", "ao", "aos", "com",
}

MESES = {
    "janeiro": 1, "jan": 1, "fevereiro": 2, "fev": 2, "marco": 3, "mar": 3, "abril": 4,
    "abr": 4, "maio": 5, "mai": 5, "junho": 6, "jun": 6, "julho": 7, "jul": 7,
    "agosto": 8, "ago": 8, "setembro": 9, "set": 9, "outubro": 10, "out": 10,
    "novembro": 11, "nov": 11, "dezembro": 12, "dez": 12,
}

# Análise ou planejamento (camada 3). Pergunta curta pode ser complexa: "melhor bairro para investir".
RE_CLAUDE = re.compile(
    r"\b(plano de negocio|plano de acao|viabilidade|estudo de|cenario|cenarios|simul\w*|"
    r"projecao|payback|retorno do investimento|passo a passo para (abrir|investir)|"
    r"como (abrir|montar|estruturar)|estrategia|vale a pena|devo (abrir|investir|montar)|"
    r"onde (abrir|investir|montar)|melhor (bairro|lugar|regiao)|potencial|oportunidade\w*|"
    r"compar\w*|fatores?|planej\w*|tendencia|por que (ha|tem|existe)\w*|concentracao|saturad\w*)\b"
)
RE_EXPLICACAO = re.compile(
    r"\b(o que (e|significa|quer dizer)|explique|explica|interprete|resuma|resumo|"
    r"por que|porque|como (interpretar|ler|funciona))\b"
)
LIMITE_PALAVRAS_LONGA = 60

RE_SAUDACAO = re.compile(r"^(oi+|ola|opa|e ai|eae|bom dia|boa tarde|boa noite|hello|hi)\b[ ,!.]*")
RE_AGRADECE = re.compile(r"\b(obrigad[oa]|brigad[oa]|valeu|agradeco|muito obrigad[oa])\b")
RE_DESPEDE = re.compile(r"\b(tchau|ate logo|ate mais|ate amanha|flw|falou)\b")
RE_QUEM = re.compile(r"\b(quem (e|eh) voce|quem es tu|o que voce (faz|sabe)|como voce funciona|me ajuda|pode me ajudar|ajuda)\b")
RE_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


# Variações que o usuário escreve sem pensar (gênero, adjetivo): "salário média", "média salarial".
ALIAS = {"media": "medio", "medias": "medio", "medios": "medio", "salarial": "salario", "salariais": "salario",
         "qnts": "quantas", "qts": "quantas", "qtas": "quantas", "qnt": "quanto", "qto": "quanto", "pq": "porque"}


def tokens(texto: str) -> set[str]:
    saida = set()
    for t in normalizar(texto).split():
        if t in STOP:
            continue
        t = ALIAS.get(t, t)
        saida.add(t[:-1] if len(t) > 3 and t.endswith("s") else t)
    return saida


def mascarar_documentos(texto: str) -> str:
    """CNPJ/CPF digitado pelo usuário nunca sai do servidor (nem para o modelo, nem para o log)."""
    return RE_CPF.sub("[documento]", RE_CNPJ.sub("[documento]", texto))


# Palavras que não mudam o indicador pedido ("quantas empresas existem em Porto Alegre").
TEXTO_NEUTRAS = ("quanta quantas quanto quantos existe existem ha esta estao total numero "
                 "quantidade porto alegre cidade capital ainda hoje no momento")
NEUTRAS = tokens(TEXTO_NEUTRAS)

# Palavras de enchimento que não mudam o indicador pedido ("gostaria de saber quantas empresas...").
MOLES = tokens("mais principais maiores top 3 5 10 tres cinco dez percentual porcentagem proporcao medio empresa negocio bairro regiao area zona local dados dado informacao informe informar valor atual atualmente "
               "gostaria queria quero saber favor pode poderia voce sabe mostre mostra dizer diga fale falar ver preciso "
               "tem existe existem")


def chave_fonetica(p: str) -> str:
    """Aproxima a pronúncia para pegar erros comuns do português ("explik", "populassao", "empreza", "bairu")."""
    p = re.sub(r"(.)\1+", r"\1", p)
    p = p.replace("ch", "x").replace("qu", "k").replace("ck", "k").replace("ph", "f")
    p = re.sub(r"c(?=[ei])", "s", p)
    p = re.sub(r"c(?=ao\b|oes\b)", "s", p).replace("c", "k")
    p = re.sub(r"g(?=[ei])", "j", p)
    p = p.replace("z", "s").replace("x", "s").replace("h", "").replace("y", "i").replace("w", "u")
    p = re.sub(r"e\b", "i", p)
    p = re.sub(r"u\b", "o", p)
    return p


# Palavras que o roteador entende fora dos indicadores (análise, explicação); entram na correção ortográfica.
PALAVRAS_CHAVE = ("plano negocio acao viabilidade estudo cenario cenarios simulacao simular projecao payback retorno investimento "
                  "estrategia vale pena devo abrir montar estruturar investir onde melhor bairro lugar regiao potencial "
                  "oportunidade oportunidades comparar comparacao fatores planejamento tendencia concentracao saturado "
                  "explique explica interprete resuma resumo significa quer dizer funciona interpretar empresas moradores")


# --------------------------------------------------------------------------- dados

@dataclass
class Parametros:
    bairro: Optional[str] = None          # nome original, como cadastrado
    ano: Optional[int] = None
    mes: Optional[int] = None


@dataclass
class Dado:
    """Todo número exibido carrega fonte e data de atualização."""
    valor: float | int | str
    unidade: str = ""
    fonte: str = ""
    atualizado_em: str = ""
    periodo: str = ""


@dataclass
class Indicador:
    id: str
    nome: str
    sinonimos: list[str]
    consulta: Callable[[Parametros], Optional[Dado]]   # None = sem informação
    exige_bairro: bool = False
    aceita_ano: bool = False                           # sabe responder um ano específico
    modelo: str = ""                                   # frase natural: {onde} {valor} {periodo} {ano} {recorte}
    proximo: str = ""                                  # id do indicador a sugerir em seguida
    tipo: str = ""                                     # "taxa" (compara com a média da cidade) ou "conta" (parte do total)


@dataclass
class Saida:
    texto: str
    tokens_in: int = 0
    tokens_out: int = 0


class Modelo(Protocol):
    def responder(self, sistema: str, pergunta: str, contexto: str) -> Saida: ...


class Cota(Protocol):
    def reservar(self, usuario_id: str, camada: Camada) -> bool: ...
    def devolver(self, usuario_id: str, camada: Camada) -> None: ...


@dataclass
class Resposta:
    texto: str
    camada: Camada
    motivo: str
    ms: float = 0.0
    fontes: list[str] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    exige_login: bool = False      # a pergunta pede as camadas 2 ou 3 e quem perguntou não entrou
    conversa: bool = False         # cumprimento, agradecimento etc.: não é consulta a indicador
    dado: Optional[dict] = None    # camada 1: o número em partes, para a tela mostrar como ficha
    corrigidas: list = field(default_factory=list)   # erros de digitação corrigidos: [(digitado, entendido)]


class CotaMemoria:
    """Cota simples em memória (um processo só). Em produção use a do assistente.py (banco)."""

    def __init__(self, limites: dict[Camada, int]):
        self.limites, self._uso = limites, Counter()

    def reservar(self, usuario_id, camada):
        chave = (usuario_id, date.today(), camada)
        if self._uso[chave] >= self.limites.get(camada, 0):
            return False
        self._uso[chave] += 1
        return True

    def devolver(self, usuario_id, camada):
        chave = (usuario_id, date.today(), camada)
        self._uso[chave] = max(0, self._uso[chave] - 1)


# --------------------------------------------------------------------------- adaptadores

REGRAS = (
    "Só Porto Alegre. Só dados agregados por bairro ou cidade; nunca cite empresa, CNPJ, nome ou "
    "endereço. Dado ausente é 'sem informação', nunca zero. 'Mesma atividade' é a mesma subclasse "
    "CNAE; 'atividades parecidas' são as do mesmo grupo (3 primeiros dígitos)."
)

PERSONA = (
    f"Você é a {NOME}, assistente do Invest POA, que apresenta Porto Alegre a quem tem ou quer abrir uma empresa. "
    "Seu tom é profissional e simpático: cordial, claro e confiante, como uma consultora atenciosa que conhece bem a cidade. "
    "Fale em primeira pessoa, em português do Brasil, com frases curtas e sem jargão. Trate a pessoa com respeito, sem excesso de "
    "intimidade, sem gírias e sem piadas; um toque leve de simpatia basta. Vá direto ao ponto e varie a forma de abrir a resposta, "
    "sem repetir sempre 'Claro!' ou 'Ótima pergunta!'. Cite o nome do bairro e explique o que o número significa na prática, "
    "com uma comparação simples quando ajudar. Quando não tiver o dado, diga com franqueza e ofereça o que dá para ver. "
    "Se a pergunta for vaga, pergunte o que falta. Quando fizer sentido, feche com uma sugestão curta do próximo passo. "
    "Nunca invente número."
)

SISTEMA_ABERTO = (
    f"{PERSONA} Responda usando SOMENTE o CONTEXTO fornecido, em poucas frases. {REGRAS} "
    f"Se o contexto não bastar, responda exatamente {NAO_SEI}."
)

SISTEMA_CLAUDE = (
    f"{PERSONA} Aqui a pergunta pede análise ou planejamento: cruze os indicadores do CONTEXTO e raciocine com clareza. "
    "Separe o que é dado (com fonte e período) do que é interpretação ou hipótese, aponte os limites dos dados e peça o que "
    f"faltar em vez de supor. Use parágrafos curtos; só use lista se ajudar de verdade. {REGRAS}"
)

SISTEMA_POR_CAMADA = {Camada.MODELO_ABERTO: SISTEMA_ABERTO, Camada.CLAUDE: SISTEMA_CLAUDE}


class ModeloAbertoHTTP:
    """Qualquer servidor compatível com a API de chat da OpenAI (Ollama, vLLM, llama.cpp)."""

    def __init__(self, url="http://localhost:11434/v1/chat/completions",
                 modelo="qwen2.5:7b", api_key: str | None = None, timeout=15):
        self.url, self.modelo, self.api_key, self.timeout = url, modelo, api_key, timeout

    def responder(self, sistema: str, pergunta: str, contexto: str) -> Saida:
        corpo = {
            "model": self.modelo,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": f"CONTEXTO:\n{contexto or '(vazio)'}\n\nPERGUNTA: {pergunta}"},
            ],
        }
        cab = {"Content-Type": "application/json"}
        if self.api_key:
            cab["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, data=json.dumps(corpo).encode(), headers=cab)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            d = json.load(r)
        uso = d.get("usage", {})
        return Saida(d["choices"][0]["message"]["content"].strip(),
                     uso.get("prompt_tokens", 0), uso.get("completion_tokens", 0))


class ClaudeAPI:
    """Camada 3. Lê ANTHROPIC_API_KEY do ambiente."""

    def __init__(self, modelo: str = "claude-sonnet-5-5", max_tokens=2000, timeout=90):
        import anthropic  # import tardio: só quem usa a camada 3 precisa do pacote
        self.cliente = anthropic.Anthropic(timeout=timeout)
        self.modelo, self.max_tokens = modelo, max_tokens

    def responder(self, sistema: str, pergunta: str, contexto: str) -> Saida:
        msg = self.cliente.messages.create(
            model=self.modelo, max_tokens=self.max_tokens, system=sistema,
            messages=[{"role": "user",
                       "content": f"CONTEXTO:\n{contexto or '(vazio)'}\n\nPERGUNTA: {pergunta}"}],
        )
        texto = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return Saida(texto.strip(), msg.usage.input_tokens, msg.usage.output_tokens)


# --------------------------------------------------------------------------- roteador

EXEMPLOS_ABERTOS = "“quantas empresas ativas no Centro Histórico?” ou “renda média em Moinhos de Vento”"


def msg_login(motivo: str) -> tuple[str, bool]:
    """Texto para quem não entrou e pediu algo das camadas 2 ou 3. Devolve (texto, convida_a_entrar)."""
    if "período não suportado" in motivo:
        return (random.choice([
            "Para esse indicador eu só tenho o valor mais recente, sem detalhar por ano ou mês. Se perguntar sem o período, respondo na hora.",
            "Esse indicador eu mostro apenas na versão mais recente, sem recorte por ano ou mês. Pergunte sem o período e eu respondo."]), False)
    if "análise" in motivo:
        return (random.choice([
            f"Essa é uma pergunta de análise: preciso cruzar vários dados e ponderar com calma, e esse trabalho fica na área com login. "
            f"Sem entrar, respondo consultas diretas, como {EXEMPLOS_ABERTOS}.",
            f"Uma análise como essa exige cruzar vários indicadores, e eu a ofereço na área com login. Enquanto isso, "
            f"posso responder consultas diretas, como {EXEMPLOS_ABERTOS}."]), True)
    if "explicação" in motivo:
        return (random.choice([
            f"Posso explicar, sim, mas as explicações ficam na área com login. Sem entrar, respondo consultas diretas, como {EXEMPLOS_ABERTOS}.",
            f"As explicações são oferecidas na área com login. Por enquanto, posso responder consultas diretas, como {EXEMPLOS_ABERTOS}."]), True)
    return (random.choice([
        f"Não consegui entender isso como uma consulta. Experimente indicar um tema e um bairro, como {EXEMPLOS_ABERTOS}. "
        "Perguntas mais abertas eu respondo na área com login.",
        f"Ainda não entendi bem o que você precisa. Se puder, indique um tema e um bairro, como {EXEMPLOS_ABERTOS}. "
        "Para perguntas mais abertas, a área com login ajuda."]), True)


MSG_SEM_RESPOSTA = ("Não consegui responder isso com segurança agora. Se puder, reformule a pergunta "
                    "ou tente de novo em alguns instantes.")


class Roteador:
    def __init__(self, indicadores: list[Indicador], bairros: list[str],
                 modelo_aberto: Optional[Modelo], claude: Optional[Modelo], cota: Cota,
                 registrar: Optional[Callable[[Resposta, Optional[str]], None]] = None):
        self.indicadores = indicadores
        self.bairros = {normalizar(b): b for b in bairros}
        self.modelos = {Camada.MODELO_ABERTO: modelo_aberto, Camada.CLAUDE: claude}
        self.cota = cota
        self.registrar = registrar
        self.estatisticas: Counter = Counter()
        self._montar_vocabulario()

    # ---- correção ortográfica
    def _montar_vocabulario(self):
        """Palavras conhecidas (indicadores, bairros, termos de análise) e como mostrá-las, com acento."""
        self.exibir: dict[str, str] = {}
        fontes = [f for ind in self.indicadores for f in [ind.nome, *ind.sinonimos]] + list(self.bairros.values())
        for frase in fontes:
            for palavra in re.findall(r"[^\W\d_]+", frase):
                self.exibir.setdefault(normalizar(palavra), palavra)
        for palavra in (PALAVRAS_CHAVE + " " + TEXTO_NEUTRAS).split():
            self.exibir.setdefault(palavra, palavra)
        self.vocabulario = sorted(self.exibir)
        self.chaves = {w: chave_fonetica(w) for w in self.vocabulario}

    def _parecida(self, palavra: str) -> Optional[str]:
        """A palavra conhecida mais parecida (escrita ou pronúncia). Mais rígido em palavra curta, para não
        trocar palavra certa por outra ("custa" não vira "Costa")."""
        corte = 0.86 if len(palavra) <= 5 else 0.8
        chave, melhor, nota = chave_fonetica(palavra), None, 0.0
        for w in self.vocabulario:
            if abs(len(w) - len(palavra)) > 3:
                continue
            sm = difflib.SequenceMatcher(None, palavra, w)
            if sm.real_quick_ratio() < corte - 0.1:
                continue
            r = max(sm.ratio(), difflib.SequenceMatcher(None, chave, self.chaves[w]).ratio())
            if r >= corte and r > nota and palavra[0] == w[0]:
                melhor, nota = w, r
        return melhor

    def _corrigir(self, q: str) -> tuple[str, list[tuple[str, str]]]:
        """Corrige erros de digitação para palavras que o roteador conhece, palavra por palavra e depois
        por nome de bairro inteiro ("bom fin" -> "Bom Fim"). Só mexe no que é desconhecido e parecido."""
        palavras, trocas = [], []
        for palavra in q.split():
            palavra = re.sub(r"(.)\1{2,}", r"\1", palavra)               # "empresaaas" -> "empresas"
            if len(palavra) >= 4 and not palavra.isdigit() and palavra not in self.exibir and palavra not in STOP and palavra not in ALIAS:
                achada = self._parecida(palavra)
                if achada:
                    trocas.append((palavra, self.exibir[achada]))
                    palavra = achada
            palavras.append(palavra)
        usadas: set[int] = set()
        for norm, nome in sorted(self.bairros.items(), key=lambda kv: -len(kv[0])):   # nomes longos primeiro
            alvo = norm.split()
            k = len(alvo)
            achou = any(palavras[i:i + k] == alvo for i in range(len(palavras) - k + 1))
            if achou:
                for i in range(len(palavras) - k + 1):
                    if palavras[i:i + k] == alvo:
                        usadas.update(range(i, i + k))
                continue
            melhor, nota = None, 0.0
            for i in range(len(palavras) - k + 1):
                janela = palavras[i:i + k]
                if usadas & set(range(i, i + k)) or len(" ".join(janela)) < 5 or (k == 1 and janela[0] in self.exibir):
                    continue
                r = difflib.SequenceMatcher(None, " ".join(janela), norm).ratio()
                if r >= 0.85 and r > nota:
                    melhor, nota = i, r
            if melhor is not None:
                trocas.append((" ".join(palavras[melhor:melhor + k]), nome))
                palavras[melhor:melhor + k] = alvo
                usadas.update(range(melhor, melhor + k))
        return " ".join(palavras), trocas

    # ---- API pública
    def responder(self, pergunta: str, usuario_id: Optional[str] = None) -> Resposta:
        """usuario_id=None é anônimo: só a camada 1. As camadas 2 e 3 exigem login."""
        t0 = time.perf_counter()
        pergunta = mascarar_documentos((pergunta or "").strip())
        if not pergunta:
            r = Resposta("Escreva sua pergunta.", Camada.SEM_RESPOSTA, "pergunta vazia")
        elif len(pergunta) > MAX_CARACTERES:
            r = Resposta(f"Pergunta muito longa (máximo {MAX_CARACTERES} caracteres).",
                         Camada.SEM_RESPOSTA, "pergunta longa demais")
        else:
            r = self._rotear(pergunta, usuario_id)

        r.ms = (time.perf_counter() - t0) * 1000
        self.estatisticas[int(r.camada)] += 1
        log.info("camada=%d motivo=%r ms=%.0f tok_in=%d tok_out=%d logado=%s",
                 int(r.camada), r.motivo, r.ms, r.tokens_in, r.tokens_out, usuario_id is not None)
        if self.registrar:
            try:
                self.registrar(r, usuario_id)
            except Exception:
                log.exception("falha ao registrar uso")
        return r

    def _rotear(self, pergunta: str, usuario_id: Optional[str]) -> Resposta:
        q, trocas = self._corrigir(normalizar(pergunta))
        r = self._rotear_corrigida(pergunta, usuario_id, q)
        r.corrigidas = trocas if r.camada == Camada.CONSULTA else []
        return r

    def _conversa(self, q: str) -> tuple[Optional[Resposta], str]:
        """Cumprimentos, agradecimentos e perguntas sobre ela mesma. Devolve (resposta ou None, resto da pergunta)."""
        m = RE_SAUDACAO.match(q)
        saudacao, resto = (m.group(1), q[m.end():].strip()) if m else (None, q)
        if resto and not re.fullmatch(r"(tudo bem|tudo bom|como vai|como voce esta|e voce|td bem)", resto):
            if saudacao is None and not (RE_AGRADECE.search(resto) or RE_DESPEDE.search(resto) or RE_QUEM.search(resto)):
                return None, q
            if saudacao and not (RE_AGRADECE.search(resto) or RE_DESPEDE.search(resto) or RE_QUEM.search(resto)):
                return None, resto                       # "oi, quantas empresas..." segue como consulta
        if RE_AGRADECE.search(q):
            texto = random.choice(["Por nada! Se precisar de mais alguma informação, é só perguntar.",
                                   "Fico feliz em ajudar. Qualquer outra dúvida sobre Porto Alegre, estou à disposição.",
                                   "Disponha! Se quiser ver outro bairro ou outro indicador, é só dizer."])
        elif RE_DESPEDE.search(q):
            texto = random.choice(["Até mais! Volte sempre que precisar.", "Até logo! Foi um prazer ajudar.",
                                   "Até a próxima. Estarei por aqui quando precisar."])
        elif RE_QUEM.search(q):
            texto = (f"Eu sou a {NOME}, assistente do Invest POA. Consulto dados públicos de Porto Alegre, como empresas, população, "
                     "renda e emprego, bairro por bairro. Sem login, respondo consultas diretas; com login, também explico e analiso. "
                     "Em que posso ajudar?")
        elif saudacao:
            oi = saudacao.capitalize() if "bom" in saudacao or "boa" in saudacao else random.choice(["Olá", "Oi"])
            tudo = " Tudo bem por aqui, obrigada por perguntar!" if re.search(r"tudo|como vai|como voce", resto) else ""
            texto = f"{oi}!{tudo} " + random.choice([
                f"Eu sou a {NOME}, assistente do Invest POA. Posso informar quantas empresas existem, quanto as pessoas ganham e quantas "
                "moram em cada bairro de Porto Alegre. Em que posso ajudar?",
                f"Sou a {NOME}, do Invest POA. Consulto dados de empresas, renda, população e emprego da cidade, bairro por bairro. "
                "O que você gostaria de saber?"])
        else:
            return None, q
        return Resposta(texto, Camada.CONSULTA, "conversa", conversa=True), q

    def _rotear_corrigida(self, pergunta: str, usuario_id: Optional[str], q: str) -> Resposta:
        conversa, q = self._conversa(q)
        if conversa:
            return conversa
        params = self._extrair(q)
        if RE_CLAUDE.search(q) or len(q.split()) > LIMITE_PALAVRAS_LONGA:
            return self._escalar(pergunta, usuario_id, params, "análise ou planejamento")
        if RE_EXPLICACAO.search(q):
            return self._camada2(pergunta, usuario_id, params, "pedido de explicação")
        return self._tentar_camada1(pergunta, usuario_id, q, params)

    # ---- extração e casamento
    def _extrair(self, q: str) -> Parametros:
        p = Parametros()
        cheio = f" {q} "
        achados = [n for n in self.bairros if f" {n} " in cheio]
        if achados:
            p.bairro = self.bairros[max(achados, key=len)]
        m = re.search(r"\b(20\d{2})\b", q)
        if m:
            p.ano = int(m.group(1))
        for t in q.split():
            if t in MESES and len(t) > 3:        # abreviações ("set", "out") confundem com palavras comuns
                p.mes = MESES[t]
                break
        return p

    def _casar(self, q: str, params: Parametros) -> tuple[Optional[Indicador], float, int]:
        """Melhor indicador, cobertura da frase dele e quantas palavras da pergunta ficaram sem explicação."""
        ignorar = set(NEUTRAS)
        if params.bairro:
            ignorar |= tokens(params.bairro)
        if params.ano:
            ignorar.add(str(params.ano))
        ignorar |= {t for t in q.split() if t in MESES}
        tq = tokens(q) - ignorar
        melhor, chave_melhor = None, (-1.0, 0, 0)
        for ind in self.indicadores:
            tfs = [tokens(f) - NEUTRAS for f in [ind.nome, *ind.sinonimos]]   # neutras ("quantas") não contam na frase
            familia = set().union(*tfs)             # toda palavra do mesmo indicador explica a pergunta
            sobra = len((tq - familia) - MOLES)
            for tf in tfs:
                if not tf:
                    continue
                chave = (len(tf & tq) / len(tf), -sobra, len(tf))     # empate: o indicador que explica mais palavras
                if chave > chave_melhor:
                    melhor, chave_melhor = ind, chave
        if melhor is None:
            return None, 0.0, len(tq - MOLES)
        return melhor, chave_melhor[0], -chave_melhor[1]

    # ---- camada 1
    def _tentar_camada1(self, pergunta, usuario_id, q, params) -> Resposta:
        ind, score, sobra = self._casar(q, params)
        # Só responde sem IA quando o indicador explica a pergunta inteira.
        if not ind or score < 1.0 or sobra:
            return self._camada2(pergunta, usuario_id, params, "nenhum indicador reconhecido")
        if ind.exige_bairro and not params.bairro:
            return Resposta(random.choice([f"De qual bairro você gostaria de saber {ind.nome.lower()}?",
                                           f"Para essa informação, preciso saber o bairro. Qual deles você quer consultar?"]),
                            Camada.CONSULTA, f"{ind.id}: falta bairro")
        if params.mes or (params.ano and not ind.aceita_ano):
            return self._camada2(pergunta, usuario_id, params, f"{ind.id}: período não suportado")
        dado = ind.consulta(params)
        onde = params.bairro or "Porto Alegre"
        if dado is None:   # dado ausente é "sem informação", nunca zero e nunca motivo para gastar IA
            return Resposta(random.choice([
                f"Não encontrei {ind.nome.lower()} para {onde} nos dados que tenho. Pode ser que essa informação não exista para esse "
                "local ou período. Posso tentar outro bairro ou outro indicador?",
                f"Para {onde}, não tenho {ind.nome.lower()} nos dados disponíveis. Se quiser, consulto outro bairro ou outro indicador."]),
                            Camada.CONSULTA, f"{ind.id}: sem dado")
        if isinstance(dado.valor, list):
            return self._resposta_lista(ind, dado, params)
        reais = dado.unidade == "R$"
        ficha = {"nome": ind.nome, "onde": onde, "periodo": dado.periodo,
                 "valor": ("R$ " if reais else "") + self._formatar(dado.valor), "unidade": "" if reais else dado.unidade,
                 "fonte": dado.fonte, "atualizado_em": dado.atualizado_em}
        return Resposta(self._humana(ind, dado, params), Camada.CONSULTA,
                        f"indicador reconhecido: {ind.id}", fontes=[dado.fonte], dado=ficha)

    # ---- camadas 2, 3 e 4
    def _chamar(self, camada: Camada, pergunta: str, params: Parametros, motivo: str,
                aviso: str = "") -> Optional[Resposta]:
        """Uma tentativa em uma camada. None se o modelo não existe, falhou ou não soube."""
        modelo = self.modelos.get(camada)
        if modelo is None:
            return None
        contexto, fontes = self._contexto(normalizar(pergunta), params, amplo=camada >= Camada.CLAUDE)
        try:
            s = modelo.responder(SISTEMA_POR_CAMADA[camada], pergunta, contexto)
        except Exception as e:  # fora do ar, timeout, chave inválida etc.
            log.warning("camada %d falhou: %s", int(camada), e)
            return None
        if not s.texto or NAO_SEI in s.texto:
            return None
        return Resposta(s.texto + aviso, camada, motivo, fontes=fontes,
                        tokens_in=s.tokens_in, tokens_out=s.tokens_out)

    def _camada2(self, pergunta, usuario_id, params, motivo, aviso: str = "",
                 pode_subir: bool = True) -> Resposta:
        if usuario_id is None:      # camadas 2 e 3 ficam atrás do login
            texto, convida = msg_login(motivo)
            return Resposta(texto, Camada.SEM_RESPOSTA, motivo + "; anônimo", exige_login=convida)
        r = self._chamar(Camada.MODELO_ABERTO, pergunta, params, motivo, aviso)
        if r:
            return r
        if pode_subir:
            return self._escalar(pergunta, usuario_id, params,
                                 f"{motivo}; modelo aberto sem resposta", ja_tentou_aberto=True)
        return Resposta(MSG_SEM_RESPOSTA, Camada.SEM_RESPOSTA, f"{motivo}; sem resposta")

    def _escalar(self, pergunta, usuario_id, params, motivo: str, ja_tentou_aberto: bool = False) -> Resposta:
        """Camada 3 (Claude). Sem cota ou se o Claude falhar, desce para a camada 2. Sem login nem chega aqui."""
        aviso = ""
        if usuario_id is None:
            texto, convida = msg_login(motivo)
            return Resposta(texto, Camada.SEM_RESPOSTA, motivo + "; anônimo", exige_login=convida)
        if not self.cota.reservar(usuario_id, Camada.CLAUDE):
            motivo += "; cota esgotada"
            aviso = AVISO_COTA
        else:
            r = self._chamar(Camada.CLAUDE, pergunta, params, motivo)
            if r:
                return r
            self.cota.devolver(usuario_id, Camada.CLAUDE)      # falhou: não gasta a cota do usuário
            motivo += "; Claude indisponível"
        if ja_tentou_aberto:
            return Resposta(MSG_SEM_RESPOSTA + aviso, Camada.SEM_RESPOSTA, motivo)
        return self._camada2(pergunta, usuario_id, params, motivo, aviso, pode_subir=False)

    # ---- apoio
    def _contexto(self, q: str, params: Parametros, amplo: bool = False) -> tuple[str, list[str]]:
        """Dados da camada 1 que ajudam as camadas 2 a 4 (grátis, vêm do banco).

        amplo=True (análises) traz todos os indicadores do bairro/cidade; senão só os citados."""
        linhas, fontes = [], []
        tq = tokens(q)
        for ind in self.indicadores:
            tf = tokens(ind.nome)
            citado = bool(tf) and len(tf & tq) / len(tf) >= 0.5
            if not (citado or amplo) or (ind.exige_bairro and not params.bairro):
                continue
            try:
                d = ind.consulta(params)
            except Exception as e:
                log.warning("consulta %s falhou: %s", ind.id, e)
                d = None
            if d is not None:
                linhas.append(self._frase(ind, d, params))
                if d.fonte not in fontes:
                    fontes.append(d.fonte)
        return "\n".join(linhas), fontes

    @staticmethod
    def _formatar(v) -> str:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return str(v)
        if isinstance(v, float) and not v.is_integer():
            return f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return f"{int(v):,}".replace(",", ".")

    def _resposta_lista(self, ind: Indicador, d: Dado, p: Parametros) -> Resposta:
        """Ranking (ex.: ocupações que mais contrataram): as cinco primeiras, com número e salário de entrada."""
        top = d.valor[:5]
        itens = [{"nome": n, "valor": self._formatar(adm), "unidade": "admissões",
                  "extra": f"salário mediano de entrada R$ {self._formatar(sal)}" if sal else ""} for n, adm, sal in top]
        aviso = ("Esse dado só existe para a cidade inteira, não por bairro, então mostro o de Porto Alegre. "
                 if p.bairro else "")
        texto = (f"{aviso}As cinco ocupações que mais contrataram em Porto Alegre nos últimos 12 meses ({d.periodo}) estão abaixo. "
                 f"A que mais admitiu foi {top[0][0]}, com {self._formatar(top[0][1])} admissões.")
        ficha = {"nome": ind.nome, "onde": "Porto Alegre", "periodo": d.periodo, "itens": itens,
                 "fonte": d.fonte, "atualizado_em": d.atualizado_em}
        return Resposta(texto, Camada.CONSULTA, f"indicador reconhecido: {ind.id}", fontes=[d.fonte], dado=ficha)

    @classmethod
    def _valor_txt(cls, d: Dado) -> str:
        if d.unidade == "R$":
            return "R$ " + cls._formatar(d.valor)
        return cls._formatar(d.valor) + ("%" if d.unidade == "%" else "")

    def _humana(self, ind: Indicador, d: Dado, p: Parametros) -> str:
        """A resposta da camada 1 em linguagem natural, com contexto (média da cidade ou fatia do total)."""
        if not ind.modelo:
            return self._frase(ind, d, p)
        onde = p.bairro or "Porto Alegre"
        frase = random.choice(ind.modelo.split("|")).format(onde=onde, valor=self._valor_txt(d), ano=d.periodo, periodo=f" em {p.ano}" if p.ano else "",
                                  recorte=f" em {p.ano}" if p.ano else " nos últimos 12 meses").replace(" ()", "")
        return " ".join(x for x in (frase, self._comparar(ind, d, p), self._proximo(ind, p)) if x)

    def _proximo(self, ind: Indicador, p: Parametros) -> str:
        """De vez em quando, uma sugestão curta do que ver em seguida (tom de atendimento, sem insistir)."""
        if not ind.proximo or random.random() > 0.4:
            return ""
        outro = next((i for i in self.indicadores if i.id == ind.proximo), None)
        if outro is None:
            return ""
        onde = f"para {p.bairro or 'Porto Alegre'}"
        return random.choice([f"Se quiser, também posso mostrar {outro.nome.lower()} {onde}.",
                              f"Posso trazer também {outro.nome.lower()} {onde}, se isso ajudar."])

    def _comparar(self, ind: Indicador, d: Dado, p: Parametros) -> str:
        if not p.bairro or not ind.tipo or not isinstance(d.valor, (int, float)):
            return ""
        try:
            cidade = ind.consulta(Parametros(ano=p.ano))
        except Exception:
            return ""
        if cidade is None or not isinstance(cidade.valor, (int, float)) or not cidade.valor:
            return ""
        if ind.tipo == "taxa":
            return f"Para comparar, a média de Porto Alegre é {self._valor_txt(cidade)}."
        fatia = 100 * d.valor / cidade.valor
        return f"Isso é cerca de {self._formatar(round(fatia, 1))}% do total de Porto Alegre." if 0.1 <= fatia <= 100 else ""

    @classmethod
    def _frase(cls, ind: Indicador, d: Dado, p: Parametros) -> str:
        if isinstance(d.valor, list):
            lista = "; ".join(f"{n} ({cls._formatar(adm)} admissões" + (f", salário mediano de entrada R$ {cls._formatar(sal)})" if sal else ")")
                              for n, adm, sal in d.valor)
            return f"{ind.nome} em Porto Alegre ({d.periodo}): {lista}. Fonte: {d.fonte}, atualizado em {d.atualizado_em}."
        onde = f" em {p.bairro}" if p.bairro else " em Porto Alegre"
        per = f" ({d.periodo})" if d.periodo else ""
        valor = f"R$ {cls._formatar(d.valor)}" if d.unidade == "R$" else f"{cls._formatar(d.valor)} {d.unidade}"
        return (f"{ind.nome}{onde}{per}: {valor}".rstrip() +
                f". Fonte: {d.fonte}, atualizado em {d.atualizado_em}.")
