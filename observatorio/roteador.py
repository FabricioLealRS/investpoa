"""Roteador de três camadas do Invest POA.

Cada pergunta vai pelo caminho mais barato que consiga resolver:

  Camada 1  consulta parametrizada no banco (sem IA, custo zero)
  Camada 2  modelo aberto/gratuito (Llama, Qwen etc. em pod ou Ollama)
  Camada 3  Claude: análise contextual e planejamento, só para usuário logado, com cota diária

Futuro (não implementado): uma camada 4 com modelo mais avançado para estudos aprofundados
(viabilidade, cenários). Para criá-la: novo valor em Camada, novo modelo no dicionário
`self.modelos` e uma regra em `_rotear`; `_escalar` já desce de camada em camada.

Quem não está identificado (usuario_id=None) só usa as camadas 1 e 2. A camada 3 tem cota diária
por usuário; se a cota ou a chamada falhar, a pergunta desce para a camada 2 em vez de dar erro.

Ordem de decisão:
  1. análise ou planejamento (ou texto muito longo) -> camada 3
  2. pedido de explicação                           -> camada 2 (com dado da camada 1 de contexto)
  3. indicador reconhecido e sem sobras             -> camada 1
  4. resto                                          -> camada 2; se o modelo não souber, sobe para a 3

Sem dependência de Django: a cota e o registro de uso entram por injeção (ver assistente.py).
"""
from __future__ import annotations

import json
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

RE_CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
RE_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def tokens(texto: str) -> set[str]:
    saida = set()
    for t in normalizar(texto).split():
        if t in STOP:
            continue
        saida.add(t[:-1] if len(t) > 3 and t.endswith("s") else t)
    return saida


def mascarar_documentos(texto: str) -> str:
    """CNPJ/CPF digitado pelo usuário nunca sai do servidor (nem para o modelo, nem para o log)."""
    return RE_CPF.sub("[documento]", RE_CNPJ.sub("[documento]", texto))


# Palavras que não mudam o indicador pedido ("quantas empresas existem em Porto Alegre").
NEUTRAS = tokens("quanta quantas quanto quantos existe existem ha esta estao total numero "
                 "quantidade porto alegre cidade capital ainda hoje no momento")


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

SISTEMA_ABERTO = (
    "Você é o assistente do Invest POA, plataforma que apresenta Porto Alegre a "
    "empreendedores e investidores. Responda em português, de forma curta e clara, "
    f"usando SOMENTE o CONTEXTO fornecido. {REGRAS} "
    f"Se o contexto não bastar, responda exatamente {NAO_SEI}."
)

SISTEMA_CLAUDE = (
    "Você é o assistente de análise e planejamento do Invest POA, plataforma que apresenta Porto "
    "Alegre a empreendedores e investidores. Responda em português, com raciocínio estruturado, "
    "cruzando os indicadores do CONTEXTO. Diga o que é dado (com fonte e período) e o que é "
    "hipótese ou interpretação, aponte os limites dos dados e peça o que faltar em vez de inventar. "
    f"{REGRAS}"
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

AVISO_LOGIN = ("\n\n(Análises mais profundas ficam disponíveis para usuários com login. "
               "Esta é uma resposta resumida.)")
AVISO_COTA = ("\n\n(Você atingiu o limite diário de análises completas; esta é uma resposta "
              "resumida. Tente novamente amanhã.)")
MSG_SEM_RESPOSTA = ("Não consegui responder isso com segurança agora. Tente reformular a pergunta "
                    "ou volte mais tarde.")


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

    # ---- API pública
    def responder(self, pergunta: str, usuario_id: Optional[str] = None) -> Resposta:
        """usuario_id=None é anônimo: só camadas 1 e 2 (gratuitas)."""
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
        q = normalizar(pergunta)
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
        melhor, melhor_score, melhor_tam, sobra = None, 0.0, 0, len(tq)
        for ind in self.indicadores:
            for frase in [ind.nome, *ind.sinonimos]:
                tf = tokens(frase)
                if not tf:
                    continue
                score = len(tf & tq) / len(tf)
                if (score, len(tf)) > (melhor_score, melhor_tam):
                    melhor, melhor_score, melhor_tam, sobra = ind, score, len(tf), len(tq - tf)
        return melhor, melhor_score, sobra

    # ---- camada 1
    def _tentar_camada1(self, pergunta, usuario_id, q, params) -> Resposta:
        ind, score, sobra = self._casar(q, params)
        # Só responde sem IA quando o indicador explica a pergunta inteira.
        if not ind or score < 1.0 or sobra:
            return self._camada2(pergunta, usuario_id, params, "nenhum indicador reconhecido")
        if ind.exige_bairro and not params.bairro:
            return Resposta(f"De qual bairro você quer saber {ind.nome.lower()}?",
                            Camada.CONSULTA, f"{ind.id}: falta bairro")
        if params.mes or (params.ano and not ind.aceita_ano):
            return self._camada2(pergunta, usuario_id, params, f"{ind.id}: período não suportado")
        dado = ind.consulta(params)
        onde = params.bairro or "Porto Alegre"
        if dado is None:   # dado ausente é "sem informação", nunca zero e nunca motivo para gastar IA
            return Resposta(f"Sem informação sobre {ind.nome.lower()} em {onde} nos dados disponíveis.",
                            Camada.CONSULTA, f"{ind.id}: sem dado")
        return Resposta(self._frase(ind, dado, params), Camada.CONSULTA,
                        f"indicador reconhecido: {ind.id}", fontes=[dado.fonte])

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
        r = self._chamar(Camada.MODELO_ABERTO, pergunta, params, motivo, aviso)
        if r:
            return r
        if pode_subir:
            return self._escalar(pergunta, usuario_id, params,
                                 f"{motivo}; modelo aberto sem resposta", ja_tentou_aberto=True)
        return Resposta(MSG_SEM_RESPOSTA, Camada.SEM_RESPOSTA, f"{motivo}; sem resposta")

    def _escalar(self, pergunta, usuario_id, params, motivo: str, ja_tentou_aberto: bool = False) -> Resposta:
        """Camada 3 (Claude). Sem login, sem cota ou se o Claude falhar, desce para a camada 2."""
        aviso = ""
        if usuario_id is None:
            motivo += "; anônimo"
            aviso = AVISO_LOGIN
        elif not self.cota.reservar(usuario_id, Camada.CLAUDE):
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

    @classmethod
    def _frase(cls, ind: Indicador, d: Dado, p: Parametros) -> str:
        onde = f" em {p.bairro}" if p.bairro else " em Porto Alegre"
        per = f" ({d.periodo})" if d.periodo else ""
        valor = f"R$ {cls._formatar(d.valor)}" if d.unidade == "R$" else f"{cls._formatar(d.valor)} {d.unidade}"
        return (f"{ind.nome}{onde}{per}: {valor}".rstrip() +
                f". Fonte: {d.fonte}, atualizado em {d.atualizado_em}.")
