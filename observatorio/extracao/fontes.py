"""Download das fontes públicas, com retomada. Método copiado de outra plataforma, sem o catálogo e sem banco.

Só URLs fixas neste arquivo (nunca vindas de requisição). Redirecionamentos: no máximo 5 saltos, só em HTTPS e dentro de HOSTS.
Os parciais ficam em `<arquivo>.part` e são retomados quando o servidor aceita `Range`; o arquivo final só aparece depois de completo."""
import ftplib
import hashlib
import os
import re
import time
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree import ElementTree

import requests
from django.conf import settings

UA = 'InvestPOA/1.0 (dados abertos; pesquisa)'
TIMEOUT = (15, 60)
CHUNK = 256 * 1024
MAX_SALTOS = 5
HOSTS = {'arquivos.receitafederal.gov.br', 'ftp.ibge.gov.br', 'geoftp.ibge.gov.br', 'dadosabertos.poa.br', 'ftp.mtps.gov.br'}

RECEITA_RAIZ = 'https://arquivos.receitafederal.gov.br/'
RECEITA_DAV = RECEITA_RAIZ + 'public.php/webdav/Dados/Cadastros/CNPJ'
IBGE_MALHA = {
    'municipio': 'https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/UFs/RS/RS_Municipios_2025.zip',
    'bairros': 'https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/bairros/shp/UF/RS/RS_bairros_CD2022.zip',
    'setores': 'https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/malha_com_atributos/setores/shp/UF/RS/RS_setores_CD2022.zip',
}
CNEFE_URL = ('https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/'
             'Arquivos_CNEFE/CSV/Municipio/43_RS/4314902_PORTO_ALEGRE.zip')
DATAPOA = 'https://dadosabertos.poa.br'


class DownloadError(Exception):
    pass


def pasta(*partes):
    p = Path(settings.FONTES_DIR).joinpath(*partes)
    p.mkdir(parents=True, exist_ok=True)
    return p


def nova_sessao():
    s = requests.Session()
    s.trust_env = False
    s.headers.update({'User-Agent': UA, 'Accept-Encoding': 'identity'})
    return s


def _abrir(sessao, metodo, url, *, headers=None, auth=None, params=None, stream=True, timeout=TIMEOUT):
    """Segue redirecionamentos à mão; credencial só no primeiro host."""
    inicial = urlsplit(url).hostname
    for _ in range(MAX_SALTOS + 1):
        partes = urlsplit(url)
        if partes.scheme != 'https' or partes.hostname not in HOSTS:
            raise DownloadError(f'URL fora dos hosts permitidos: {partes.hostname}')
        try:
            r = sessao.request(metodo, url, headers=headers, params=params, timeout=timeout, stream=stream, allow_redirects=False,
                               auth=auth if partes.hostname == inicial else None)
        except requests.RequestException:
            raise DownloadError('Falha de rede; repita para retomar.') from None
        if r.status_code in (301, 302, 303, 307, 308):
            url, params = urljoin(url, r.headers.get('Location', '')), None
            r.close()
            continue
        return r
    raise DownloadError('Excesso de redirecionamentos.')


def _sha256(caminho):
    h = hashlib.sha256()
    with caminho.open('rb') as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b''):
            h.update(bloco)
    return h.hexdigest()


class _Ritmo:
    def __init__(self, cb):
        self.cb, self.ultimo = cb, 0.0

    def __call__(self, feito, total, forcar=False):
        if forcar or time.monotonic() - self.ultimo >= 2:
            self.ultimo = time.monotonic()
            self.cb(feito, total)


