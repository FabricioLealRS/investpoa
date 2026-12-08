"""Leitura dos CSV nacionais do IBGE (Censo 2022) em fluxo, guardando só Porto Alegre. Método copiado de outra plataforma.

Os arquivos são nacionais: aqui são lidos apenas para extrair registros cujo código começa com 4314902. O restante é descartado em memória
(nada de outros municípios é gravado, impresso ou contabilizado)."""
import csv
import io
import zipfile
from decimal import Decimal, InvalidOperation

IBGE = '4314902'


def numero(txt):
    """Aceita '5761.34', '4935,25', '1.234,56'; vazio, '.', 'X' e '-' viram None (sigilo ou ausência: nunca zero)."""
    t = (txt or '').strip()
    if t in ('', '.', '..', 'X', 'x', '-'):
        return None
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return float(Decimal(t))
    except InvalidOperation:
        return None


def registros_poa(caminho, coluna='CD_SETOR'):
    """Gera dict {COLUNA: texto} das linhas de Porto Alegre do único CSV do ZIP."""
    with zipfile.ZipFile(caminho) as z:
        membro = next(i for i in z.infolist() if not i.is_dir())
        with z.open(membro) as bruto:
            amostra = bruto.read(4096)
        codificacao = 'utf-8-sig'
        try:
            amostra.decode(codificacao)
        except UnicodeDecodeError:
            codificacao = 'latin-1'
        with z.open(membro) as bruto:
            texto = io.TextIOWrapper(bruto, encoding=codificacao, errors='replace', newline='')
            primeira = texto.readline()
            sep = ';' if primeira.count(';') > primeira.count(',') else ','
            cab = [c.strip().upper() for c in next(csv.reader([primeira], delimiter=sep))]
            if coluna not in cab:
                raise ValueError(f'{caminho}: coluna {coluna} não encontrada; colunas: {cab[:6]}')
            i = cab.index(coluna)
            for r in csv.reader(texto, delimiter=sep):
                if r and len(r) > i and r[i].startswith(IBGE):
                    yield {cab[j]: r[j] for j in range(min(len(cab), len(r)))}
