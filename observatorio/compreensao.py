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


# --------------------------------------------------------------------------- explicações (sem IA)

# Pedido de definição ou de leitura de um dado. "Por que o Centro tem tantas empresas?" é análise e fica de fora.
RE_DEFINICAO = re.compile(
    r"\b(o que (e|eh|sao|significa|significam|quer dizer|querem dizer|mede|conta|seria)|que (e|significa) (o|a|os|as)|"
    r"explica\w*|explique|me explica|como (e|eh|foi|sao) (calculad\w*|feit\w*|medid\w*|contad\w*)|como (se )?calcula\w*|"
    r"como (ler|interpretar|entender)|como (eu )?leio|de onde (vem|veio|vieram|saiu|sai)|qual (a|e a) fonte|fonte d\w*|"
    r"por ?que (nao |a |o |se )?(\w+ ){0,2}(mediana|media|mei|cnae|cnpj|rais|caged|censo|simples)\b|(mediana|media) (e|eh) (melhor|diferente)|"
    r"definicao|significado|metodologia d\w*|isso (e|significa) (bom|boa|ruim|alt[oa]|baix[oa]|muito|pouco)|e (alt[oa]|baix[oa]|bom|boa|ruim)|"
    r"esta (alt[oa]|baix[oa]|acima|abaixo)|acima da media|abaixo da media|como esta (o|a) \w+)\b")
# Pedido de explicação com o assunto no meio ("como a remuneração mediana é calculada?"): só detecta; para limpar a
# pergunta, tira-se apenas as palavras do pedido (RE_DEF_PALAVRAS), e o assunto continua para achar o indicador.
RE_DEF_AMPLA = re.compile(
    r"\b(como\b.{0,60}\b(calculad\w*|medid\w*|contad\w*|estimad\w*|feit[oa]s?|definid\w*|obtid\w*|chega|chegam|calcula\w*)|"
    r"calculo d\w*|como funciona\w*|(para|pra) que serve\w*|o que (mede|medem|indica|indicam|mostra|mostram|representa\w*)|"
    r"de onde (vem|vem|saem|sai)|(qual|quais) (e |sao )?(a |as )?(fonte|fontes|origem|metodologia)|significa\w*|(e|eh|sao|foi) (calculad|medid|estimad)\w*)\b")
RE_DEF_PALAVRAS = re.compile(
    r"\b(como|calculad\w*|calculo|calcula\w*|medid\w*|contad\w*|estimad\w*|feit[oa]s?|definid\w*|obtid\w*|chega|chegam|funciona\w*|"
    r"serve\w*|para que|pra que|mede|medem|indica|indicam|mostra|mostram|representa\w*|fonte|fontes|origem|metodologia|onde|vem|saem|sai|"
    r"significa\w*|dado|dados|numero|indicador)\b")


def pede_definicao(q: str) -> bool:
    return bool(RE_DEFINICAO.search(q) or RE_DEF_AMPLA.search(q))

NOMES_FONTE = {
    "cnpj": "Cadastro Nacional da Pessoa Jurídica (Receita Federal)", "rais": "RAIS (Ministério do Trabalho e Emprego)",
    "caged": "Novo CAGED (Ministério do Trabalho e Emprego)", "censo": "Censo Demográfico (IBGE)",
    "iss": "Transparência Ativa de ISS (Receita Municipal)",
    "malha": "limites oficiais dos bairros de Porto Alegre", "cnefe": "Cadastro de Endereços do Censo (IBGE)",
}

# A fonte dita numa frase ("Os dados vêm do Censo do IBGE").
NOMES_FONTE_DE = {
    "cnpj": "do cadastro de CNPJ da Receita Federal", "rais": "da RAIS, do Ministério do Trabalho",
    "caged": "do Novo CAGED, do Ministério do Trabalho", "censo": "do Censo do IBGE",
    "iss": "do painel de Transparência Ativa de ISS da Receita Municipal",
    "malha": "dos limites oficiais dos bairros", "cnefe": "do cadastro de endereços do Censo, do IBGE",
}

