"""Compreensão da pergunta pela Rê, só com código (sem modelo de linguagem).

Reconhece, a partir do texto já normalizado e corrigido pelo roteador:
  - setores (seções da CNAE), com a diferença entre o nome do setor ("comércio") e um exemplo de atividade
    ("restaurante"), que só se aproxima do setor e por isso pede confirmação antes de responder;
  - bairros pelo nome inteiro, por apelido ("centro", "moinhos") ou por uma parte distintiva do nome, e quando
    a parte serve para mais de um bairro ("belém"), a lista de candidatos para perguntar qual é;
  - zonas da cidade (que não são bairros), pedidos de ranking, de comparação, de continuação ("e no Bom Fim?"),
    e respostas curtas de sim ou não a uma sugestão.

Por bairro, a Rê trabalha só com setores (seções da CNAE), nunca com atividade específica nem com rua ou endereço.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# --------------------------------------------------------------------------- setores (seções da CNAE)

# letra: (palavras que nomeiam o setor, exemplos de atividade que ficam dentro dele)
SETORES = {
    "A": ("agropecuaria agricultura pecuaria pesca rural agro", "fazenda sitio horta"),
    "C": ("industria industrias industrial manufatura transformacao", "fabrica fabricas confeccao"),
    "F": ("construcao construtora construtoras", "obra obras reforma reformas empreiteira"),
    "G": ("comercio comercial varejo atacado", "loja lojas mercado mercados supermercado supermercados mercadinho "
          "oficina oficinas mecanica autopecas minimercado"),
    "H": ("transporte transportes logistica armazenagem correio", "entrega entregas frete fretes transportadora"),
    "I": ("alimentacao alojamento hotelaria", "restaurante restaurantes bar bares lanchonete lanchonetes cafe cafes "
          "cafeteria cafeterias hotel hoteis pousada pousadas hostel pizzaria pizzarias"),
    "J": ("tecnologia informatica software comunicacao", "startup startups aplicativo aplicativos"),
    "K": ("financas financeiro financeiras seguros seguradora seguradoras", "banco bancos"),
    "L": ("imobiliaria imobiliarias imobiliario imobiliarios", "imoveis corretor corretores"),
    "M": ("profissionais cientificas tecnicas", "advocacia advogado advogados contabilidade contador contadores "
          "escritorio escritorios consultoria consultorias arquitetura engenharia publicidade"),
    "N": ("administrativos", "limpeza vigilancia portaria agencia agencias locadora locadoras"),
    "O": ("administracao publica", "governo prefeitura"),
    "P": ("educacao ensino", "escola escolas curso cursos creche creches faculdade"),
    "Q": ("saude", "clinica clinicas hospital hospitais consultorio consultorios medico medicos"),
    "R": ("cultura artes esporte esportes lazer entretenimento", "academia academias teatro"),
    "S": ("outros servicos", "salao saloes cabeleireiro cabeleireiros beleza estetica lavanderia"),
}

# "administração pública" e "outros serviços" só valem juntos (sozinhas, as palavras confundem).
SETOR_FRASES = {"administracao publica": "O", "outros servicos": "S", "setor publico": "O",
                "servico publico": "O", "tecnologia da informacao": "J"}
_SO_EM_FRASE = {"administracao", "publica", "outros", "servicos"}


def _indice_setores():
    nome, exemplo = {}, {}
    for letra, (nomes, exemplos) in SETORES.items():
        for p in nomes.split():
            if p not in _SO_EM_FRASE:
                nome[p] = letra
        for p in exemplos.split():
            exemplo[p] = letra
    return nome, exemplo


SETOR_NOME, SETOR_EXEMPLO = _indice_setores()
PALAVRAS_SETOR = " ".join(list(SETOR_NOME) + list(SETOR_EXEMPLO) + [p for f in SETOR_FRASES for p in f.split()])


@dataclass
class Setor:
    letra: str
    aproximado: bool          # True: a pessoa citou uma atividade ("restaurante"), não o setor
    palavras: list[str]       # palavras da pergunta usadas para reconhecer o setor
    citado: str = ""          # como a pessoa escreveu ("restaurantes")


def achar_setor(q: str) -> Optional[Setor]:
    """O setor citado na pergunta (normalizada). Nome do setor vence exemplo de atividade."""
    cheio = f" {q} "
    for frase, letra in SETOR_FRASES.items():
        if f" {frase} " in cheio:
            return Setor(letra, False, frase.split(), frase)
    palavras = q.split()
    for p in palavras:
        if p in SETOR_NOME:
            return Setor(SETOR_NOME[p], False, [p], p)
    for p in palavras:
        if p in SETOR_EXEMPLO:
            return Setor(SETOR_EXEMPLO[p], True, [p], p)
    return None


# --------------------------------------------------------------------------- bairros

# Apelidos: como as pessoas chamam o bairro no dia a dia (normalizado -> nome normalizado do cadastro).
APELIDOS = {
    "centro": "centro historico", "centrao": "centro historico", "moinhos": "moinhos de vento",
    "montserrat": "mont serrat", "monte serrat": "mont serrat", "menino de deus": "menino deus",
    "mont serra": "mont serrat", "ipiranga": "vila ipiranga", "assuncao": "vila assuncao",
    "lindoia": "jardim lindoia", "botanico": "jardim botanico", "petropoles": "petropolis",
    "tres figueira": "tres figueiras", "praia belas": "praia de belas", "cidade baixo": "cidade baixa",
}

# Palavras dos nomes de bairro que, sozinhas, não indicam bairro nenhum (são genéricas ou do dia a dia).
GENERICAS = set("""
vila jardim santa santo sao parque morro morros ponta passo nossa senhora alto novo nova velho velha boa bom bela belas
vista rio ceu sol areia deus baixa fim pessoa aberta campo historico sul norte leste grossa redonda pedra pedras das dos
de do da e cidade costa maria rosa lima jose joao pedro chapeu coronel silva branco conceicao santana
""".split())

# Zonas e regiões: a Rê trabalha por bairro (malha oficial), não por zona.
RE_ZONA = re.compile(r"\b(zona (sul|norte|leste|oeste|central)|extremo sul|regiao (sul|norte|leste|central|metropolitana)|"
                     r"grande porto alegre|orla)\b")

# Pedidos que valem para a cidade inteira (o bairro não é citado de propósito).
RE_CIDADE = re.compile(r"\b(porto alegre|poa|cidade toda|cidade inteira|toda a cidade|capital|municipio|cidade(?! baixa))\b")


@dataclass
class BairrosAchados:
    nomes: list[str] = field(default_factory=list)            # nomes do cadastro, na ordem em que aparecem
    duvida: list[str] = field(default_factory=list)           # candidatos quando uma palavra serve a vários
    palavras: set[str] = field(default_factory=set)           # palavras da pergunta consumidas
    trocas: list[tuple[str, str]] = field(default_factory=list)   # (como escreveu, bairro entendido)


class IndiceBairros:
    def __init__(self, bairros: dict[str, str]):
        """bairros: nome normalizado -> nome do cadastro."""
        self.bairros = bairros
        partes: dict[str, set[str]] = {}
        for norm in bairros:
            for p in norm.split():
                if len(p) >= 4 and p not in GENERICAS:
                    partes.setdefault(p, set()).add(norm)
        self.partes = partes
        self.apelidos = {a: n for a, n in APELIDOS.items() if n in bairros}

    def achar(self, q: str) -> BairrosAchados:
        r = BairrosAchados()
        palavras = q.split()
        livres = [True] * len(palavras)
        posicoes: list[tuple[int, str]] = []

        def marcar(alvo: list[str]) -> Optional[int]:
            k = len(alvo)
            for i in range(len(palavras) - k + 1):
                if palavras[i:i + k] == alvo and all(livres[i:i + k]):
                    for j in range(i, i + k):
                        livres[j] = False
                    return i
            return None

        # 1) nome inteiro (longos primeiro: "Jardim Floresta" antes de "Floresta"), 2) apelido
        candidatos = sorted(self.bairros, key=lambda n: -len(n)) + sorted(self.apelidos, key=lambda a: -len(a))
        for nome in candidatos:
            while True:
                i = marcar(nome.split())
                if i is None:
                    break
                norm = self.apelidos.get(nome, nome)
                posicoes.append((i, self.bairros[norm]))
                r.palavras.update(nome.split())
                if nome in self.apelidos:
                    r.trocas.append((nome, self.bairros[norm]))
        # 3) parte distintiva do nome ("sabara" -> Jardim Sabará; "belem" -> Belém Novo ou Belém Velho?)
        for i, p in enumerate(palavras):
            if not livres[i] or p not in self.partes:
                continue
            donos = sorted(self.partes[p])
            if len(donos) == 1:
                posicoes.append((i, self.bairros[donos[0]]))
                r.trocas.append((p, self.bairros[donos[0]]))
            elif not r.duvida:
                r.duvida = [self.bairros[d] for d in donos]
            r.palavras.add(p)
            livres[i] = False
        vistos = set()
        for _, nome in sorted(posicoes):
            if nome not in vistos:
                vistos.add(nome)
                r.nomes.append(nome)
        if r.nomes:
            r.duvida = []
        return r


# --------------------------------------------------------------------------- intenções curtas

RE_SIM = re.compile(r"^(sim|s|isso|isso mesmo|exato|exatamente|claro|pode ser|pode|ok|okay|beleza|quero|esse|essa|"
                    r"correto|certo|positivo|afirmativo|uhum|aham|isso ai|e isso|foi isso)( mesmo| sim| por favor| obrigad[oa])*$")
RE_NAO = re.compile(r"^(nao|n|nada disso|negativo|errado|nao e isso|nao foi isso|outra coisa|nenhum|nenhuma)( obrigad[oa])?$")

# Continuação da conversa: "e no Bom Fim?", "e a renda?", "agora o Centro", "e em 2023?"
RE_SEGUE = re.compile(r"^(e|e no|e na|e em|e o|e a|e os|e as|e quanto|e para|e pro|e pra|agora|tambem|mesma coisa|o mesmo|e se for)\b")

# Ranking de bairros: "qual bairro tem mais empresas", "bairros com maior renda", "top 5 bairros em população"
RE_BAIRRO_PALAVRA = re.compile(r"\bbairros?\b")
RE_MAIS = re.compile(r"\b(mais|maior|maiores|top|ranking|lider\w*|primeiros|mais alt[oa]s?)\b")
RE_MENOS = re.compile(r"\b(menos|menor|menores|mais baix[oa]s?|ultimos|piores)\b")

# Palavras que invertem o sentido do ranking: "bairros mais pobres" = menor renda.
RE_INVERSO = re.compile(r"\b(pobres?|humildes?|carentes?|vazios?|despovoados?|novas?|jovens)\b")

RE_COMPARA = re.compile(r"\b(compar\w*|versus|vs|x|contra|diferenca|entre)\b")

# Nomes das seções (os mesmos da tabela Secao); o assistente.py pode passar os do banco.
NOMES_SETOR = {
    "A": "Agropecuária, pesca e florestal", "B": "Indústrias extrativas", "C": "Indústria de transformação",
    "D": "Eletricidade e gás", "E": "Água, esgoto e resíduos", "F": "Construção", "G": "Comércio e reparação de veículos",
    "H": "Transporte, armazenagem e correio", "I": "Alojamento e alimentação", "J": "Informação e comunicação",
    "K": "Finanças e seguros", "L": "Atividades imobiliárias", "M": "Atividades profissionais, científicas e técnicas",
    "N": "Serviços administrativos e complementares", "O": "Administração pública", "P": "Educação",
    "Q": "Saúde e serviços sociais", "R": "Artes, cultura, esporte e recreação", "S": "Outros serviços",
    "T": "Serviços domésticos", "U": "Organismos internacionais",
}
