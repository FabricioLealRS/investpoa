"""Baixa as fontes públicas para `var/fontes/` (ou INVESTPOA_FONTES_DIR), com retomada de onde parou. NÃO roda sozinho: só quando chamado.

  cnpj    Receita Federal, CNPJ aberto, edição mais recente (~9 GB; servidor lento). Só Cnaes, Empresas, Estabelecimentos e Simples.
  malha   IBGE: limite municipal, bairros e setores do RS (~120 MB), extraídos em var/fontes/malha/.
  cnefe   IBGE: CNEFE de Porto Alegre (~17 MB).
  eixos   DataPOA: eixos de logradouros (shapefile, pequeno), extraídos em var/fontes/eixos/.
  censo   IBGE: Censo 2022, agregados por setor (básico, demografia e renda do responsável; nacionais, algumas centenas de MB).
  rais    MTE (FTP): RAIS do ano indicado, estabelecimentos e vínculos da região Sul (grande).
  caged   MTE (FTP): Novo CAGED, movimentações (MOV), declarações fora do prazo (FOR) e exclusões (EXC) dos últimos meses (~50 MB por arquivo).
  iss     Receita Municipal: agregados do painel público de Transparência Ativa de ISS.

Uso: baixar_fontes cnpj malha cnefe eixos censo rais caged iss [--competencia AAAA-MM] [--ano-rais 2025] [--meses-caged 24]
Com --listar mostra o que baixaria, sem baixar nada."""
import zipfile
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from observatorio.extracao import fontes, iss

FONTES = ['cnpj', 'malha', 'cnefe', 'eixos', 'censo', 'rais', 'caged', 'iss']
FTP = 'ftp://ftp.mtps.gov.br/pdet/microdados'


def extrair_seguro(zip_caminho, destino):
    """Extração sem caminhos absolutos nem '..' (arquivo baixado é dado não confiável)."""
    destino = Path(destino).resolve()
    with zipfile.ZipFile(zip_caminho) as z:
        for nome in z.namelist():
            alvo = (destino / nome).resolve()
            if destino not in alvo.parents and alvo != destino:
                raise CommandError(f'Caminho suspeito no zip: {nome}')
        z.extractall(destino)


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('fontes', nargs='+', choices=FONTES)
        p.add_argument('--competencia', help='CNPJ: AAAA-MM (padrão: a mais recente publicada).')
        p.add_argument('--ano-rais', type=int, default=2025)
        p.add_argument('--meses-caged', type=int, default=24, help='Quantos meses para trás, a partir do mês atual.')
        p.add_argument('--listar', action='store_true', help='Só mostra o que seria baixado.')

    def progresso(self, nome):
        ultimo = [0]

        def cb(feito, total):
            if feito - ultimo[0] >= 50_000_000 or (total and feito >= total):
                ultimo[0] = feito
                self.stdout.write(f'  {nome}: {feito / 1e6:,.0f} de {(total or 0) / 1e6:,.0f} MB')
                self.stdout.flush()
        return cb

    def handle(self, *a, **o):
        for fonte in o['fontes']:
            self.stdout.write(self.style.MIGRATE_HEADING(fonte))
            try:
                getattr(self, fonte)(o)
            except fontes.DownloadError as erro:
                raise CommandError(f'{fonte}: {erro}')

    def cnpj(self, o):
        if o['listar']:
            self.stdout.write('  Cnaes, Empresas0-9, Estabelecimentos0-9, Simples (zips) da edição ' + (o['competencia'] or 'mais recente'))
            return
        comp = fontes.baixar_cnpj(o['competencia'], self.stdout.write)
        self.stdout.write(self.style.SUCCESS(f'Edição {comp} baixada. Próximo: carregar_cnpj'))

    def zip_extraido(self, url, subpasta, nome, o):
        if o['listar']:
            self.stdout.write(f'  {url}')
            return
        zip_caminho = fontes.pasta() / subpasta / f'{nome}.zip'
        meta = fontes.baixar_http(url, zip_caminho, self.progresso(nome))
        extrair_seguro(zip_caminho, fontes.pasta(subpasta, nome))
        self.stdout.write(f'  {nome}: {meta["tamanho_bytes"]:,} bytes.')

    def malha(self, o):
        for nome, url in fontes.IBGE_MALHA.items():
            self.zip_extraido(url, 'malha', nome, o)

    def eixos(self, o):
        url = fontes.recurso_datapoa('eixos-de-logradouros') if not o['listar'] else 'DataPOA CKAN: eixos-de-logradouros'
        self.zip_extraido(url, 'eixos', 'eixos', o) if not o['listar'] else self.stdout.write(f'  {url}')

    def censo(self, o):
        fontes.baixar_censo(self.stdout.write, listar=o['listar'])

    def cnefe(self, o):
        if o['listar']:
            self.stdout.write(f'  {fontes.CNEFE_URL}')
            return
        meta = fontes.baixar_http(fontes.CNEFE_URL, fontes.pasta('cnefe') / '4314902_PORTO_ALEGRE.zip', self.progresso('CNEFE'))
        self.stdout.write(f'  CNEFE: {meta["tamanho_bytes"]:,} bytes.')

    def ftp(self, url, destino, o, opcional=False):
        if o['listar']:
            self.stdout.write(f'  {url}')
            return
        if destino.is_file():
            self.stdout.write(f'  {destino.name}: já obtido.')
            return
        try:
            meta = fontes.baixar_ftp(url, destino, self.progresso(destino.name))
        except fontes.DownloadError as erro:
            if opcional and 'não publicado' in str(erro):
                return  # mês ainda não publicado
            raise
        self.stdout.write(f'  {destino.name}: {meta["tamanho_bytes"]:,} bytes.')

    def rais(self, o):
        ano = o['ano_rais']
        for nome in ('RAIS_ESTAB_PUB', 'RAIS_VINC_PUB_SUL'):
            self.ftp(f'{FTP}/RAIS/{ano}/{nome}.7z', fontes.pasta('rais', str(ano)) / f'{nome}.7z', o)

    def caged(self, o):
        hoje = date.today()
        ano, mes = hoje.year, hoje.month
        meses = []
        for _ in range(o['meses_caged']):
            meses.append((ano, mes))
            ano, mes = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
        for ano, mes in sorted(meses):
            for tipo in ('MOV', 'FOR', 'EXC'):
                nome = f'CAGED{tipo}{ano}{mes:02d}.7z'
                self.ftp(f'{FTP}/NOVO%20CAGED/{ano}/{ano}{mes:02d}/{nome}', fontes.pasta('caged') / nome, o, opcional=True)

    def iss(self, o):
        if o['listar']:
            self.stdout.write(f'  {iss.PORTAL}')
            return
        competencia = iss.baixar(self.stdout.write)
        self.stdout.write(self.style.SUCCESS(f'ISS disponível até {competencia}. Próximo: carregar_iss'))