def baixar_http(url, destino, progresso=lambda f, t: None, *, auth=None, sessao=None, validar_html=False):
    """Baixa `url` para `destino` (retoma o `.part`). Devolve {'tamanho_bytes', 'sha256'}."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + '.part')
    ritmo = _Ritmo(progresso)
    proprio = sessao is None
    sessao = sessao or nova_sessao()
    try:
        posicao = parcial.stat().st_size if parcial.exists() else 0
        with _abrir(sessao, 'GET', url, headers={'Range': f'bytes={posicao}-'} if posicao else {}, auth=auth) as r:
            if r.status_code == 404:
                raise DownloadError('Arquivo não publicado na origem.')
            if r.status_code == 416:
                final = posicao
            elif r.status_code in (200, 206):
                if r.status_code == 200:
                    posicao = 0
                restante = int(r.headers.get('Content-Length', 0) or 0)
                total = posicao + restante if restante else None
                if validar_html and 'text/html' in r.headers.get('Content-Type', '').lower():
                    raise DownloadError('A origem devolveu uma página em vez do arquivo.')
                with parcial.open('ab' if r.status_code == 206 else 'wb') as saida:
                    feito = posicao
                    for pedaco in r.iter_content(CHUNK):
                        saida.write(pedaco)
                        feito += len(pedaco)
                        ritmo(feito, total)
                final = parcial.stat().st_size
                if total and final != total:
                    raise DownloadError('Download incompleto; repita para retomar do ponto em que parou.')
            else:
                raise DownloadError(f'A origem respondeu HTTP {r.status_code}.')
        if final == 0:
            parcial.unlink(missing_ok=True)
            raise DownloadError('Arquivo sem conteúdo.')
        os.replace(parcial, destino)
        ritmo(final, final, True)
        return {'tamanho_bytes': final, 'sha256': _sha256(destino)}
    finally:
        if proprio:
            sessao.close()


def baixar_ftp(url, destino, progresso=lambda f, t: None):
    """FTP anônimo (MTE: RAIS e CAGED), com retomada."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + '.part')
    partes = urlsplit(url)
    if partes.hostname not in HOSTS:
        raise DownloadError('Host FTP fora da lista permitida.')
    ftp = ftplib.FTP(timeout=60)
    try:
        ftp.connect(partes.hostname, partes.port or 21)
        ftp.login()
        ftp.voidcmd('TYPE I')
        caminho = unquote(partes.path)
        try:
            total = ftp.size(caminho)
        except ftplib.error_perm:
            raise DownloadError('Arquivo não publicado na origem.') from None
        posicao = parcial.stat().st_size if parcial.exists() else 0
        if posicao > (total or 0):
            parcial.unlink()
            posicao = 0
        ritmo = _Ritmo(progresso)
        if posicao < (total or 0):
            with parcial.open('ab' if posicao else 'wb') as saida:
                feito = [posicao]

                def receber(bloco):
                    saida.write(bloco)
                    feito[0] += len(bloco)
                    ritmo(feito[0], total)
                ftp.retrbinary(f'RETR {caminho}', receber, blocksize=CHUNK, rest=posicao or None)
        if total and parcial.stat().st_size != total:
            raise DownloadError('Download incompleto; repita para retomar.')
        os.replace(parcial, destino)
        return {'tamanho_bytes': destino.stat().st_size, 'sha256': _sha256(destino)}
    except (ftplib.Error, OSError):
        raise DownloadError('Falha de rede no FTP; repita para retomar.') from None
    finally:
        try:
            ftp.close()
        except OSError:
            pass


# ------------------------------------------------------------------ Receita Federal (CNPJ aberto)

def descobrir_compartilhamento(sessao):
    """Descobre o compartilhamento público anônimo a partir da raiz oficial da Receita (nunca de outra configuração)."""
    url = RECEITA_RAIZ
    for _ in range(4):
        try:
            with sessao.get(url, timeout=(5, 15), allow_redirects=False, stream=True) as r:
                if r.status_code not in (301, 302, 303, 307, 308):
                    raise DownloadError('A raiz da Receita não informou um compartilhamento público.')
                alvo = urljoin(url, r.headers.get('Location', ''))
                p = urlsplit(alvo)
                if p.scheme != 'https' or p.netloc != 'arquivos.receitafederal.gov.br':
                    raise DownloadError('Redirecionamento da Receita saiu do domínio permitido.')
                m = re.fullmatch(r'/(?:index\.php/)?s/([A-Za-z0-9]+)', p.path)
                if m:
                    return m[1]
                url = alvo
        except requests.RequestException:
            raise DownloadError('Não foi possível descobrir o compartilhamento da Receita.') from None
    raise DownloadError('Excesso de redirecionamentos na Receita.')


