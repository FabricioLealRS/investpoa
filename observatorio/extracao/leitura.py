"""Leitura em fluxo (ZIP e 7z) e conversão de campos. Método copiado de outra plataforma."""
import csv
import queue
import re
import threading
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation

CODIFICACAO = 'latin-1'


def linhas_do_zip(caminho):
    """Linhas (bytes, sem o fim de linha) do único arquivo do ZIP, sem descompactar em disco."""
    with zipfile.ZipFile(caminho) as z:
        membros = [i for i in z.infolist() if not i.is_dir()]
        if len(membros) != 1:
            raise ValueError(f'{caminho}: esperado 1 arquivo no ZIP, achei {len(membros)}.')
        with z.open(membros[0]) as f:
            for linha in f:
                yield linha.rstrip(b'\r\n')


def campos(linha, codificacao=CODIFICACAO):
    return next(csv.reader([linha.decode(codificacao)], delimiter=';', strict=True))


def basico_da_linha(linha):
    """Raiz de CNPJ (8 caracteres entre aspas) no começo da linha, sem decodificar a linha toda."""
    return linha[1:9].decode(CODIFICACAO) if linha[:1] == b'"' and linha[9:10] == b'"' else ''


def data_compacta(v):
    """AAAAMMDD; vazio, 0 e 00000000 = sem data."""
    v = (v or '').strip()
    if not v or set(v) == {'0'}:
        return None
    try:
        return date(int(v[:4]), int(v[4:6]), int(v[6:8]))
    except (ValueError, IndexError):
        return None


def decimal_br(v):
    v = (v or '').strip()
    if not v:
        return None
    try:
        return Decimal(v.replace('.', '').replace(',', '.'))
    except InvalidOperation:
        return None


def texto(v):
    return re.sub(r'\s+', ' ', (v or '').strip())


# ------------------------------------------------------------------ 7z em fluxo (RAIS e CAGED)

def linhas_7z(caminho, membro=None, *, blocos_na_fila=32):
    """Linhas (bytes) do membro de um 7z, sem gravar o conteúdo em disco: uma thread extrai e entrega os blocos por fila limitada."""
    import py7zr
    from py7zr.io import Py7zIO, WriterFactory
    fim = object()

    class Cancelado(Exception):
        pass

    class Escritor(Py7zIO):
        def __init__(self, fila, parar):
            self.fila, self.parar, self.total = fila, parar, 0

        def write(self, dados):
            if self.parar.is_set():
                raise Cancelado
            self.fila.put(bytes(dados))
            self.total += len(dados)
            return len(dados)

        def read(self, size=None):
            return b''

        def seek(self, offset, whence=0):
            return 0

        def flush(self):
            pass

        def size(self):
            return self.total

    class Fabrica(WriterFactory):
        def __init__(self, fila, parar):
            self.fila, self.parar = fila, parar

        def create(self, filename):
            return Escritor(self.fila, self.parar)

    with py7zr.SevenZipFile(caminho) as z:
        lista = [f.filename for f in z.list() if not f.is_directory]
    if membro is None:
        if len(lista) != 1:
            raise ValueError(f'{caminho}: esperado 1 membro no 7z, achei {len(lista)}.')
        membro = lista[0]
    fila, parar, erro = queue.Queue(maxsize=blocos_na_fila), threading.Event(), []

    def extrair():
        try:
            with py7zr.SevenZipFile(caminho) as z:
                z.extract(targets=[membro], factory=Fabrica(fila, parar))
        except Cancelado:
            pass
        except BaseException as exc:
            erro.append(exc)
        finally:
            fila.put(fim)

    t = threading.Thread(target=extrair, daemon=True)
    t.start()
    resto = b''
    try:
        while True:
            bloco = fila.get()
            if bloco is fim:
                break
            pedacos = (resto + bloco).split(b'\n')
            resto = pedacos.pop()
            yield from (p.rstrip(b'\r') for p in pedacos)
        if erro:
            raise erro[0]
        if resto:
            yield resto.rstrip(b'\r')
    finally:
        parar.set()
        while t.is_alive():
            try:
                fila.get(timeout=0.2)
            except queue.Empty:
                pass
        t.join()
