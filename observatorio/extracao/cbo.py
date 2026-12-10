"""Nomes das ocupações da CBO 2002, do dicionário que o MTE publica junto do layout do Novo CAGED (aba `cbo2002ocupação`).

O CAGED traz só o código da ocupação; este módulo traz o nome. Fonte pública e oficial, FTP do MTE, endereço fixo abaixo.
A planilha vem sem acentos em parte dos nomes ("Escritorio", "Tecnico"): `nome_limpo` restaura os acentos das palavras mais comuns
da CBO (lista curada em ACENTOS) e tira anotações como "(Desativado em 2010)". Palavra fora da lista fica como veio."""
import ftplib
import re
import zipfile
from xml.etree import ElementTree

FTP_HOST = 'ftp.mtps.gov.br'
FTP_ARQUIVO = '/pdet/microdados/NOVO CAGED/Layout Não-identificado Novo Caged Movimentação.xlsx'
NOME_LOCAL = 'layout-novo-caged.xlsx'
ABA = 'cbo2002ocupação'
M = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

# Só palavras sem acento que, na CBO, levam acento. Minúsculas; a capitalização original é preservada.
ACENTOS = {w.split('=')[0]: w.split('=')[1] for w in '''
acougueiro=açougueiro administracao=administração agencia=agência agricola=agrícola agropecuaria=agropecuária alimentacao=alimentação
analise=análise aquicola=aquícola area=área areas=áreas armazem=armazém armazens=armazéns artistica=artística artistico=artístico
assistencia=assistência atencao=atenção auxiliares=auxiliares avicola=avícola bancaria=bancária bancario=bancário basica=básica
basico=básico biblioteca=biblioteca bioquimica=bioquímica calcados=calçados caminhao=caminhão caminhoes=caminhões cartorio=cartório
ceramica=cerâmica comercio=comércio comunicacao=comunicação conducao=condução conservacao=conservação construcao=construção
consultorio=consultório contabil=contábil contabeis=contábeis cozinha=cozinha cuidados=cuidados dentario=dentário dentista=dentista
domestico=doméstico domesticos=domésticos economica=econômica economico=econômico edificacao=edificação edificacoes=edificações
edificio=edifício edificios=edifícios educacao=educação eletrico=elétrico eletrica=elétrica eletronica=eletrônica eletronico=eletrônico
eletronicos=eletrônicos energia=energia equipamento=equipamento escritorio=escritório especializacao=especialização exercito=exército
farmacia=farmácia fiscalizacao=fiscalização fisica=física fisico=físico floresta=floresta formacao=formação funcao=função
furgao=furgão garcom=garçom gestao=gestão grafica=gráfica grafico=gráfico higienizacao=higienização hospedagem=hospedagem
hospitalar=hospitalar hotelaria=hotelaria idosos=idosos industria=indústria industrial=industrial informacao=informação
informacoes=informações informatica=informática infraestrutura=infraestrutura instalacao=instalação instalacoes=instalações
instrucao=instrução inspecao=inspeção juridica=jurídica juridico=jurídico laboratorio=laboratório lavanderia=lavanderia
legislacao=legislação logistica=logística mao=mão maquina=máquina maquinas=máquinas marinha=marinha mecanica=mecânica mecanico=mecânico
medica=médica medico=médico medio=médio medios=médios metalurgica=metalúrgica metalurgico=metalúrgico mineracao=mineração
movimentacao=movimentação nivel=nível negocios=negócios nutricao=nutrição obra=obra odontologica=odontológica operacao=operação
operacoes=operações organizacao=organização papel=papel pecuaria=pecuária pedagogica=pedagógica pedagogico=pedagógico
planejamento=planejamento policia=polícia politica=política portaria=portaria preparacao=preparação previdencia=previdência
producao=produção profissional=profissional programacao=programação projecao=projeção publica=pública publicas=públicas publico=público
publicos=públicos quimica=química quimico=químico reciclagem=reciclagem reparacao=reparação repositor=repositor restauracao=restauração
saude=saúde secretaria=secretaria seguranca=segurança servico=serviço servicos=serviços silvicultura=silvicultura sistema=sistema
sociais=sociais suporte=suporte tecnica=técnica tecnico=técnico tecnicos=técnicos tecnologia=tecnologia telecomunicacoes=telecomunicações
terapia=terapia tradicao=tradição transito=trânsito transporte=transporte triagem=triagem usuario=usuário usuarios=usuários
varejista=varejista veiculo=veículo veiculos=veículos vendas=vendas vigilancia=vigilância
'''.split()}


def nome_limpo(texto):
    """Nome de exibição: sem anotação de desativação, sem espaço duplicado, com acento nas palavras conhecidas."""
    t = re.sub(r'\s*\(Desativad[oa][^)]*\)', '', texto or '')
    t = re.sub(r'\s+', ' ', t).strip()

    def acento(m):
        w = m.group(0)
        novo = ACENTOS.get(w.lower())
        if not novo:
            return w
        return novo.capitalize() if w[0].isupper() else novo
    return re.sub(r'[A-Za-z]+', acento, t)


def baixar(destino):
    """Baixa o layout do Novo CAGED (uns 300 KB) do FTP do MTE. Só é chamado quando alguém pede (carregar_cbo --baixar)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    ftp = ftplib.FTP(timeout=60, encoding='latin-1')
    try:
        ftp.connect(FTP_HOST, 21)
        ftp.login()
        ftp.voidcmd('TYPE I')
        parcial = destino.with_suffix('.part')
        with open(parcial, 'wb') as f:
            ftp.retrbinary('RETR ' + FTP_ARQUIVO, f.write)
        parcial.replace(destino)
    finally:
        try:
            ftp.quit()
        except Exception:
            pass
    return destino


def ler(caminho):
    """{código de 6 dígitos: nome} lido da aba da CBO. Levanta ValueError se o arquivo não tiver o formato esperado."""
    with zipfile.ZipFile(caminho) as z:
        ns = {'m': M[1:-1], 'r': R[1:-1]}
        livro = ElementTree.fromstring(z.read('xl/workbook.xml'))
        rels = {r.get('Id'): r.get('Target') for r in ElementTree.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        alvo = next((rels[s.get(R + 'id')] for s in livro.find('m:sheets', ns) if s.get('name') == ABA), None)
        if not alvo:
            raise ValueError(f'Aba "{ABA}" não encontrada: o layout do MTE mudou.')
        textos = [''.join(t.text or '' for t in si.iter(M + 't')) for si in ElementTree.fromstring(z.read('xl/sharedStrings.xml')).iter(M + 'si')]
        nomes = {}
        for linha in ElementTree.fromstring(z.read('xl/' + alvo.replace('/xl/', '').lstrip('/'))).iter(M + 'row'):
            v = [textos[int(c.find(M + 'v').text)] if c.get('t') == 's' else c.find(M + 'v').text
                 for c in linha.findall(M + 'c') if c.find(M + 'v') is not None]
            if len(v) >= 2 and v[0].strip().isdigit():
                nomes[v[0].strip().zfill(6)] = nome_limpo(v[1])
    if len(nomes) < 2000:
        raise ValueError(f'Só {len(nomes)} ocupações lidas (esperado mais de 2000): o formato mudou.')
    return nomes