def competencias_cnpj(sessao, share):
    """Edições AAAA-MM publicadas, da mais nova para a mais antiga."""
    try:
        with sessao.request('PROPFIND', RECEITA_DAV + '/', auth=(share, ''), timeout=(5, 15), allow_redirects=False,
                            headers={'Depth': '1'}, stream=True) as r:
            if r.status_code != 207:
                raise DownloadError(f'Listagem da Receita respondeu HTTP {r.status_code}.')
            conteudo = bytearray()
            for pedaco in r.iter_content(8192):
                conteudo.extend(pedaco)
                if len(conteudo) > 1024 * 1024:
                    raise DownloadError('Listagem da Receita excede 1 MiB.')
            if b'<!DOCTYPE' in conteudo.upper() or b'<!ENTITY' in conteudo.upper():
                raise DownloadError('Listagem da Receita com declaração XML não permitida.')
            nomes = [unquote(n.text or '').rstrip('/').split('/')[-1] for n in ElementTree.fromstring(conteudo).iter('{DAV:}href')]
            return sorted({n for n in nomes if re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', n)}, reverse=True)
    except requests.RequestException:
        raise DownloadError('Falha de rede ao listar a Receita.') from None
    except ElementTree.ParseError:
        raise DownloadError('Listagem da Receita não é XML válido.') from None


# Só o que o Invest POA usa: descrição das atividades, dos motivos de situação e das naturezas jurídicas, empresas (porte, natureza),
# estabelecimentos e Simples/MEI. O quadro de sócios e os cadastros de qualificação e país não são baixados.
ARQUIVOS_CNPJ = ['Cnaes', 'Motivos', 'Naturezas'] + [f'{t}{i}' for i in range(10) for t in ('Empresas', 'Estabelecimentos')] + ['Simples']


def baixar_cnpj(competencia=None, escrever=print):
    with nova_sessao() as sessao:
        share = descobrir_compartilhamento(sessao)
        disponiveis = competencias_cnpj(sessao, share)
        if not disponiveis:
            raise DownloadError('A Receita não listou nenhuma edição.')
        competencia = competencia or disponiveis[0]
        if competencia not in disponiveis:
            raise DownloadError(f'Edição {competencia} ausente da listagem oficial.')
        destino = pasta('cnpj', competencia)
        for nome in ARQUIVOS_CNPJ:
            caminho = destino / f'{nome}.zip'
            if caminho.is_file():
                escrever(f'{competencia}/{nome}.zip: já obtido.')
                continue
            meta = baixar_http(f'{RECEITA_DAV}/{competencia}/{nome}.zip', caminho, auth=(share, ''), sessao=sessao, validar_html=True)
            escrever(f'{competencia}/{nome}.zip: {meta["tamanho_bytes"]:,} bytes.')
    return competencia


def competencia_local():
    base = Path(settings.FONTES_DIR) / 'cnpj'
    nomes = sorted((p.name for p in base.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}', p.name)), reverse=True) if base.is_dir() else []
    return nomes[0] if nomes else None


# ------------------------------------------------------------------ DataPOA (CKAN)

def recurso_datapoa(pacote, sessao=None):
    """URL do recurso em zip/shapefile de um conjunto do DataPOA (CKAN package_show)."""
    proprio = sessao is None
    sessao = sessao or nova_sessao()
    try:
        r = _abrir(sessao, 'GET', f'{DATAPOA}/api/3/action/package_show', params={'id': pacote}, stream=False)
        with r:
            if r.status_code != 200:
                raise DownloadError(f'DataPOA respondeu HTTP {r.status_code} para {pacote}.')
            recursos = r.json()['result']['resources']
        for rec in recursos:
            if (rec.get('format') or '').lower() in ('zip', 'shp', 'shapefile') or rec.get('url', '').lower().endswith('.zip'):
                return rec['url']
        raise DownloadError(f'{pacote}: nenhum recurso zip/shapefile encontrado.')
    finally:
        if proprio:
            sessao.close()


# ------------------------------------------------------------------ IBGE, Censo 2022 (agregados por setor)

IBGE_CENSO = 'https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/'
# (nome, diretório, padrão do arquivo): o IBGE data os nomes (…_BR_AAAAMMDD.zip), então a versão mais recente é descoberta na listagem.
CENSO_ARQUIVOS = [
    ('basico', IBGE_CENSO + 'Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/', r'Agregados_por_setores_basico_BR(_\d{8})?\.zip'),
    ('demografia', IBGE_CENSO + 'Agregados_por_Setores_Censitarios/Agregados_por_Setor_csv/', r'Agregados_por_setores_demografia_BR(_\d{8})?\.zip'),
    ('renda', IBGE_CENSO + 'Agregados_por_Setores_Censitarios_Rendimento_do_Responsavel/', r'Agregados_por_setores_renda_responsavel_BR_\d{8}_csv\.zip'),
]


def listar_zips(url, sessao):
    with _abrir(sessao, 'GET', url, stream=False, timeout=(15, 120)) as r:
        if r.status_code != 200:
            raise DownloadError(f'O IBGE respondeu HTTP {r.status_code} ao listar {url}.')
        return [unquote(h) for h in re.findall(r'href="([^"?][^"]*\.zip)"', r.text) if 'http' not in h]


def baixar_censo(escrever=print, listar=False):
    """Baixa os três arquivos nacionais por setor (básico, demografia e renda do responsável); só Porto Alegre é lida depois."""
    with nova_sessao() as sessao:
        for nome, diretorio, padrao in CENSO_ARQUIVOS:
            achados = sorted(f for f in listar_zips(diretorio, sessao) if re.fullmatch(padrao, f))
            if not achados:
                raise DownloadError(f'Censo: arquivo {nome} não encontrado em {diretorio}.')
            arquivo = achados[-1]
            if listar:
                escrever(f'  {diretorio}{arquivo}')
                continue
            destino = pasta('censo') / arquivo
            if destino.is_file():
                escrever(f'  {arquivo}: já obtido.')
                continue
            meta = baixar_http(diretorio + arquivo, destino, sessao=sessao, validar_html=True)
            escrever(f'  {arquivo}: {meta["tamanho_bytes"]:,} bytes.')