# Termos que aparecem nas telas e não são um indicador só. Texto curto, no mesmo espírito dos botões "i".
GLOSSARIO = {
    "mei": ("MEI (microempreendedor individual)",
            "É o regime mais simples de empresa, para quem fatura até o limite anual da lei e tem no máximo um empregado. "
            "O Invest POA não trata o MEI à parte: as contagens de empresas das telas incluem os MEI, sem separá-los por tipo.", ["cnpj"]),
    "cnae": ("CNAE (Classificação Nacional de Atividades Econômicas)",
             "É o código da atividade principal de cada empresa. As seções (letras, como G = comércio) são as grandes áreas da economia; "
             "o grupo são os 3 primeiros dígitos; a subclasse é a atividade exata. Por bairro, as seções representam as grandes áreas da economia.", ["cnpj"]),
    "cnpj": ("Cadastro de CNPJ",
             "É o registro de empresas da Receita Federal. Conta estabelecimentos (matriz e filiais) pelo endereço cadastrado. "
             "Um CNPJ ativo não garante que o negócio esteja funcionando, e a saída do cadastro nem sempre é um fechamento: "
             "a Receita também baixa em lote empresas paradas há anos.", ["cnpj"]),
    "rais": ("RAIS", "É a declaração anual dos empregadores ao Ministério do Trabalho, com os empregos formais ativos em 31 de dezembro. "
             "Não inclui informais nem quem trabalha por conta própria, e o setor público pesa muito nos números da capital.", ["rais"]),
    "caged": ("Novo CAGED", "É o registro mensal de admissões e desligamentos com carteira assinada. O saldo é admissões menos "
              "desligamentos; os meses mais recentes ainda recebem declarações atrasadas.", ["caged"]),
    "censo": ("Censo Demográfico", "É a contagem da população feita pelo IBGE; os números de moradores, domicílios, renda e idade "
              "são de 2022, sem correção pela inflação.", ["censo"]),
    "simples": ("Simples Nacional", "É o regime de impostos simplificado para micro e pequenas empresas. Nas telas, o Simples aparece "
                "separado das demais empresas.", ["cnpj"]),
    "saida": ("Saída do cadastro", "É quando um CNPJ deixa de estar ativo. Pode ser encerramento pedido pela empresa, baixa feita pela "
              "Receita (em geral de empresas já paradas, em lote) ou reorganização. Por isso saída não é o mesmo que fechamento.", ["cnpj"]),
    "mediana": ("Mediana", "É o valor do meio: se você ordenar todos os salários do menor para o maior, a mediana é o que fica "
                "no centro, com metade das pessoas ganhando menos e metade ganhando mais. Ela é usada no lugar da média porque poucos "
                "salários muito altos puxam a média para cima e escondem o que a maioria recebe; por isso a mediana mostra melhor o "
                "salário típico.", ["rais"]),
}
APELIDOS_GLOSSARIO = {"microempreendedor": "mei", "microempreendedores": "mei", "meis": "mei", "secao": "cnae", "secoes": "cnae",
                      "subclasse": "cnae", "receita": "cnpj", "cadastro": "cnpj", "ibge": "censo", "baixa": "saida",
                      "baixas": "saida", "saidas": "saida", "fechamento": "saida"}


_STR = r"'(?:[^'\\]|\\.)*'"


def _js_str(s: str) -> str:
    return s[1:-1].replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def carregar_definicoes(caminho: str) -> dict[str, dict]:
    """Lê as definições dos botões "i" das telas (objeto DEF de static/info.js): uma fonte só para a tela e para a Rê.

    Devolve {chave: {"t": título, "m": o que mede, "c": como é calculado, "k": cuidado ao ler, "f": [fontes], "a": âncora}}.
    Se o arquivo mudar de formato, devolve o que conseguir ler (ou nada): a Rê apenas deixa de explicar."""
    try:
        with open(caminho, encoding="utf-8") as fh:
            js = fh.read()
    except OSError:
        return {}
    consts = {m.group(1): _js_str(m.group(2)) for m in re.finditer(rf"var (\w+) = ({_STR});", js)}
    ini = js.find("var DEF = {")
    fim = js.find("\n  };", ini)
    if ini < 0 or fim < 0:
        return {}
    saida = {}
    for linha in re.finditer(r"^\s*(\w+): \{(.*)\},?\s*$", js[ini:fim], re.M):
        campos = {}
        for c in re.finditer(rf"(\w+): (\[[^\]]*\]|(?:{_STR}|[A-Z_]+)(?:\s*\+\s*(?:{_STR}|[A-Z_]+))*)", linha.group(2)):
            nome, valor = c.group(1), c.group(2)
            if valor.startswith("["):
                campos[nome] = [_js_str(x) for x in re.findall(_STR, valor)]
            else:
                partes = re.findall(rf"{_STR}|[A-Z_]+", valor)
                campos[nome] = "".join(_js_str(p) if p.startswith("'") else consts.get(p, "") for p in partes)
        if campos.get("t") and campos.get("m"):
            saida[linha.group(1)] = campos
    return saida


