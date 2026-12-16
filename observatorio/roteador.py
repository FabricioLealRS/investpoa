"""Roteador de três camadas da Rê, a assistente do InvestPOA.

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
import os
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from typing import Callable, Optional, Protocol

from .identidade import PRODUTO
from .compreensao import (APELIDOS, NOMES_SETOR, PALAVRAS_SETOR, RE_BAIRRO_PALAVRA, RE_CIDADE, RE_COMPARA, RE_MAIS,
                          RE_MENOS, RE_INVERSO, RE_NAO, RE_SEGUE, RE_SIM, RE_ZONA, IndiceBairros, achar_setor,
                          APELIDOS_GLOSSARIO, GLOSSARIO, NOMES_FONTE, NOMES_FONTE_DE, RE_DEFINICAO, RE_DEF_PALAVRAS, pede_definicao,
                          com_preposicoes, preposicao, IndiceOcupacoes, OcupacaoAchada, raiz_ocup, RE_OCUP_INTENCAO)

log = logging.getLogger("investpoa.roteador")

NAO_SEI = "[NAO_SEI]"
MAX_CARACTERES = 1000
NOME = PRODUTO['assistente']
AVANCADO = os.environ.get("INVESTPOA_ASSISTENTE_AVANCADO") == "1"   # conversa aberta (camada 2) e análise (camada 3), escondidas por ora
AVISO_COTA = ("\n\nSua cota diária de respostas detalhadas terminou por hoje, então esta resposta veio da camada de explicação, "
              "que é mais simples. Amanhã a resposta detalhada volta a ficar disponível.")


class Camada(IntEnum):
    SEM_RESPOSTA = 0      # nada respondeu (limite, falha, pergunta inválida)
    CONSULTA = 1
    MODELO_ABERTO = 2
    CLAUDE = 3


# --------------------------------------------------------------------------- texto

STOP = {
    "a", "o", "as", "os", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas",
    "qual", "quais", "e", "para", "por", "um", "uma", "que", "foi", "sao", "me", "diga",
    "porque", "tem", "tudo", "sobre", "hoje", "atual", "ao", "aos", "com",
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
RE_NOME = re.compile(r"\b(por ?que (o nome |se chama |voce se chama |te chamam |tem esse nome )?(e )?(a )?re|por ?que (esse|o) nome|de onde (vem|veio) (o seu |o teu |o |seu |teu )?nome|"
                     r"(qual|que) (e |eh )?(o )?(significado|origem) (do |de )?(seu |teu |o )?nome|por ?que (voce|vc|tu) (se )?chama)\b")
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
                 "quantidade porto alegre poa cidade capital municipio ainda hoje no momento")
NEUTRAS = tokens(TEXTO_NEUTRAS)

# Palavras de enchimento que não mudam o indicador pedido ("gostaria de saber quantas empresas...").
MOLES = tokens("quem teve tiveram houve aconteceu mais principais maiores top 3 5 10 tres cinco dez percentual porcentagem proporcao medio empresa negocio bairro regiao area zona local dados dado informacao informe informar valor atual atualmente "
               "gostaria queria quero saber favor pode poderia voce sabe mostre mostra dizer diga fale falar ver preciso "
               "tem existe existem compare comparar comparando comparacao versus vs contra diferenca entre ranking top "
               "maior menor menores menos lider primeiros ultimos alto alta baixo baixa qual quais com cada mostrar "
               "comparada comparado x muito muita muitos muitas pouco pouca poucos poucas fala conta")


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
    setor: Optional[str] = None           # letra da seção CNAE
    setor_aprox: bool = False             # a pessoa citou uma atividade ("restaurante"), não o setor
    setor_citado: str = ""
    bairros: list = field(default_factory=list)          # todos os bairros citados (comparação)
    bairro_duvida: list = field(default_factory=list)    # candidatos quando o nome serve a vários bairros
    entidades: set = field(default_factory=set)          # palavras da pergunta já usadas por bairro ou setor
    trocas: list = field(default_factory=list)           # apelidos e partes de nome entendidos: [(escrito, bairro)]
    herdado: bool = False                                # o indicador veio da resposta anterior ("e isso é muito?")
    ocupacao: Optional[OcupacaoAchada] = None            # profissão da CBO citada ("faxineira", "motorista de ônibus")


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
    pergunta: str = ""                                 # como a Rê sugere a pergunta: "Quantas empresas ativas há em {onde}?"
    pistas: list = field(default_factory=list)         # palavras soltas que lembram o indicador: pedem confirmação
    exige_setor: bool = False                          # só faz sentido com um setor (seção CNAE)
    aceita_setor: bool = False                         # responde também recortado por setor (mesmo indicador)
    so_cidade: bool = False                            # o dado só existe para a cidade inteira
    ranking: bool = True                               # pode ordenar os bairros por ele
    nota_bairro: str = ""                              # ressalva de método quando o valor é de um bairro
    definicao: str = ""                                # chave da definição do botão "i" das telas (static/info.js)
    definicao_bairro: str = ""                         # outra definição quando o valor é de um bairro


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
    sugestoes: list = field(default_factory=list)    # "Você quis dizer...?": [{"texto": ..., "escolha": {...}}]
    contexto: Optional[dict] = None                  # o que foi respondido, para a próxima pergunta ("e no Bom Fim?")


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
    f"Você é a {NOME}, assistente do InvestPOA, que apresenta Porto Alegre a quem tem ou quer abrir uma empresa. "
    "Seu tom é profissional e simpático: cordial, claro e confiante, como uma guia atenciosa que conhece bem a cidade. "
    "Fale em primeira pessoa, em português do Brasil, com frases curtas e sem jargão. Trate a pessoa com respeito, sem excesso de "
    "intimidade, sem gírias e sem piadas; um toque leve de simpatia basta. Vá direto ao ponto e varie a forma de abrir a resposta, "
    "sem repetir sempre 'Claro!' ou 'Ótima pergunta!'. Cite o nome do bairro e explique o que o número significa na prática, "
    "com uma comparação simples quando ajudar. Quando não tiver o dado, diga com franqueza e ofereça o que dá para ver. "
    "Se a pergunta for vaga, pergunte o que falta. Quando fizer sentido, feche com uma sugestão curta do próximo passo. "
    "Nunca invente número. Você descreve e explica os dados oficiais; não emite parecer, recomendação, projeção nem análise de "
    "viabilidade de um negócio específico. Se pedirem isso, diga com gentileza que não faz e sugira procurar um profissional "
    "habilitado, oferecendo os números que ajudam a pessoa a pensar no assunto."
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


def msg_sem_avancado(motivo: str) -> tuple[str, bool]:
    """Com as camadas 2 e 3 escondidas, não há convite a entrar: a Rê diz o que sabe responder."""
    if "explicação" in motivo:
        return (random.choice([
            "Não peguei de qual dado você quer a explicação. Me diga o nome do indicador, como “renda média” ou “empresas por mil "
            "moradores”, e eu explico o que é e como ler o número.",
            "Explico com gosto, mas preciso saber de qual dado: por exemplo “o que é MEI” ou “explique a renda do Bom Fim”."]), False)
    return (random.choice([
        f"Essa eu ainda não sei responder. O que eu faço bem é mostrar os dados de Porto Alegre por bairro, como {EXEMPLOS_ABERTOS}, "
        "e explicar o que cada indicador significa.",
        f"Não consegui entender direito. Tente indicar um tema e um bairro, como {EXEMPLOS_ABERTOS}. Também explico qualquer indicador "
        "se você perguntar “o que é…”."]), False)


def msg_login(motivo: str) -> tuple[str, bool]:
    """Texto para quem não entrou e pediu algo das camadas 2 ou 3. Devolve (texto, convida_a_entrar)."""
    if "período não suportado" not in motivo and not AVANCADO:
        return msg_sem_avancado(motivo)
    if "período não suportado" in motivo:
        return (random.choice([
            "Para esse indicador eu só tenho o valor mais recente, sem detalhar por ano ou mês. Se perguntar sem o período, respondo na hora.",
            "Esse indicador eu mostro apenas na versão mais recente, sem recorte por ano ou mês. Pergunte sem o período e eu respondo."]), False)
    if "análise" in motivo:
        return (random.choice([
            f"Essa pergunta pede uma resposta detalhada: preciso cruzar vários dados com calma, e esse trabalho fica na área com login. "
            f"Sem entrar, respondo consultas diretas, como {EXEMPLOS_ABERTOS}.",
            f"Uma resposta como essa exige cruzar vários indicadores, e eu a ofereço na área com login. Enquanto isso, "
            f"posso responder consultas diretas, como {EXEMPLOS_ABERTOS}."]), True)
    if "explicação" in motivo:
        return (random.choice([
            "Não reconheci qual dado você quer que eu explique. Diga o nome do indicador, como “renda média” ou “empresas por mil "
            "moradores”, e eu explico o que é, como é calculado e como ler o número. Explicações mais abertas, que cruzam vários "
            "dados, ficam na área com login.",
            "Explico com prazer, mas preciso saber de qual dado: por exemplo “o que é MEI” ou “explique a renda do Bom Fim”. "
            "Perguntas mais abertas, que cruzam vários dados, ficam na área com login."]), True)
    return (random.choice([
        f"Não consegui entender isso como uma consulta. Experimente indicar um tema e um bairro, como {EXEMPLOS_ABERTOS}. "
        "Perguntas mais abertas eu respondo na área com login.",
        f"Ainda não entendi bem o que você precisa. Se puder, indique um tema e um bairro, como {EXEMPLOS_ABERTOS}. "
        "Para perguntas mais abertas, a área com login ajuda."]), True)


# "quais profissões pagam mais?": ranking das ocupações pelo salário de entrada (CAGED)
RE_RANK_OCUP = re.compile(r"\b(profiss\w*|ocupac\w*|cargos?|funcoes|carreiras?)\b")
RE_OCUP_PAGA = re.compile(r"\b(pag\w*|ganh\w*|salarios?|remuner\w*|renda)\b")
RE_OCUP_MEDIA = re.compile(r"\b(renda|medio|media|remuneracao|em geral)\b")
RE_OCUP_QUANTOS = re.compile(r"\b(quantos|quantas|numero)\b.*\b(trabalham|tem|ha|existem|exist\w*|atuam|sao)\b")

MSG_SEM_RESPOSTA = ("Não consegui responder isso com segurança agora. Se puder, reformule a pergunta "
                    "ou tente de novo em alguns instantes.")


class Roteador:
    def __init__(self, indicadores: list[Indicador], bairros: list[str],
                 modelo_aberto: Optional[Modelo], claude: Optional[Modelo], cota: Cota,
                 registrar: Optional[Callable[[Resposta, Optional[str]], None]] = None,
                 setores: Optional[dict[str, str]] = None, definicoes: Optional[dict[str, dict]] = None,
                 ocupacoes: Optional[Callable[[], Optional[dict]]] = None):
        self.indicadores = indicadores
        self.por_id = {i.id: i for i in indicadores}
        self.bairros = {normalizar(b): b for b in bairros}
        self.indice = IndiceBairros(self.bairros)
        self.nomes_setor = setores or NOMES_SETOR
        self.definicoes = definicoes or {}
        self.titulos_def = {k: tokens(d["t"]) - MOLES - NEUTRAS for k, d in self.definicoes.items()}
        self.modelos = {Camada.MODELO_ABERTO: modelo_aberto, Camada.CLAUDE: claude}
        self.cota = cota
        self.registrar = registrar
        self.estatisticas: Counter = Counter()
        self.ocupacoes = ocupacoes
        self._ix_ocup: Optional[IndiceOcupacoes] = None
        self._ix_ocup_n = -1
        self._ocup_memo: Optional[tuple] = None
        self._montar_vocabulario()

    # ---- correção ortográfica
    def _montar_vocabulario(self):
        """Palavras conhecidas (indicadores, bairros, setores, termos de análise) e como mostrá-las, com acento."""
        self.exibir: dict[str, str] = {}
        fontes = ([f for ind in self.indicadores for f in [ind.nome, *ind.sinonimos, *ind.pistas]] + list(self.bairros.values())
                  + list(self.nomes_setor.values()) + [d["t"] for d in self.definicoes.values()])
        for frase in fontes:
            for palavra in re.findall(r"[^\W\d_]+", frase):
                self.exibir.setdefault(normalizar(palavra), palavra)
        extras = " ".join([PALAVRAS_CHAVE, TEXTO_NEUTRAS, PALAVRAS_SETOR, " ".join(APELIDOS),
                           "zona regiao norte leste oeste bairro bairros maior maiores menor menores ranking compare comparar "
                           "versus contra comparada comparado explique explica significa calculado calcula fonte definicao "
                           "mede medem indica indicam mostra mostram representa funciona serve significa calcula calculado calculada calculo medido medida "
                           "estimado estimada definido definida obtido obtida origem metodologia contado contada contados contadas contam "
                           "calculam calculados calculadas medidos medidas feito feita "
                           "mei cnae rais caged censo simples microempreendedor isso exato exatamente correto certo beleza obrigado obrigada gostaria queria saber"])
        for palavra in extras.split():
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

    @staticmethod
    def _so_flexao(a: str, b: str) -> bool:
        """As duas palavras só diferem no gênero ou no número ("calculada"/"calculado", "empresa"/"empresas")."""
        corta = lambda w: re.sub(r"(as|os|es|am|em|a|o|s|m)$", "", w)
        return corta(a) == corta(b)

    def _corrigir(self, q: str) -> tuple[str, list[tuple[str, str]]]:
        """Corrige erros de digitação para palavras que o roteador conhece, palavra por palavra e depois
        por nome de bairro inteiro ("bom fin" -> "Bom Fim"). Só mexe no que é desconhecido e parecido."""
        palavras, trocas = [], []
        for palavra in q.split():
            palavra = re.sub(r"(.)\1{2,}", r"\1", palavra)               # "empresaaas" -> "empresas"
            if (len(palavra) >= 4 and not palavra.isdigit() and palavra not in self.exibir and palavra not in STOP and palavra not in ALIAS
                    and not self._palavra_ocup(palavra)):
                achada = self._parecida(palavra)
                if achada:
                    if not self._so_flexao(palavra, achada):          # "calculada" -> "calculado" não precisa aparecer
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
    def responder(self, pergunta: str, usuario_id: Optional[str] = None, contexto: Optional[dict] = None,
                  escolha: Optional[dict] = None) -> Resposta:
        """usuario_id=None é anônimo: só a camada 1. As camadas 2 e 3 exigem login.

        contexto: o que a Rê respondeu por último ({"indicador", "bairro", "setor", "pendente"}), para entender
        continuações ("e no Bom Fim?") e respostas a uma sugestão ("sim"). escolha: uma sugestão clicada, que
        a Rê responde sem interpretar texto."""
        t0 = time.perf_counter()
        pergunta = mascarar_documentos((pergunta or "").strip())
        if escolha:
            r = self._por_escolha(escolha)
        elif not pergunta:
            r = Resposta("Escreva sua pergunta.", Camada.SEM_RESPOSTA, "pergunta vazia")
        elif len(pergunta) > MAX_CARACTERES:
            r = Resposta(f"Pergunta muito longa (máximo {MAX_CARACTERES} caracteres).",
                         Camada.SEM_RESPOSTA, "pergunta longa demais")
        else:
            r = self._rotear(pergunta, usuario_id, contexto if isinstance(contexto, dict) else {})

        r.texto = com_preposicoes(r.texto, self.bairros.values())
        for sg in r.sugestoes:
            sg["texto"] = com_preposicoes(sg["texto"], self.bairros.values())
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

    def _rotear(self, pergunta: str, usuario_id: Optional[str], ctx: dict) -> Resposta:
        q, trocas = self._corrigir(normalizar(pergunta))
        r = self._rotear_corrigida(pergunta, usuario_id, q, ctx)
        r.corrigidas = (trocas + r.corrigidas) if r.camada == Camada.CONSULTA and not r.conversa else []
        return r

    def _conversa(self, q: str) -> tuple[Optional[Resposta], str]:
        """Cumprimentos, agradecimentos e perguntas sobre ela mesma. Devolve (resposta ou None, resto da pergunta)."""
        m = RE_SAUDACAO.match(q)
        saudacao, resto = (m.group(1), q[m.end():].strip()) if m else (None, q)
        if resto and not re.fullmatch(r"(tudo bem|tudo bom|como vai|como voce esta|e voce|td bem)", resto):
            if saudacao is None and not (RE_AGRADECE.search(resto) or RE_DESPEDE.search(resto) or RE_QUEM.search(resto) or RE_NOME.search(resto)):
                return None, q
            if saudacao and not (RE_AGRADECE.search(resto) or RE_DESPEDE.search(resto) or RE_QUEM.search(resto) or RE_NOME.search(resto)):
                return None, resto                       # "oi, quantas empresas..." segue como consulta
        if RE_AGRADECE.search(q):
            texto = random.choice(["Por nada! Se precisar de mais alguma informação, é só perguntar.",
                                   "Fico feliz em ajudar. Qualquer outra dúvida sobre Porto Alegre, estou à disposição.",
                                   "Disponha! Se quiser ver outro bairro ou outro indicador, é só dizer."])
        elif RE_DESPEDE.search(q):
            texto = random.choice(["Até mais! Volte sempre que precisar.", "Até logo! Foi um prazer ajudar.",
                                   "Até a próxima. Estarei por aqui quando precisar."])
        elif RE_NOME.search(q):
            texto = random.choice([
                "Por causa da Redenção, o parque que todo porto-alegrense conhece. Aquele do Brique no domingo, do chimarrão na grama, do "
                "Monumento ao Expedicionário. É onde a cidade se encontra, e a ideia é que eu seja um pouco isso aqui: um ponto de "
                "encontro com os dados de Porto Alegre.",
                "É por causa da Redenção! O Parque Farroupilha, com o Brique, o Expedicionário e todo mundo tomando chimarrão. Queria um "
                "nome que lembrasse um lugar de encontro da cidade, e é isso que tento ser com os dados."])
        elif RE_QUEM.search(q):
            texto = (f"Eu sou a {NOME}, assistente do InvestPOA. Consulto dados públicos de Porto Alegre, como empresas, população, "
                     "renda e emprego, bairro por bairro. Respondo consultas diretas e explico cada indicador. "
                     "Em que posso ajudar?")
        elif saudacao:
            oi = saudacao.capitalize() if "bom" in saudacao or "boa" in saudacao else random.choice(["Olá", "Oi"])
            tudo = " Tudo bem por aqui, obrigada por perguntar!" if re.search(r"tudo|como vai|como voce", resto) else ""
            texto = f"{oi}!{tudo} " + random.choice([
                f"Eu sou a {NOME}, assistente do InvestPOA. Posso informar quantas empresas existem, quanto as pessoas ganham e quantas "
                "moram em cada bairro de Porto Alegre. Em que posso ajudar?",
                f"Sou a {NOME}, do InvestPOA. Consulto dados de empresas, renda, população e emprego da cidade, bairro por bairro. "
                "O que você gostaria de saber?"])
        else:
            return None, q
        return Resposta(texto, Camada.CONSULTA, "conversa", conversa=True), q

    def _rotear_corrigida(self, pergunta: str, usuario_id: Optional[str], q: str, ctx: dict) -> Resposta:
        conversa, q = self._conversa(q)
        if conversa:
            return conversa
        pendente = ctx.get("pendente") if isinstance(ctx.get("pendente"), dict) else None
        if pendente and RE_SIM.match(q):
            return self._por_escolha(pendente)
        if pendente and RE_NAO.match(q):
            return Resposta(random.choice([
                "Tudo bem! Me conte com outras palavras o que você procura, citando o tema e, se quiser, o bairro.",
                "Sem problema. Pode reformular? Ajuda dizer o tema (empresas, renda, população, emprego) e o bairro."]),
                Camada.CONSULTA, "sugestão recusada", conversa=True, sugestoes=self._sugestoes([], Parametros()))

        params = self._extrair(q)
        cands = self._casar(q, params)
        ind, score, sobra = cands[0] if cands else (None, 0.0, 0)
        ind, score, sobra = self._herdar(q, params, ctx, ind, score, sobra)
        anterior = self.por_id.get(ctx.get("indicador") or "")
        if pede_definicao(q) and anterior and (ind is None or score < 0.5) and not params.setor:   # "e isso é muito?"
            ind, score, sobra = anterior, 1.0, 0
            params.herdado = True
            if not params.bairros and ctx.get("bairro") in self.bairros.values():
                params.bairro, params.bairros = ctx["bairro"], [ctx["bairro"]]
            if anterior.exige_setor and ctx.get("setor") in self.nomes_setor:
                params.setor = ctx["setor"]

        if {"mei", "meis", "microempreendedor", "microempreendedores"} & set(q.split()) and (ind is None or score < 1.0):
            return Resposta(self._texto_glossario("mei"), Camada.CONSULTA, "explicação: mei", sugestoes=self._sugestoes([], params))
        if params.ocupacao and pede_definicao(q) and any(APELIDOS_GLOSSARIO.get(w, w) in GLOSSARIO for w in q.split()):
            params.ocupacao = None                           # "porque não usamos MEI" é sobre o termo, não uma profissão
        if params.ocupacao and (ind is None or score < 1.0 or sobra > 0 or ind.id in self.OCUP_IND):
            return self._resposta_ocupacao(q, params)
        if RE_RANK_OCUP.search(q) and RE_OCUP_PAGA.search(q) and (RE_MAIS.search(q) or RE_MENOS.search(q)):
            return self._ranking_ocupacoes(menor=bool(RE_MENOS.search(q)))
        r = self._decidir(pergunta, usuario_id, q, params, ind, score, sobra, cands)
        if r.camada == Camada.SEM_RESPOSTA and not r.sugestoes:
            r.sugestoes = self._sugestoes(cands, params)        # sem resposta: ao menos o que dá para responder já
        return r

    def _decidir(self, pergunta, usuario_id, q, params, ind, score, sobra, cands) -> Resposta:
        completo = ind is not None and score >= 1.0 and sobra == 0
        if RE_ZONA.search(q) and not params.bairro:
            return self._resposta_zona(ind if completo else None, params)
        if params.bairro_duvida:
            return self._duvida_bairro(ind if ind and score >= 0.5 else None, params)
        quer_ranking = (not params.bairro and RE_BAIRRO_PALAVRA.search(q) and (RE_MAIS.search(q) or RE_MENOS.search(q)))
        if quer_ranking and completo:
            return self._ranking(ind, params, crescente=bool(RE_MENOS.search(q)) != bool(RE_INVERSO.search(q)))
        if quer_ranking and ind is not None and score >= 0.5 and sobra <= 2 and ind.ranking and not params.setor:
            menor = bool(RE_MENOS.search(q)) != bool(RE_INVERSO.search(q))      # "mais pobres" = menor renda
            return self._confirmar(ind, params, cands, modo="ranking_menor" if menor else "ranking")
        if len(params.bairros) >= 2 and completo and not params.setor_aprox:
            return self._comparacao(ind, params)
        if pede_definicao(q):
            r = self._explicar(q, params, ind, score, sobra)
            if r is not None:
                return r
        # "compare a renda do Bom Fim com a cidade": a comparação simples é consulta, não análise
        analise = RE_CLAUDE.search(RE_COMPARA.sub(" ", q) if completo else q) or len(q.split()) > LIMITE_PALAVRAS_LONGA
        if analise:
            return self._escalar(pergunta, usuario_id, params, "análise ou planejamento")
        if RE_EXPLICACAO.search(q):
            return self._camada2(pergunta, usuario_id, params, "pedido de explicação")
        return self._tentar_camada1(pergunta, usuario_id, q, params, ind, score, sobra, cands)

    # ---- extração e casamento
    def _extrair(self, q: str) -> Parametros:
        p = Parametros()
        achados = self.indice.achar(q)
        p.bairros, p.bairro_duvida, p.trocas = achados.nomes, achados.duvida, achados.trocas
        p.entidades |= achados.palavras
        if p.bairros:
            p.bairro = p.bairros[0]
        resto = " ".join(w for w in q.split() if w not in achados.palavras)
        setor = achar_setor(resto)
        ix = self._indice_ocup()
        ocup = ix.achar(resto) if ix is not None else None
        if ocup and setor and set(setor.palavras) & ocup.palavras:
            if RE_OCUP_INTENCAO.search(q):
                setor = None                    # "quanto ganha um médico": a profissão, não o setor
            else:
                ocup = None                     # "dentista no Bom Fim": o setor (empresas), como antes
        if ocup:
            p.ocupacao = ocup
            p.entidades |= ocup.palavras
        if setor:
            p.setor, p.setor_aprox, p.setor_citado = setor.letra, setor.aproximado, setor.citado
            p.entidades |= set(setor.palavras)
        m = re.search(r"\b(20\d{2})\b", q)
        if m:
            p.ano = int(m.group(1))
        for t in q.split():
            if t in MESES and len(t) > 3:        # abreviações ("set", "out") confundem com palavras comuns
                p.mes = MESES[t]
                break
        return p

    def _casar(self, q: str, params: Parametros) -> list[tuple[Indicador, float, int]]:
        """Indicadores candidatos, do mais provável ao menos: (indicador, cobertura da frase, palavras sem explicação).

        Cobertura 1 com zero sobra é certeza; abaixo disso a Rê pergunta antes. Uma "pista" (palavra solta que
        lembra o indicador, como "rico" para renda) vale 0,6: suficiente para sugerir, nunca para responder."""
        ignorar = set(NEUTRAS) | tokens(" ".join(params.entidades))
        if params.ano:
            ignorar.add(str(params.ano))
        ignorar |= {t for t in q.split() if t in MESES}
        tq = tokens(q) - ignorar
        notas = []
        for ind in self.indicadores:
            tfs = [tokens(f) - NEUTRAS for f in [ind.nome, *ind.sinonimos]]   # neutras ("quantas") não contam na frase
            familia = set().union(*tfs)             # toda palavra do mesmo indicador explica a pergunta
            tfs = [tf - MOLES or tf for tf in tfs]  # "mais", "principais" sozinhos não aproximam um indicador
            pistas = tokens(" ".join(ind.pistas))
            sobra = len((tq - familia - pistas) - MOLES)
            melhor = (0.0, -sobra, 0)
            for tf in tfs:
                if tf:
                    melhor = max(melhor, (len(tf & tq) / len(tf), -sobra, len(tf)))   # empate: o que explica mais palavras
            if melhor[0] < 0.6 and tq & pistas:
                melhor = (0.6, -sobra, 0)
            if melhor[0] > 0:
                notas.append((melhor, ind))
        notas.sort(key=lambda x: x[0], reverse=True)
        return [(ind, n[0], -n[1]) for n, ind in notas]

    def _herdar(self, q, params, ctx, ind, score, sobra):
        """Continuação da conversa: "e no Bom Fim?" herda o indicador; "e a renda?" herda o bairro."""
        anterior = self.por_id.get(ctx.get("indicador") or "")
        if anterior is None:
            return ind, score, sobra
        segue = bool(RE_SEGUE.match(q))
        novo_lugar = bool(params.bairros) or bool(RE_CIDADE.search(q)) or params.ano is not None or params.setor is not None
        if (ind is None or score < 1.0) and novo_lugar and (segue or sobra == 0):
            if not params.setor and anterior.exige_setor:
                params.setor = ctx.get("setor") if ctx.get("setor") in self.nomes_setor else None
            if not params.bairros and not RE_CIDADE.search(q) and ctx.get("bairro") in self.bairros.values():
                params.bairro, params.bairros = ctx["bairro"], [ctx["bairro"]]
            return anterior, 1.0, 0
        if ind is not None and score >= 1.0 and segue and not novo_lugar and ctx.get("bairro") in self.bairros.values():
            params.bairro, params.bairros = ctx["bairro"], [ctx["bairro"]]
            if not params.setor and ind.exige_setor and ctx.get("setor") in self.nomes_setor:
                params.setor = ctx["setor"]
        return ind, score, sobra

    # ---- camada 1
    PARA_SETOR = {"empresas_ativas": "empresas_setor", "vinculos": "empregos_setor", "remuneracao": "salario_setor",
                  "renda_media": "salario_setor"}

    def _com_setor(self, ind, score, sobra, params):
        """Com setor citado, troca o indicador geral pelo do setor ("comércio no Bom Fim" = empresas do comércio)."""
        if not params.setor:
            return ind, score, sobra
        if ind is None:
            return self.por_id.get("empresas_setor"), 1.0, sobra
        if ind.exige_setor or ind.aceita_setor:
            return ind, score, sobra
        alvo = self.por_id.get(self.PARA_SETOR.get(ind.id, ""))
        if alvo is None:                 # setor com indicador que não tem recorte por setor (ex.: população)
            return ind, score, sobra + 1
        return alvo, score, sobra

    def _tentar_camada1(self, pergunta, usuario_id, q, params, ind, score, sobra, cands) -> Resposta:
        ind, score, sobra = self._com_setor(ind, score, sobra, params)
        if ind is not None and ind.exige_setor and not params.setor:
            ind, score = None, 0.0
        if ind and score >= 1.0 and sobra == 0 and not params.setor_aprox:
            return self._responder(ind, params)
        if ind and params.setor_aprox and score >= 1.0 and sobra == 0:
            return self._confirmar_setor(ind, params)
        if ind and score >= 0.5 and sobra <= 2:
            return self._confirmar(ind, params, cands)
        if params.bairro and (ind is None or score < 0.5) and sobra <= 1:
            return Resposta(random.choice([f"Sobre {params.bairro}, posso mostrar na hora os números abaixo. Qual deles você quer ver?",
                                           f"O que você gostaria de saber sobre {params.bairro}? Estas são as consultas que respondo agora."]),
                            Camada.CONSULTA, "dúvida: só o bairro", sugestoes=self._sugestoes([], params, n=4),
                            contexto={"bairro": params.bairro})
        return self._camada2(pergunta, usuario_id, params, "nenhum indicador reconhecido")

    def _responder(self, ind: Indicador, params: Parametros) -> Resposta:
        """Responde um indicador já decidido (camada 1)."""
        aviso = ""
        if ind.so_cidade and params.bairro:
            aviso = random.choice(["Esse dado só existe para a cidade inteira, não por bairro, então mostro o de Porto Alegre. ",
                                   "Esse número não é medido por bairro; o que existe é o de Porto Alegre inteira, que mostro abaixo. "])
            params = Parametros(ano=params.ano, mes=params.mes, setor=params.setor)
        if ind.exige_bairro and not params.bairro:
            return Resposta(random.choice([f"De qual bairro você gostaria de saber {ind.nome.lower()}?",
                                           f"Para essa informação, preciso saber o bairro. Qual deles você quer consultar?"]),
                            Camada.CONSULTA, f"{ind.id}: falta bairro")
        if params.mes or (params.ano and not ind.aceita_ano):
            r = Resposta(msg_login(f"{ind.id}: período não suportado")[0], Camada.CONSULTA, f"{ind.id}: período não suportado")
            r.sugestoes = [self._sugestao(ind, params.bairro, params.setor)]
            r.contexto = {"pendente": r.sugestoes[0]["escolha"]}
            return r
        dado = ind.consulta(params)
        onde = params.bairro or "Porto Alegre"
        nome = self._nome(ind, params)
        ctx = {"indicador": ind.id, "bairro": params.bairro, "setor": params.setor}
        if dado is None:   # dado ausente é "sem informação", nunca zero e nunca motivo para gastar IA
            r = Resposta(random.choice([
                f"Não encontrei {nome.lower()} para {onde} nos dados que tenho. Pode ser que essa informação não exista para esse "
                "local ou período. Posso tentar outro bairro ou outro indicador?",
                f"Para {onde}, não tenho {nome.lower()} nos dados disponíveis. Se quiser, consulto outro bairro ou outro indicador."]),
                Camada.CONSULTA, f"{ind.id}: sem dado", contexto=ctx)
            return r
        if isinstance(dado.valor, list):
            r = self._resposta_lista(ind, dado, params)
            r.contexto = ctx
            return r
        reais = dado.unidade == "R$"
        ficha = {"nome": nome, "onde": onde, "periodo": dado.periodo,
                 "valor": ("R$ " if reais else "") + self._formatar(dado.valor), "unidade": "" if reais else dado.unidade,
                 "fonte": dado.fonte, "atualizado_em": dado.atualizado_em}
        texto = aviso + self._humana(ind, dado, params)
        if ind.nota_bairro and params.bairro:
            texto += " " + ind.nota_bairro
        seguinte = self.por_id.get(ind.proximo)
        sugestoes = [self._sugestao(seguinte, params.bairro, params.setor)] if seguinte and not (seguinte.exige_setor and not params.setor) else []
        return Resposta(texto, Camada.CONSULTA, f"indicador reconhecido: {ind.id}", fontes=[dado.fonte], dado=ficha,
                        corrigidas=list(params.trocas), contexto=ctx, sugestoes=sugestoes)

    def _por_escolha(self, escolha: dict) -> Resposta:
        """Sugestão aceita (clique ou "sim"): responde o indicador, bairro e setor dela, sem interpretar texto."""
        cod = str(escolha.get("ocupacao") or "")
        if cod in ("ranking", "ranking_menor"):
            return self._ranking_ocupacoes(menor=cod == "ranking_menor")
        if cod:
            dados = self._dados_ocup()
            if dados and cod in dados["nomes"]:
                return self._resposta_ocupacao("", Parametros(ocupacao=OcupacaoAchada([cod], set(), "", True)))
        ind = self.por_id.get(str(escolha.get("indicador") or ""))
        if ind is None:
            return Resposta("Não reconheci essa opção. Pode escrever a pergunta?", Camada.SEM_RESPOSTA, "escolha inválida")
        bairro = escolha.get("bairro") if escolha.get("bairro") in self.bairros.values() else None
        setor = escolha.get("setor") if escolha.get("setor") in self.nomes_setor else None
        p = Parametros(bairro=bairro, bairros=[bairro] if bairro else [], setor=setor)
        modo = escolha.get("modo")
        if modo in ("ranking", "ranking_menor") and ind.ranking:
            return self._ranking(ind, p, crescente=modo == "ranking_menor")
        r = self._responder(ind, p)
        r.motivo = "sugestão aceita: " + r.motivo
        return r

    # ---- profissões (CBO): contratações e salário de entrada do CAGED, só para a cidade
    OCUP_IND = {"remuneracao", "renda_media", "vinculos", "ocupacoes", "salario_setor", "salario_admissao", "admissoes",
                "desligamentos", "saldo_empregos", "saldo_mes", "remuneracao_mediana", "empregos_setor"}
    MIN_RANK_OCUP = 100          # contratações mínimas para entrar no ranking de salário de entrada

    def _dados_ocup(self) -> Optional[dict]:
        if self.ocupacoes is None:
            return None
        agora = time.monotonic()
        if self._ocup_memo and agora - self._ocup_memo[0] < 60:      # uma leitura por minuto, não uma por palavra
            return self._ocup_memo[1]
        try:
            dados = self.ocupacoes()
        except Exception:
            log.exception("falha ao ler ocupações")
            dados = None
        self._ocup_memo = (agora, dados)
        return dados

    def _indice_ocup(self) -> Optional[IndiceOcupacoes]:
        dados = self._dados_ocup()
        if not dados or not dados.get("nomes"):
            return None
        if self._ix_ocup is None or self._ix_ocup_n != len(dados["nomes"]):
            livres = tokens(PALAVRAS_SETOR) | set(PALAVRAS_SETOR.split()) | set(APELIDOS) | {
                w for b in self.bairros for w in b.split()}
            self._ix_ocup = IndiceOcupacoes(dados["nomes"], bloqueadas=set(self.exibir) - livres)
            self._ix_ocup_n = len(dados["nomes"])
        return self._ix_ocup

    def _palavra_ocup(self, palavra: str) -> bool:
        ix = self._indice_ocup() if self.ocupacoes else None
        return ix is not None and raiz_ocup(palavra) in ix.vocabulario

    def _termo_ocup(self, nomes, ach) -> str:
        """Como chamar o grupo de ocupações achado: o começo comum dos nomes ("professor de matemática", "médico")."""
        if ach.palavras and not ach.termo:
            return ach.termo
        partes = [self._nome_ocup(nomes.get(c, "")).split() for c in ach.codigos if nomes.get(c)]
        if not partes:
            return ach.termo
        comum = []
        for ws in zip(*partes):
            if len(set(ws)) > 1:
                break
            comum.append(ws[0])
        while comum and comum[-1] in ("de", "do", "da", "dos", "das", "em", "no", "na", "e"):
            comum.pop()
        return " ".join(comum).rstrip(",") or ach.termo

    @staticmethod
    def _nome_ocup(nome: str) -> str:
        """"Auxiliar de Escritório, em Geral" -> "auxiliar de escritório"."""
        nome = re.sub(r",? em geral$", "", nome.strip(), flags=re.I)
        return " ".join(w if w.isupper() and len(w) > 1 else w.lower() for w in nome.split())

    def _item_ocup(self, dados, cod) -> str:
        adm, des, sal = dados["linhas"][cod]
        sal_txt = f" e entrada de R$ {self._formatar(sal)}" if sal else ""
        return f"{self._nome_ocup(dados['nomes'].get(cod, cod))}, com {self._formatar(adm)} contratações{sal_txt}"

    def _sugestao_ocup(self, dados, cod) -> dict:
        return {"texto": f"Quanto ganha quem é contratado como {self._nome_ocup(dados['nomes'].get(cod, cod))}?",
                "escolha": {"ocupacao": cod}}

    def _parecidas_ocup(self, dados, codigos, n=3) -> list:
        """Ocupações com dado mais próximas: mesma família da CBO (4 dígitos) ou mesmo começo do nome."""
        linhas, ix = dados["linhas"], self._indice_ocup()
        familia = {c[:4] for c in codigos}
        cabecas = {ix.palavras_nome.get(c, [""])[0] for c in codigos} if ix else set()
        achadas = [c for c in linhas if c[:4] in familia and c not in codigos]
        if len(achadas) < n and ix:
            achadas += [c for c in linhas if c not in codigos and c not in achadas and ix.palavras_nome.get(c, [""])[0] in cabecas]
        return sorted(achadas, key=lambda c: -linhas[c][0])[:n]

    def _resposta_ocupacao(self, q: str, p: Parametros) -> Resposta:
        dados = self._dados_ocup()
        if not dados or not dados.get("linhas"):
            return Resposta("Ainda não tenho os dados de contratação por profissão carregados. Por enquanto, posso mostrar "
                            "o salário de entrada e as contratações da cidade inteira ou de um setor.", Camada.CONSULTA,
                            "ocupação: sem dados", sugestoes=[self._sugestao(self.por_id[i], None, None)
                                                              for i in ("salario_admissao", "ocupacoes") if i in self.por_id])
        ach, linhas, nomes = p.ocupacao, dados["linhas"], dados["nomes"]
        per, fonte = dados.get("periodo", ""), dados.get("fonte", "Novo CAGED (MTE)")
        com_dado = sorted({c for c in ach.codigos if c in linhas}, key=lambda c: -linhas[c][0])
        distintos = {nomes.get(c) for c in ach.codigos}
        antes = []
        ach = OcupacaoAchada(ach.codigos, ach.palavras, self._termo_ocup(nomes, ach), ach.exata)
        termo = self._nome_ocup(nomes.get(com_dado[0] if com_dado else ach.codigos[0], "")) if len(distintos) == 1 else ach.termo
        if q and RE_OCUP_MEDIA.search(q):
            antes.append(f"Não tenho a renda média de todo mundo que trabalha como {termo}, mas tenho o dado mais próximo: "
                         "o salário com que as pessoas foram contratadas.")
        elif q and RE_OCUP_QUANTOS.search(q) and not re.search(r"contrat|admit|admiss|demit|deslig", q):
            antes.append(f"Não tenho quantas pessoas trabalham como {termo} hoje, mas tenho o dado mais próximo: "
                         "quantas foram contratadas e desligadas com carteira.")
        if p.bairro:
            antes.append("Os dados por profissão não existem por bairro, só para Porto Alegre inteira, então mostro os da cidade.")
        if p.ano or p.mes:
            antes.append("Por profissão, tenho só os últimos 12 meses, não um ano ou mês específico.")
        aviso_media = not (q and RE_OCUP_MEDIA.search(q))

        if not com_dado:
            if len(distintos) == 1:
                alvo = self._nome_ocup(nomes.get(ach.codigos[0], ach.termo))
                sujeito, verbo = alvo[0].upper() + alvo[1:], "não está"
            else:
                alvo = f"nenhuma das {len(distintos)} profissões de “{ach.termo}”"
                sujeito, verbo = alvo[0].upper() + alvo[1:], "está"
            if dados.get("completo"):
                falta = f"Não encontrei contratações com carteira de {alvo} em Porto Alegre nos últimos 12 meses ({per})."
            else:
                falta = (f"{sujeito} {verbo} entre as {dados.get('n_carregadas', 60)} profissões que mais contrataram "
                         f"em Porto Alegre nos últimos 12 meses, que são as que tenho carregadas agora.")
            perto = self._parecidas_ocup(dados, ach.codigos)
            texto = " ".join(antes + [falta])
            if perto:
                texto += " O mais próximo que tenho é " + self._lista_txt([self._item_ocup(dados, c) for c in perto]) + "."
            else:
                texto += " Posso mostrar o salário de entrada da cidade ou as profissões que mais contrataram."
            sug = [self._sugestao_ocup(dados, c) for c in perto] or [
                self._sugestao(self.por_id[i], None, None) for i in ("salario_admissao", "ocupacoes") if i in self.por_id]
            return Resposta(texto.strip(), Camada.CONSULTA, "ocupação: sem dado", sugestoes=sug)

        if len(distintos) > 1 and len(com_dado) > 1:
            top = com_dado[:5]
            texto = " ".join(antes + [
                f"“{ach.termo[0].upper() + ach.termo[1:]}” aparece em {len(distintos)} profissões no cadastro do emprego formal. "
                f"As que mais contrataram com carteira em Porto Alegre nos últimos 12 meses ({per}) foram "
                + self._lista_txt([self._item_ocup(dados, c) for c in top]) + ".",
                "Os valores são o salário mediano de entrada, não a média de quem já trabalha na profissão." if aviso_media else "",
                "Se quiser o detalhe de uma delas, é só escolher abaixo."])
            itens = [{"nome": self._nome_ocup(nomes.get(c, c)), "valor": self._formatar(linhas[c][0]), "unidade": "admissões",
                      "extra": f"salário mediano de entrada R$ {self._formatar(linhas[c][2])}" if linhas[c][2] else ""} for c in top]
            ficha = {"nome": f"Profissões: {ach.termo}", "onde": "Porto Alegre", "periodo": per, "itens": itens,
                     "fonte": fonte, "atualizado_em": dados.get("atualizado_em", "")}
            return Resposta(re.sub(r"\s+", " ", texto).strip(), Camada.CONSULTA, "ocupação: várias", fontes=[fonte], dado=ficha,
                            sugestoes=[self._sugestao_ocup(dados, c) for c in top[:4]])

        cod = com_dado[0]
        adm, des, sal = linhas[cod]
        nome = self._nome_ocup(nomes.get(cod, cod))
        saldo = adm - des
        saldo_txt = (f"um saldo de +{self._formatar(saldo)}" if saldo > 0 else
                     f"um saldo de −{self._formatar(-saldo)}, ou seja, saíram mais pessoas do que entraram" if saldo < 0 else
                     "o que deixou o saldo zerado")
        frases = antes + [random.choice([
            f"Para {nome}, nos últimos 12 meses ({per}), foram {self._formatar(adm)} contratações com carteira em Porto Alegre e "
            f"{self._formatar(des)} desligamentos, {saldo_txt}.",
            f"Em Porto Alegre, {self._formatar(adm)} pessoas foram contratadas com carteira como {nome} nos últimos 12 meses ({per}), "
            f"e {self._formatar(des)} foram desligadas: {saldo_txt}."])]
        cidade = dados.get("salario_cidade")
        if sal:
            comp = ""
            if cidade:
                dif = 100 * (sal - cidade) / cidade
                vezes = self._formatar(round(sal / cidade, 1)) if sal / cidade >= 1.5 else ""
                comp = (", praticamente o mesmo que o salário de entrada da cidade" if abs(dif) < 3 else
                        f", cerca de {vezes} vezes o salário de entrada de Porto Alegre como um todo (R$ {self._formatar(cidade)})"
                        if vezes else
                        f", cerca de {abs(round(dif))}% {'acima' if dif > 0 else 'abaixo'} do salário de entrada de Porto Alegre "
                        f"como um todo (R$ {self._formatar(cidade)})")
            frases.append(f"Quem foi contratado começou ganhando, na mediana, R$ {self._formatar(sal)}{comp}.")
            if aviso_media:
                frases.append("Vale lembrar que esse é o salário de contratação, não a média de quem já está na profissão há mais tempo.")
        else:
            frases.append("Foram poucas contratações para calcular um salário de entrada confiável.")
        ficha = {"nome": f"Salário de entrada: {nome}" if sal else f"Contratações: {nome}", "onde": "Porto Alegre", "periodo": per,
                 "valor": f"R$ {self._formatar(sal)}" if sal else self._formatar(adm), "unidade": "" if sal else "admissões",
                 "fonte": fonte, "atualizado_em": dados.get("atualizado_em", "")}
        perto = self._parecidas_ocup(dados, [cod], n=2)
        sug = [self._sugestao_ocup(dados, c) for c in perto] + [{"texto": "Quais profissões começam ganhando mais?",
                                                                    "escolha": {"ocupacao": "ranking"}}]
        return Resposta(" ".join(f for f in frases if f), Camada.CONSULTA, f"ocupação: {cod}", fontes=[fonte], dado=ficha,
                        contexto={"ocupacao": cod}, sugestoes=sug)

    def _ranking_ocupacoes(self, menor: bool = False) -> Resposta:
        dados = self._dados_ocup()
        linhas = (dados or {}).get("linhas") or {}
        validas = [c for c, (adm, _, sal) in linhas.items() if sal and adm >= self.MIN_RANK_OCUP]
        if not validas:
            return Resposta("Ainda não tenho os salários de entrada por profissão carregados.", Camada.CONSULTA, "ranking ocupações: sem dados")
        top = sorted(validas, key=lambda c: linhas[c][2], reverse=not menor)[:5]
        nomes, per = dados["nomes"], dados.get("periodo", "")
        universo = ("" if dados.get("completo") else
                    f" Considerei só as {dados.get('n_carregadas', 60)} profissões que mais contrataram, que são as que tenho carregadas agora.")
        texto = (f"Entre as profissões com pelo menos {self.MIN_RANK_OCUP} contratações com carteira em Porto Alegre nos últimos 12 meses "
                 f"({per}), as que começam ganhando {'menos' if menor else 'mais'} são "
                 + self._lista_txt([f"{self._nome_ocup(nomes.get(c, c))} (R$ {self._formatar(linhas[c][2])})" for c in top]) + ". "
                 "É o salário mediano de entrada, não a média de quem já trabalha nelas." + universo)
        itens = [{"nome": self._nome_ocup(nomes.get(c, c)), "valor": "R$ " + self._formatar(linhas[c][2]), "unidade": "",
                  "extra": f"{self._formatar(linhas[c][0])} contratações"} for c in top]
        ficha = {"nome": "Salário de entrada por profissão", "onde": "Porto Alegre", "periodo": per, "itens": itens,
                 "fonte": dados.get("fonte", ""), "atualizado_em": dados.get("atualizado_em", "")}
        outro = "ranking" if menor else "ranking_menor"
        return Resposta(texto, Camada.CONSULTA, "ranking ocupações", fontes=[dados.get("fonte", "")], dado=ficha,
                        sugestoes=[{"texto": f"Quais profissões começam ganhando {'mais' if menor else 'menos'}?",
                                    "escolha": {"ocupacao": outro}}] + [self._sugestao_ocup(dados, c) for c in top[:2]])

    @staticmethod
    def _lista_txt(itens: list) -> str:
        if len(itens) <= 1:
            return "".join(itens)
        sep = "; " if any("," in i for i in itens) else ", "
        return sep.join(itens[:-1]) + ("; e " if sep == "; " else " e ") + itens[-1]

    # ---- "Você quis dizer...?"
    def _nome(self, ind: Indicador, p: Parametros) -> str:
        if (ind.exige_setor or ind.aceita_setor) and p.setor:
            return f"{ind.nome}: {self.nomes_setor.get(p.setor, p.setor)}"
        return ind.nome

    @staticmethod
    def _ordem_txt(ind: Indicador, crescente: bool) -> str:
        """"mais empresas ativas" (contagem) ou "maior renda média..." (taxa)."""
        nome = ind.nome if ind.nome[:2].isupper() else ind.nome[0].lower() + ind.nome[1:]   # "MEI ativos" fica como está
        if ind.tipo == "conta" or (nome.split()[0].endswith("s") and not nome.startswith("moradores")):
            return f"{'menos' if crescente else 'mais'} {nome}"
        if nome.startswith("moradores"):
            return f"{'menor' if crescente else 'maior'} proporção de {nome}"
        return f"{'menor' if crescente else 'maior'} {nome}"

    def _sugestao(self, ind: Indicador, bairro: Optional[str], setor: Optional[str], modo: str = "") -> dict:
        onde = bairro or "Porto Alegre"
        nome_setor = self.nomes_setor.get(setor or "", "")
        if modo:
            texto = f"Quais bairros têm {self._ordem_txt(ind, modo == 'ranking_menor')}?"
        elif ind.pergunta:
            texto = ind.pergunta.format(onde=onde, setor=nome_setor.lower() or "um setor")
        else:
            texto = f"{self._nome(ind, Parametros(setor=setor))} em {onde}"
        escolha = {"indicador": ind.id, "bairro": bairro, "setor": setor if (ind.exige_setor or ind.aceita_setor) else None}
        if modo:
            escolha["modo"] = modo
        return {"texto": texto, "escolha": escolha}

    def _sugestoes(self, cands, params: Parametros, n: int = 3) -> list[dict]:
        """As perguntas mais próximas que a Rê sabe responder; sem candidato, as mais úteis para o lugar citado."""
        saida, vistos = [], set()
        for ind, score, _ in cands:
            ind2, _, _ = self._com_setor(ind, score, 0, params)
            ind2 = ind2 or ind
            if ind2.exige_setor and not params.setor:
                continue
            if ind2.id in vistos or score < 0.34:
                continue
            vistos.add(ind2.id)
            saida.append(self._sugestao(ind2, params.bairro, params.setor))
            if len(saida) == n:
                return saida
        if params.setor and "empresas_setor" not in vistos and "empresas_setor" in self.por_id:
            saida.append(self._sugestao(self.por_id["empresas_setor"], params.bairro, params.setor))
            vistos.add("empresas_setor")
        for padrao in ("empresas_ativas", "renda_media", "populacao", "vinculos"):
            if len(saida) >= n:
                break
            if padrao in self.por_id and padrao not in vistos:
                saida.append(self._sugestao(self.por_id[padrao], params.bairro, None))
        return saida[:n]

    def _confirmar(self, ind, params, cands, modo: str = "") -> Resposta:
        sugestoes = self._sugestoes(cands, params)
        if modo:
            sugestoes = [self._sugestao(ind, None, None, modo=modo)] + [s for s in sugestoes if s["escolha"]["indicador"] != ind.id][:2]
        principal = (sugestoes[0]["texto"] if sugestoes else ind.nome).rstrip("?")
        texto = random.choice([
            f"Quero ter certeza de que entendi. Você quis dizer “{principal}”? Se for outra coisa, escolha uma opção abaixo.",
            f"Acho que entendi, mas prefiro confirmar antes de responder: seria “{principal}”? Também deixei outras opções parecidas.",
            f"Não tenho certeza se entendi. A pergunta mais próxima que sei responder é “{principal}”. É isso?"])
        return Resposta(texto, Camada.CONSULTA, f"dúvida: {ind.id}?", sugestoes=sugestoes,
                        contexto={"pendente": sugestoes[0]["escolha"]} if sugestoes else None)

    def _confirmar_setor(self, ind, params) -> Resposta:
        setor = self.nomes_setor.get(params.setor, params.setor)
        sug = self._sugestao(ind, params.bairro, params.setor)
        outros = [self._sugestao(self.por_id[i], params.bairro, params.setor) for i in ("empresas_setor", "empregos_setor")
                  if i in self.por_id and i != ind.id]
        texto = (f"Por bairro, eu trabalho com setores da economia, não com cada atividade separada. “{params.setor_citado.capitalize()}” "
                 f"fica no setor {setor}, que também reúne outras atividades parecidas. Você quer ver “{sug['texto'].rstrip('?')}”?")
        return Resposta(texto, Camada.CONSULTA, f"dúvida: setor {params.setor} aproximado", sugestoes=[sug] + outros[:1],
                        contexto={"pendente": sug["escolha"]})

    def _duvida_bairro(self, ind, params) -> Resposta:
        ind = ind or self.por_id.get("empresas_ativas")
        candidatos = params.bairro_duvida[:4]
        sugestoes = [self._sugestao(ind, b, params.setor) for b in candidatos] if ind else []
        lista = ", ".join(candidatos[:-1]) + f" ou {candidatos[-1]}" if len(candidatos) > 1 else candidatos[0]
        return Resposta(f"Esse nome serve para mais de um bairro. Você quis dizer {lista}?", Camada.CONSULTA,
                        "dúvida: bairro", sugestoes=sugestoes)

    def _resposta_zona(self, ind, params) -> Resposta:
        ind = ind or self.por_id.get("empresas_ativas")
        sugestoes = [self._sugestao(ind, None, params.setor)] if ind else []
        if ind and ind.ranking and not ind.exige_setor:
            sugestoes.append(self._sugestao(ind, None, None, modo="ranking"))
        return Resposta("Eu trabalho com os bairros oficiais de Porto Alegre, e as zonas da cidade não têm um limite oficial. "
                        "Posso mostrar o número de Porto Alegre inteira ou de um bairro específico: é só me dizer qual.",
                        Camada.CONSULTA, "zona não é bairro", sugestoes=sugestoes)

    # ---- explicação (camada 1): as mesmas definições dos botões "i" das telas, mais a leitura do número
    def _explicar(self, q, params, ind, score, sobra) -> Optional[Resposta]:
        """O que é, como é calculado, cuidado ao ler e fonte; com bairro, onde o número fica frente à cidade.
        None quando não reconhece o termo (aí segue o caminho de antes)."""
        limpa = RE_DEF_PALAVRAS.sub(" ", RE_DEFINICAO.sub(" ", q))            # "o que significa", "explique" não contam como sobra
        if not params.herdado:
            cands = self._casar(limpa, params)
            if cands:
                ind, score, sobra = cands[0]
        if params.setor:
            ind, score, sobra = self._com_setor(ind, score, sobra, params)
        palavras = q.split()
        glos = next((APELIDOS_GLOSSARIO.get(w, w) for w in palavras if APELIDOS_GLOSSARIO.get(w, w) in GLOSSARIO), None)
        if glos and ind is not None and score >= 1.0 and sobra == 0:
            resto = tokens(limpa) - MOLES - NEUTRAS - tokens(glos) - {glos} - {w for w, a in APELIDOS_GLOSSARIO.items() if a == glos}
            if resto:
                glos = None                  # "MEI de serviço a empresas", "saídas administrativas": o indicador, não o termo
        if ind is not None and score >= 1.0 and sobra == 0 and not glos:
            return self._explicar_indicador(ind, params)
        if glos:
            return Resposta(self._texto_glossario(glos),
                            Camada.CONSULTA, f"explicação: {glos}", sugestoes=self._sugestoes([], params))
        chave = self._definicao_por_titulo(limpa, params)
        if chave:
            return Resposta(self._texto_definicao(self.definicoes[chave]), Camada.CONSULTA, f"explicação: {chave}",
                            sugestoes=self._sugestoes([], params))
        if ind is not None and score >= 0.5 and sobra <= 2:
            r = self._explicar_indicador(ind, params)
            r.texto = random.choice([f"Pelo que entendi, você quer saber sobre {ind.nome.lower()}, então vou por aí. ",
                                     f"Acho que a pergunta é sobre {ind.nome.lower()}. "]) + r.texto
            return r
        return None

    def _definicao_por_titulo(self, q, params) -> Optional[str]:
        tq = tokens(q) - MOLES - NEUTRAS - tokens(" ".join(params.entidades))
        melhor, nota = None, (0.0, 0)
        for k, tt in self.titulos_def.items():
            if not tt or not tt & tq:
                continue
            comum = len(tt & tq)
            n = (comum / len(tt) * comum / len(tq), comum)     # cobre o título e a pergunta ao mesmo tempo
            if n > nota:
                melhor, nota = k, n
        return melhor if nota[0] >= 0.4 else None

    def _explicar_indicador(self, ind: Indicador, p: Parametros) -> Resposta:
        chave = (ind.definicao_bairro if p.bairro and ind.definicao_bairro else ind.definicao)
        d = self.definicoes.get(chave)
        ficha, ctx, leitura = None, {"indicador": ind.id, "bairro": p.bairro, "setor": p.setor}, ""
        if not (ind.exige_setor and not p.setor):
            leitura, ficha = self._leitura(ind, p)
        partes = [x for x in (leitura, self._texto_definicao(d, com_titulo=not leitura) if d else "") if x]
        if not partes:
            partes = [f"{self._nome(ind, p)} é um dos números que eu consulto nos dados públicos, mas não tenho a definição detalhada dele aqui."]
        sugestoes = []
        if ind.ranking and not ind.exige_setor and not ind.so_cidade:
            sugestoes.append(self._sugestao(ind, None, None, modo="ranking"))
        if p.bairro is None and not ind.so_cidade:
            exemplo = self.bairros.get("centro historico")
            if exemplo:
                sugestoes.append(self._sugestao(ind, exemplo, p.setor))
        return Resposta("\n\n".join(partes), Camada.CONSULTA, f"explicação: {ind.id}", fontes=[ficha["fonte"]] if ficha else [],
                        dado=ficha, contexto=ctx, sugestoes=sugestoes[:2], corrigidas=list(p.trocas))

    # ---- fala natural: as mesmas informações das telas, ditas como numa conversa
    @staticmethod
    def _min(t: str) -> str:
        """Primeira letra minúscula, sem estragar sigla ("CNPJ", "MEI") nem nome próprio no começo."""
        t = t.strip()
        if len(t) > 1 and t[1] == " " and t[0] in "ÉAO":      # "É média", "A conta", "O bairro"
            return t[0].lower() + t[1:]
        if len(t) > 1 and t[0].isupper() and t[1].islower() and not t.startswith(("Censo", "Porto Alegre", "Receita")):
            return t[0].lower() + t[1:]
        return t

    @staticmethod
    def _sem_ponto(t: str) -> str:
        return t.strip().rstrip(".")

    @classmethod
    def _a(cls, t: str) -> str:
        """"a" + o texto, com a contração certa: "ao valor", "à parte"."""
        t = cls._min(t)
        for art, contr in (("o ", "ao "), ("a ", "à "), ("os ", "aos "), ("as ", "às ")):
            if t.startswith(art):
                return contr + t[len(art):]
        return "a " + t

    @staticmethod
    def _de_fonte(codigos) -> str:
        nomes = [NOMES_FONTE_DE.get(f, NOMES_FONTE.get(f, f)) for f in codigos or []]
        if not nomes:
            return ""
        return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]

    def _texto_definicao(self, d: dict, com_titulo: bool = True) -> str:
        """O que é, como se calcula, o cuidado e a fonte, em frases corridas (sem rótulos de ficha)."""
        titulo = d["t"]
        m = self._sem_ponto(d["m"])
        comeca_pergunta = re.match(r"(Quant|Há quanto|Se |Como |De cada|O quanto|Quem|Onde)", m)
        if comeca_pergunta:
            abre = random.choice([f"{titulo} mostra {self._min(m)}.", f"Esse indicador, {self._min(titulo)}, mostra {self._min(m)}.",
                                  f"A ideia de {self._min(titulo)} é mostrar {self._min(m)}."])
        else:
            abre = random.choice([f"Quando falo em {self._min(titulo)}, me refiro {self._a(m)}.",
                                  f"{titulo}, aqui, quer dizer {self._min(m)}.",
                                  f"Em {self._min(titulo)}, entram {self._min(m)}." if not m.lower().startswith(("o ", "a ", "parte")) else
                                  f"Quando falo em {self._min(titulo)}, me refiro {self._a(m)}."])
        if not com_titulo:      # o número já foi dito: fala dele sem repetir o nome
            abre = (random.choice([f"Esse número mostra {self._min(m)}.", f"Em outras palavras, o indicador mostra {self._min(m)}."])
                    if comeca_pergunta else
                    random.choice([f"Esse número se refere {self._a(m)}.", f"Para deixar claro do que se trata: ele se refere {self._a(m)}."]))
        partes = [abre]
        if d.get("c"):
            c = self._sem_ponto(d["c"])
            partes.append(random.choice([f"A conta é simples: {self._min(c)}.", f"Por trás do número está esta conta: {self._min(c)}.",
                                         f"O cálculo funciona assim: {self._min(c)}."]))
        p1 = " ".join(partes)
        partes = []
        if d.get("k"):
            k = d["k"].strip()
            inicio = normalizar(k.split()[0]) if k.split() else ""
            if inicio in ("o", "a", "os", "as", "um", "uma", "e", "nao", "so", "se", "quando", "parte", "nem", "isso", "esse", "essa",
                          "ele", "ela", "eles", "elas", "cada", "todo", "toda", "muitos", "muitas", "alguns", "algumas", "ha", "inclui", "conta"):
                partes.append(random.choice([f"Só vale lembrar que {self._min(k)}", f"Um detalhe importante é que {self._min(k)}",
                                             f"Na hora de ler, tenha em mente que {self._min(k)}"]))
            else:                       # "valores do ano da RAIS, sem correção...": frase sem verbo pede outra abertura
                partes.append(random.choice([f"Um cuidado na leitura: {self._min(k)}", f"Vale um cuidado ao ler: {self._min(k)}"]))
        fonte = self._de_fonte(d.get("f"))
        if fonte:
            partes.append(random.choice([f"Os dados vêm {fonte}.", f"A informação sai {fonte}."]))
            if random.random() < 0.5:
                partes.append("Se quiser o passo a passo completo, ele está na página Metodologia.")
        return "\n\n".join(x for x in (p1, " ".join(partes)) if x)

    def _texto_glossario(self, chave: str) -> str:
        titulo, texto, fontes = GLOSSARIO[chave]
        corpo = texto[0].lower() + texto[1:] if texto.startswith("É ") else texto
        frase = f"{titulo} {corpo}" if texto.startswith("É ") else f"{titulo}: {texto}"
        fonte = self._de_fonte(fontes)
        fim = random.choice([f"Nas telas, essa informação vem {fonte}.", f"Os números ligados a isso vêm {fonte}."]) if fonte else ""
        return "\n\n".join(x for x in (frase, fim) if x)

    @staticmethod
    def _com_art(bairro: str) -> str:
        prep = preposicao(bairro)
        return bairro if prep == "em" else ("o " if prep == "no" else "a ") + bairro

    @staticmethod
    def _de_art(bairro: str) -> str:
        prep = preposicao(bairro)
        return "de " + bairro if prep == "em" else ("do " if prep == "no" else "da ") + bairro

    @staticmethod
    def _periodo_txt(periodo: str) -> str:
        """'2026-11' -> 'novembro de 2026'; '2022' fica como está."""
        m = re.fullmatch(r"(\d{4})-(\d{2})", str(periodo))
        if not m:
            return str(periodo)
        nomes = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
        return f"{nomes[int(m.group(2)) - 1]} de {m.group(1)}"

    @staticmethod
    def _qual(dif: float) -> str:
        a = abs(dif)
        lado = "acima" if dif > 0 else "abaixo"
        if a < 5:
            return "praticamente na média"
        if a < 15:
            return f"um pouco {lado} da média"
        if a < 40:
            return f"{lado} da média"
        return f"bem {lado} da média"

    def _campos(self, d: Dado, p: Parametros) -> dict:
        """Os pedaços que os modelos de frase dos indicadores podem usar."""
        onde = p.bairro or "Porto Alegre"
        nome_setor = self.nomes_setor.get(p.setor or "", "")
        sinal = ""
        if isinstance(d.valor, (int, float)):
            n = self._formatar(abs(d.valor))
            if d.valor > 0:
                sinal = f"+{n} {d.unidade}, ou seja, houve mais contratações do que desligamentos"
            elif d.valor < 0:
                sinal = f"−{n} {d.unidade}, ou seja, houve mais desligamentos do que contratações"
            else:
                sinal = "zero: contratações e desligamentos empataram"
        return dict(onde=onde, valor=self._valor_txt(d), ano=d.periodo, periodo=f" em {p.ano}" if p.ano else "",
                    setor=nome_setor.lower(), setor_cap=nome_setor,
                    onde_setor=f"{nome_setor.lower()} em Porto Alegre" if nome_setor else "Porto Alegre",
                    valor_sinal=sinal, recorte=f" em {p.ano}" if p.ano else " nos últimos 12 meses")

    def _frase_valor(self, ind: Indicador, d: Dado, p: Parametros) -> str:
        """A frase do número com o modelo do indicador ("Em Bom Fim, o responsável pelo domicílio ganha...")."""
        if ind.modelo:
            return random.choice(ind.modelo.split("|")).format(**self._campos(d, p)).replace(" ()", "")
        unidade = "" if d.unidade in ("R$", "%") else " " + d.unidade
        return f"Em {p.bairro or 'Porto Alegre'}, o número é {self._valor_txt(d)}{unidade}" + (f" ({d.periodo})." if d.periodo else ".")

    def _leitura(self, ind: Indicador, p: Parametros) -> tuple[str, Optional[dict]]:
        """Como ler o número de agora, em conversa: frente à média da cidade e entre os bairros."""
        if ind.so_cidade and p.bairro:
            p = Parametros(ano=p.ano, setor=p.setor)
        try:
            d = ind.consulta(p)
        except Exception:
            return "", None
        if d is None or isinstance(d.valor, list) or not isinstance(d.valor, (int, float)):
            return "", None
        onde = p.bairro or "Porto Alegre"
        reais = d.unidade == "R$"
        ficha = {"nome": self._nome(ind, p), "onde": onde, "periodo": d.periodo,
                 "valor": ("R$ " if reais else "") + self._formatar(d.valor), "unidade": "" if reais else d.unidade,
                 "fonte": d.fonte, "atualizado_em": d.atualizado_em}
        frases = [self._frase_valor(ind, d, p)]
        if p.bairro:
            cidade = None
            try:
                cidade = ind.consulta(Parametros(ano=p.ano, setor=p.setor))
            except Exception:
                pass
            if cidade is not None and isinstance(cidade.valor, (int, float)) and cidade.valor:
                media = self._valor_txt(cidade)
                if ind.tipo == "taxa" and d.unidade == "%":
                    dif = d.valor - cidade.valor
                    if abs(dif) < 1:
                        frases.append(f"É praticamente igual à média de Porto Alegre, que é de {media}.")
                    else:
                        frases.append(f"Isso fica {self._formatar(round(abs(dif), 1))} pontos {'acima' if dif > 0 else 'abaixo'} "
                                      f"da média de Porto Alegre, que é de {media}.")
                elif ind.tipo == "taxa":
                    dif = 100 * (d.valor / cidade.valor - 1)
                    qual = self._qual(dif)
                    if qual == "praticamente na média":
                        frases.append(f"É praticamente o mesmo patamar da cidade como um todo, que fica em {media}.")
                    else:
                        mais = "a mais" if dif > 0 else "a menos"
                        frases.append(random.choice([
                            f"É um valor {qual} de Porto Alegre, que é de {media}: cerca de {self._formatar(round(abs(dif)))}% {mais}.",
                            f"Para ter uma referência, a média da cidade é {media}, então {p.bairro} fica {qual}, "
                            f"uns {self._formatar(round(abs(dif)))}% {mais}."]))
                elif ind.tipo == "conta":
                    fatia = 100 * d.valor / cidade.valor
                    if 0.1 <= fatia <= 100:
                        total = "do setor em toda a cidade" if p.setor else "de toda a cidade"
                        frases.append(random.choice([f"Isso representa cerca de {self._formatar(round(fatia, 1))}% {total}.",
                                                     f"É algo como {self._formatar(round(fatia, 1))}% {total}."]))
            if ind.ranking and not p.setor:
                valores = sorted(self._valores_bairros(ind, p), key=lambda x: x[1].valor, reverse=True)
                pos = next((i for i, (n, _) in enumerate(valores, 1) if n == p.bairro), None)
                if pos:
                    n = len(valores)
                    grupo = ("no grupo dos mais altos" if pos <= n / 3 else "no grupo dos mais baixos" if pos > 2 * n / 3
                             else "mais ou menos no meio da lista")
                    frases.append(random.choice([f"Na comparação com os outros bairros, {p.bairro} aparece em {pos}º lugar entre {n}, {grupo}.",
                                                 f"Entre os {n} bairros que têm esse dado, {p.bairro} fica em {pos}º, {grupo}."]))
            if ind.nota_bairro:
                frases.append(ind.nota_bairro)
        return " ".join(frases), ficha

    # ---- ranking e comparação (descritivos, sem dizer onde abrir)
    def _valores_bairros(self, ind: Indicador, p: Parametros) -> list[tuple[str, Dado]]:
        saida = []
        for nome in sorted(self.bairros.values()):
            try:
                d = ind.consulta(Parametros(bairro=nome, ano=p.ano, setor=p.setor))
            except Exception as e:
                log.warning("consulta %s/%s falhou: %s", ind.id, nome, e)
                d = None
            if d is not None and isinstance(d.valor, (int, float)) and not isinstance(d.valor, bool):
                saida.append((nome, d))
        return saida

    def _ranking(self, ind: Indicador, p: Parametros, crescente: bool = False) -> Resposta:
        if not ind.ranking or ind.so_cidade:
            return Resposta(f"Para {ind.nome.lower()} eu não tenho o valor de cada bairro, só o da cidade, então não consigo "
                            "ordenar os bairros.", Camada.CONSULTA, f"{ind.id}: sem ranking",
                            sugestoes=[self._sugestao(ind, None, p.setor)])
        if p.setor:
            return Resposta("Ordenar os bairros por setor eu não faço aqui na conversa: por bairro, mostro o número de cada setor "
                            "quando você cita o bairro. Para ver como os setores se espalham pela cidade, o mapa do site ajuda.",
                            Camada.CONSULTA, "ranking por setor não oferecido",
                            sugestoes=[self._sugestao(self.por_id.get("empresas_setor", ind), None, p.setor)])
        valores = self._valores_bairros(ind, p)
        if not valores:
            return Resposta(f"Não tenho {ind.nome.lower()} por bairro nos dados atuais.", Camada.CONSULTA, f"{ind.id}: sem dado")
        valores.sort(key=lambda x: x[1].valor, reverse=not crescente)
        top = valores[:5]
        d0 = top[0][1]
        itens = [{"nome": n, "valor": self._valor_txt(d), "unidade": "" if d.unidade in ("R$", "%") else d.unidade, "extra": ""}
                 for n, d in top]
        qual = "menor" if crescente else "maior"
        segue = [f"{self._com_art(n)} ({self._valor_txt(d)})" for n, d in top[1:3]]
        lider = self._com_art(top[0][0])
        texto = random.choice([
            f"Entre os {len(valores)} bairros com esse dado, quem tem {self._ordem_txt(ind, crescente)} é {lider}, com {self._valor_txt(d0)}.",
            f"O bairro com {self._ordem_txt(ind, crescente)} é {lider}, com {self._valor_txt(d0)}."])
        if segue:
            texto += f" Logo depois vêm {' e '.join(segue)}. Deixei os cinco primeiros abaixo."
        if d0.periodo:
            texto += f" Os números são de {self._periodo_txt(d0.periodo)}."
        if ind.nota_bairro:
            texto += " " + ind.nota_bairro
        ficha = {"nome": f"{ind.nome}: bairros com {qual} valor", "onde": "Porto Alegre", "periodo": d0.periodo,
                 "itens": itens, "fonte": d0.fonte, "atualizado_em": d0.atualizado_em}
        outro = "ranking" if crescente else "ranking_menor"
        return Resposta(texto, Camada.CONSULTA, f"ranking: {ind.id}", fontes=[d0.fonte], dado=ficha,
                        sugestoes=[self._sugestao(ind, None, None, modo=outro)], contexto={"indicador": ind.id})

    def _comparacao(self, ind: Indicador, p: Parametros) -> Resposta:
        linhas = []
        for nome in p.bairros[:4]:
            d = ind.consulta(Parametros(bairro=nome, ano=p.ano, setor=p.setor))
            linhas.append((nome, d))
        com = [(n, d) for n, d in linhas if d is not None and isinstance(d.valor, (int, float))]
        if len(com) < 2:
            return self._responder(ind, p)
        d0 = com[0][1]
        itens = [{"nome": n, "valor": self._valor_txt(d) if d else "sem informação",
                  "unidade": "" if not d or d.unidade in ("R$", "%") else d.unidade, "extra": ""} for n, d in linhas]
        maior = max(com, key=lambda x: x[1].valor)
        nome = self._nome(ind, p)
        ordem = sorted(com, key=lambda x: x[1].valor, reverse=True)
        (b1, d1), (bn, dn) = ordem[0], ordem[-1]
        texto = f"Em {nome[0].lower() + nome[1:]}, quem fica na frente é {self._com_art(b1)}, com {self._valor_txt(d1)}"
        if len(ordem) == 2:
            texto += f". Logo atrás vem {self._com_art(bn)}, com {self._valor_txt(dn)}."
        else:
            meio = [f"{self._de_art(b)} ({self._valor_txt(d)})" for b, d in ordem[1:]]
            texto += f", seguido {', '.join(meio[:-1])} e {meio[-1]}."
        if dn.valor and d1.valor / dn.valor >= 1.5:
            texto += f" Ou seja, o valor {self._de_art(b1)} é cerca de {self._formatar(round(d1.valor / dn.valor, 1))} vezes o {self._de_art(bn)}."
        if ind.tipo == "taxa":
            try:
                cidade = ind.consulta(Parametros(ano=p.ano, setor=p.setor))
                if cidade is not None and isinstance(cidade.valor, (int, float)):
                    texto += f" Para ter uma referência, a média de Porto Alegre é {self._valor_txt(cidade)}."
            except Exception:
                pass
        if ind.nota_bairro:
            texto += " " + ind.nota_bairro
        ficha = {"nome": nome, "onde": " × ".join(p.bairros[:4]), "periodo": d0.periodo, "itens": itens,
                 "fonte": d0.fonte, "atualizado_em": d0.atualizado_em}
        return Resposta(texto, Camada.CONSULTA, f"comparação: {ind.id}", fontes=[d0.fonte], dado=ficha,
                        corrigidas=list(p.trocas), contexto={"indicador": ind.id, "bairro": p.bairros[0], "setor": p.setor})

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
        if usuario_id is None or not AVANCADO:      # camadas 2 e 3 ficam atrás do login (e escondidas por ora)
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
        if usuario_id is None or not AVANCADO:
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
        if isinstance(v, float) and not v.is_integer() and abs(v) < 1:
            return f"{v:.2f}".rstrip("0").replace(".", ",")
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
        frase = random.choice(ind.modelo.split("|")).format(**self._campos(d, p)).replace(" ()", "")
        return " ".join(x for x in (frase, self._comparar(ind, d, p)) if x)   # o próximo passo vira botão (sugestoes)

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
        if not p.bairro or not ind.tipo or ind.so_cidade or not isinstance(d.valor, (int, float)):
            return ""
        try:
            cidade = ind.consulta(Parametros(ano=p.ano, setor=p.setor))
        except Exception:
            return ""
        if cidade is None or not isinstance(cidade.valor, (int, float)) or not cidade.valor:
            return ""
        if ind.tipo == "taxa":
            media = self._valor_txt(cidade)
            if d.unidade == "%":
                return f"Para comparar, em Porto Alegre como um todo são {media}."
            qual = self._qual(100 * (d.valor / cidade.valor - 1))
            if qual == "praticamente na média":
                return f"É praticamente a média de Porto Alegre, que é {media}."
            return random.choice([f"Fica {qual} da cidade, que é de {media}.", f"Para comparar, a média de Porto Alegre é {media}, "
                                  f"então o valor fica {qual}."])
        fatia = 100 * d.valor / cidade.valor
        total = "do total do setor em Porto Alegre" if p.setor else "do total de Porto Alegre"
        return f"Isso é cerca de {self._formatar(round(fatia, 1))}% {total}." if 0.1 <= fatia <= 100 else ""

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
