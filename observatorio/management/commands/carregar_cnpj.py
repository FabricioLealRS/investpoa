"""Carrega o CNPJ aberto da Receita (edição mais recente em `var/fontes/cnpj/AAAA-MM/`), só Porto Alegre (UF RS, município 8801).

Método copiado de outra plataforma: os ZIPs nacionais são lidos em fluxo, sem descompactar em disco; o resto do país é descartado.
 1. descrições da CNAE (Cnaes.zip) e, quando baixadas, dos motivos de situação (Motivos.zip) e das naturezas jurídicas (Naturezas.zip);
 2. estabelecimentos de Porto Alegre: define as raízes de CNPJ do recorte;
 3. empresas dessas raízes (porte, natureza jurídica e capital social);
 4. Simples/MEI.
Privacidade (mais rígida que a da plataforma de origem do método): nome da empresa, nome fantasia, CNPJ, telefone, e-mail, complemento e bairro do arquivo NÃO são gravados.
A empresa vira uma chave embaralhada com sal aleatório desta carga, só para juntar estabelecimento, porte e Simples.
Recarregar substitui a edição. Uso: carregar_cnpj [--competencia AAAA-MM]"""
import hashlib
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from observatorio import models as m
from observatorio.extracao import fontes, leitura

UF, RECEITA = 'RS', '8801'
LOTE = 20000


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, p):
        p.add_argument('--competencia', help='AAAA-MM; padrão: a mais recente baixada.')

    def chave(self, basico):
        return hashlib.blake2b(self.sal + basico.encode(), digest_size=8).hexdigest()

    def arquivos(self, pasta, padrao):
        achados = sorted(pasta.glob(padrao))
        if not achados:
            raise CommandError(f'Nenhum arquivo {padrao} em {pasta}; rode baixar_fontes cnpj.')
        return achados

    @transaction.atomic
    def handle(self, *a, **o):
        competencia = o['competencia'] or fontes.competencia_local()
        if not competencia:
            raise CommandError('Nenhuma edição do CNPJ baixada em var/fontes/cnpj.')
        pasta = Path(settings.FONTES_DIR) / 'cnpj' / competencia
        self.sal = secrets.token_bytes(16)  # descartado ao fim do comando: ninguém recompõe o CNPJ a partir da chave
        self.stdout.write(f'Edição {competencia}; só Porto Alegre (UF {UF}, município {RECEITA}).')
        self.cnaes(pasta)
        self.tabelas(pasta)
        basicos = self.estabelecimentos(pasta, competencia)
        self.empresas(pasta, basicos)
        self.simples(pasta, basicos)

    def cnaes(self, pasta):
        for caminho in self.arquivos(pasta, 'Cnaes.zip'):
            descricoes = {}
            for linha in leitura.linhas_do_zip(caminho):
                c = leitura.campos(linha)
                descricoes[c[0].strip()] = leitura.texto(c[1])
            existentes = {x.codigo: x for x in m.Atividade.objects.all()}
            novas = [m.Atividade(codigo=k, descricao=v) for k, v in descricoes.items() if len(k) == 7 and k not in existentes]
            m.Atividade.objects.bulk_create(novas)
            self.stdout.write(f'  CNAE: {len(descricoes)} descrições, {len(novas)} atividades novas.')

    def tabelas(self, pasta):
        """Motivos e naturezas: só descrições, usadas para classificar saídas e para a página de metodologia."""
        dados = {}
        for nome, chave in (('Motivos.zip', 'motivos'), ('Naturezas.zip', 'naturezas')):
            caminho = pasta / nome
            if not caminho.is_file():
                self.stdout.write(self.style.WARNING(f'  {nome} ausente: rode baixar_fontes cnpj para ter as descrições.'))
                continue
            d = {}
            for linha in leitura.linhas_do_zip(caminho):
                c = leitura.campos(linha)
                if len(c) >= 2:
                    d[c[0].strip()] = leitura.texto(c[1])
            dados[chave] = d
            self.stdout.write(f'  {nome}: {len(d)} descrições.')
        m.ResumoCidade.objects.update_or_create(chave='cnpj_tabelas', defaults={'dados': dados})

    def estabelecimentos(self, pasta, competencia):
        m.EstabelecimentoTrabalho.objects.all().delete()
        alvo = f';"{UF}";"{RECEITA}";'.encode()
        basicos, lote, lidas = set(), [], 0
        for caminho in self.arquivos(pasta, 'Estabelecimentos*.zip'):
            antes = len(basicos)
            for linha in leitura.linhas_do_zip(caminho):
                lidas += 1
                if alvo not in linha:
                    continue
                c = leitura.campos(linha)
                if len(c) != 30:
                    raise CommandError(f'{caminho.name}: {len(c)} campos (esperado 30).')
                if c[19].strip() != UF or c[20].strip() != RECEITA:
                    continue
                basicos.add(c[0].strip())
                lote.append(m.EstabelecimentoTrabalho(
                    competencia=competencia, chave=self.chave(c[0].strip()), matriz=c[3].strip() != '2', situacao=c[5].strip(),
                    motivo_situacao=c[7].strip().zfill(2)[:2],
                    data_situacao=leitura.data_compacta(c[6]), data_inicio=leitura.data_compacta(c[10]), cnae=c[11].strip(),
                    tipo_logradouro=leitura.texto(c[13])[:40], logradouro=leitura.texto(c[14])[:300], numero=leitura.texto(c[15])[:20],
                    cep=''.join(ch for ch in c[18] if ch.isdigit())[:8]))
                if len(lote) >= LOTE:
                    m.EstabelecimentoTrabalho.objects.bulk_create(lote)
                    lote = []
            self.stdout.write(f'  {caminho.name}: +{len(basicos) - antes:,} raízes')
        m.EstabelecimentoTrabalho.objects.bulk_create(lote)
        self.stdout.write(f'  {m.EstabelecimentoTrabalho.objects.count():,} estabelecimentos em {len(basicos):,} empresas (de {lidas:,} linhas lidas).')
        return basicos

    def empresas(self, pasta, basicos):
        m.EmpresaTrabalho.objects.all().delete()
        lote = []
        for caminho in self.arquivos(pasta, 'Empresas*.zip'):
            for linha in leitura.linhas_do_zip(caminho):
                if leitura.basico_da_linha(linha) not in basicos:
                    continue
                c = leitura.campos(linha)
                if len(c) != 7:
                    raise CommandError(f'{caminho.name}: {len(c)} campos (esperado 7).')
                lote.append(m.EmpresaTrabalho(chave=self.chave(c[0].strip()), porte=c[5].strip(), natureza=c[2].strip()[:4],
                                              capital_social=leitura.decimal_br(c[4])))
                if len(lote) >= LOTE:
                    m.EmpresaTrabalho.objects.bulk_create(lote)
                    lote = []
        m.EmpresaTrabalho.objects.bulk_create(lote)
        self.stdout.write(f'  {m.EmpresaTrabalho.objects.count():,} empresas (porte, natureza e capital social; razão social não gravada).')

    def simples(self, pasta, basicos):
        m.SimplesTrabalho.objects.all().delete()
        lote = []
        for caminho in self.arquivos(pasta, 'Simples.zip'):
            for linha in leitura.linhas_do_zip(caminho):
                if leitura.basico_da_linha(linha) not in basicos:
                    continue
                c = leitura.campos(linha)
                lote.append(m.SimplesTrabalho(
                    chave=self.chave(c[0].strip()), opcao_simples=c[1].strip(), data_opcao_simples=leitura.data_compacta(c[2]),
                    data_exclusao_simples=leitura.data_compacta(c[3]), opcao_mei=c[4].strip(), data_opcao_mei=leitura.data_compacta(c[5]),
                    data_exclusao_mei=leitura.data_compacta(c[6])))
                if len(lote) >= LOTE:
                    m.SimplesTrabalho.objects.bulk_create(lote)
                    lote = []
        m.SimplesTrabalho.objects.bulk_create(lote)
        self.stdout.write(f'  {m.SimplesTrabalho.objects.count():,} registros do Simples/MEI.')