# --------------------------------------------------------------------------- "no Bom Fim", "na Restinga", "em Petrópolis"

_EM = {"Petrópolis", "Higienópolis", "Teresópolis", "Ipanema", "Três Figueiras", "São Caetano", "Santa Cecília"}
_FEMININOS = {"Vila", "Cidade", "Lomba", "Restinga", "Azenha", "Tristeza", "Glória", "Floresta", "Auxiliadora", "Medianeira",
              "Serraria", "Cavalhada", "Bela", "Boa", "Ponta", "Pedra", "Hípica", "Agronomia", "Independência", "Praia",
              "Chácara", "Aberta", "Cascata", "Extrema", "Farroupilha", "Santa", "Pitinga"}


def preposicao(bairro: str) -> str:
    """Como se diz "em" antes do nome do bairro: "no", "na" ou "em"."""
    if bairro in _EM:
        return "em"
    return "na" if bairro.split()[0] in _FEMININOS else "no"


def _art(prep: str, maiuscula: bool) -> str:
    a = "o" if prep == "no" else "a"
    return a.upper() if maiuscula else a


def com_preposicoes(texto: str, bairros) -> str:
    """Troca "em Bom Fim"/"de Bom Fim" por "no Bom Fim"/"do Bom Fim" nos textos montados por modelo."""
    for b in bairros:
        if b not in texto:
            continue
        prep = preposicao(b)
        if prep == "em":
            continue
        de = "do" if prep == "no" else "da"
        texto = re.sub(rf"\bEm {re.escape(b)}\b", f"{prep.capitalize()} {b}", texto)
        texto = re.sub(rf"\bem {re.escape(b)}\b", f"{prep} {b}", texto)
        texto = re.sub(rf"\bde {re.escape(b)}\b", f"{de} {b}", texto)
        texto = re.sub(rf"(^|[.!?] |, )({re.escape(b)}) (tem|conta|registrou|reúne|concentra|aparece|fica|soma)\b",
                       lambda m: f"{m.group(1)}{_art(prep, m.group(1) != ', ')} {m.group(2)} {m.group(3)}", texto)
        texto = re.sub(rf"\b([Ss])obre {re.escape(b)}\b", lambda m: f"{m.group(1)}obre {'o' if prep == 'no' else 'a'} {b}", texto)
        texto = re.sub(rf", então {re.escape(b)} fica", f", então {'o' if prep == 'no' else 'a'} {b} fica", texto)
    return texto


# --------------------------------------------------------------------------- ocupações (CBO 2002)

_OCUP_STOP = {"de", "do", "da", "dos", "das", "em", "e", "a", "o", "no", "na", "nos", "nas", "geral", "exceto", "para",
              "com", "ou", "por", "um", "uma", "as", "os", "ao", "aos"}
# Cabeças que sozinhas não dizem a profissão ("operador", "técnico"): precisam de mais uma palavra do nome.
GENERICAS_OCUP = set("operador tecnico trabalhador auxiliar assistente agente supervisor gerente diretor chefe analista oficial "
                     "mestre produtor empregado inspetor preparador encarregado ajudante coordenador especialista consultor "
                     "tecnologo profissional criador condutor cortador montador instalador confeccionador membro "
                     "dirigente administrador pesquisador".split())
# Como as pessoas chamam a profissão -> palavras do nome na CBO.
APELIDOS_OCUP = {
    "motoboy": "motociclista transporte documento", "motoboys": "motociclista transporte documento",
    "entregador": "motociclista transporte documento", "garconete": "garcom", "garconetes": "garcom",
    "diarista": "empregado domestico diarista", "diaristas": "empregado domestico diarista",
    "domestica": "empregado domestico servico", "domesticas": "empregado domestico servico",
    "doceira": "doceiro", "faxina": "faxineiro", "limpeza": "faxineiro", "caixa": "operador caixa",
    "caixas": "operador caixa", "desenvolvedor": "programador", "dev": "programador", "porteira": "porteiro",
    "baba": "baba", "babas": "baba", "telemarketing": "operador telemarketing", "frentista": "frentista",
    "atendente": "atendente", "dentista": "cirurgiao dentista clinico", "dentistas": "cirurgiao dentista clinico",
    "medica": "medico", "medicas": "medico", "uber": "motorista carro passeio", "taxista": "motorista taxi", "repositor": "repositor mercadoria", "estoquista": "estoquista",
    "jardineira": "jardineiro", "pintora": "pintor", "contadora": "contador",
}
RE_OCUP_INTENCAO = re.compile(r"\b(salario|salarios|ganha|ganham|ganhar|ganho|paga|pagam|pago|remuneracao|renda|contrat\w*|admiss\w*|"
                              r"admitid\w*|vaga|vagas|emprego|empregos|profiss\w*|ocupac\w*|cargo|cargos|funcao|trabalh\w*|demit\w*|"
                              r"deslig\w*|saldo)\b")


def raiz_ocup(t: str) -> str:
    """Forma única de uma palavra de profissão: sem plural e no masculino da CBO ("vendedoras" -> "vendedor")."""
    if len(t) <= 3:
        return t
    for suf, rep in (("oras", "or"), ("ores", "or"), ("ora", "or"), ("eiras", "eiro"), ("eiros", "eiro"), ("eira", "eiro"),
                     ("oes", "ao"), ("aes", "ao"), ("ns", "m"), ("istas", "ista")):
        if t.endswith(suf):
            return t[: -len(suf)] + rep
    if t.endswith("s") and len(t) > 4:
        t = t[:-1]
    if t.endswith("a") and len(t) > 4 and not t.endswith("ista"):
        t = t[:-1] + "o"
    return t


@dataclass
class OcupacaoAchada:
    codigos: list            # do mais provável ao menos; mais de um = o nome serve a várias ocupações
    palavras: set            # palavras da pergunta usadas pela profissão
    termo: str               # como a pessoa escreveu ("faxineira")
    exata: bool              # o nome inteiro da ocupação bateu


class IndiceOcupacoes:
    """Acha uma profissão da CBO na pergunta já normalizada: cabeça do nome ("vendedor") e, se houver, o resto
    ("de comércio varejista"). Cabeças genéricas ("operador") só valem com mais uma palavra do nome."""

    def __init__(self, nomes: dict, bloqueadas: set = frozenset()):
        import unicodedata

        def normalizar(t):
            t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c)).lower()
            return re.sub(r"[^a-z0-9]+", " ", t).strip()
        self.nomes = nomes
        self.palavras_nome: dict[str, list[str]] = {}
        self.por_cabeca: dict[str, list[str]] = {}
        for cod, nome in nomes.items():
            ws = [raiz_ocup(w) for w in normalizar(nome).split() if w not in _OCUP_STOP]
            if not ws:
                continue
            self.palavras_nome[cod] = ws
            self.por_cabeca.setdefault(ws[0], []).append(cod)
        self.vocabulario = {w for ws in self.palavras_nome.values() for w in ws}
        self.bloqueadas = {raiz_ocup(w) for w in bloqueadas}      # palavras de indicador ("empregados"): pedem 2ª palavra

    def achar(self, q: str) -> Optional[OcupacaoAchada]:
        ws = q.split()
        expandidas: list[tuple[str, str]] = []      # (palavra escrita, raiz)
        for w in ws:
            if w in APELIDOS_OCUP:
                expandidas += [(w, raiz_ocup(x)) for x in APELIDOS_OCUP[w].split()]
            elif w not in _OCUP_STOP:
                expandidas.append((w, raiz_ocup(w)))
        intencao = bool(RE_OCUP_INTENCAO.search(q))
        melhor = None
        for i, (escrita, r) in enumerate(expandidas):
            codigos = self.por_cabeca.get(r)
            if not codigos:
                continue
            resto = {x for j, (_, x) in enumerate(expandidas) if j != i}
            notas = {c: len(set(self.palavras_nome[c][1:]) & resto) for c in codigos}
            topo = max(notas.values())
            if (r in GENERICAS_OCUP or r in self.bloqueadas) and topo == 0:
                continue                                 # "auxiliar" ou "empregados" sozinhos não dizem a profissão
            escolhidos = [c for c in codigos if notas[c] == topo]
            exatos = [c for c in escolhidos if len(self.palavras_nome[c]) == topo + 1]
            if not exatos and topo == 0 and len(codigos) > 1 and not intencao:
                continue                                 # "professor" solto, sem falar de salário ou contratação
            if exatos:
                escolhidos = exatos
            usadas = {escrita} | {e for e, x in expandidas if any(x in self.palavras_nome[c][1:] for c in escolhidos)}
            achado = OcupacaoAchada(escolhidos, usadas, escrita, bool(exatos) and len(set(
                self.nomes[c] for c in escolhidos)) == 1)
            chave = (topo, achado.exata, -len(escolhidos))
            if melhor is None or chave > melhor[0]:
                melhor = (chave, achado)
        return melhor[1] if melhor else None
