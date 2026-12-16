# Invest POA (Observatório Econômico)

Um mapa de Porto Alegre para quem tem ou quer abrir uma empresa.

## Páginas

- **Início** (`site/index.html`): apresenta o projeto, uma iniciativa do Fundo Amanhã em parceria com a Prefeitura de Porto Alegre, e leva às demais páginas.
- **Mapa** (`site/mapa.html`): a pessoa informa a atividade (CNAE), clica num **bairro** e vê moradores,
  domicílios, renda média do responsável, faixa de 20 a 59 anos, empresas ativas, empresas por mil moradores,
  aberturas em 12 meses, idade média, porte, setores e atividades mais comuns, e com a atividade informada o número
  de empresas com a mesma atividade e de parecidas no bairro. Dá para **comparar 2 bairros** (A e B) lado a lado,
  com a média da cidade, e colorir os bairros por um indicador. O que não é Porto Alegre fica coberto.
  Não há visão por local exato nem por raio: o menor nível é o bairro.
- **Panorama das empresas** (`panorama`): evolução de 2019 até a última edição do cadastro (empresas ativas, aberturas,
  saídas separadas por motivo), tipos de negócio (MEI fora e dentro das atividades típicas de serviço a
  empresas, separados por estimativa pela CNAE, Simples e demais),
  sobrevivência por coorte e setor, tabela bairro a bairro e mapas. Dá para escolher um ou mais bairros.
- **Emprego e renda** (`emprego`): vínculos formais da RAIS, perfil dos trabalhadores, remuneração com e sem a administração
  pública, setores, bairros (estimados pelo CEP), polos de emprego (empregos por 100 moradores), movimento mensal do CAGED e
  relação entre empresas e empregos.
- **Setores** (`setores`): retrato de cada grupo da CNAE (3 primeiros dígitos) na cidade: empresas ativas, crescimento médio
  em 5 anos, aberturas e encerramentos por ano, sobrevivência em 1, 2, 3 e 5 anos (abriu como MEI ou não), parte de MEI, empregos
  formais e empregadores (RAIS), remuneração mediana, saldo e salário mediano de admissão em 12 meses (CAGED) e os bairros onde o
  setor está. Uma tabela compara todos os setores. Só descreve: não indica onde abrir nem dá nota a setores ou lugares.
- **Bairros** (`bairros`): retrato público de cada bairro comparado com a cidade: moradores, densidade, renda, idade,
  empregos formais por morador (movimento de pessoas durante o dia), endereços de comércio, ensino e saúde (CNEFE), empresas
  ativas e aberturas, do que vive o bairro (só por seção da CNAE) e um mapa para comparar bairros. Descreve o bairro inteiro:
  sem ruas, endereços ou raios, e sem ranking de onde abrir um negócio. O link `bairros#<código>` abre um bairro direto.
- **Conjuntura** (`conjuntura`): saldo de empregos em 12 meses, aberturas e encerramentos de empresas por mês, MEI que
  cresceram e uma leitura automática do momento.
- **Metodologia** (`metodologia`): o que cada número mede e não mede, a lista de atividades do "MEI em atividades típicas de
  serviço a empresas" e as datas de cada fonte.

Leitura econômica do cadastro (detalhes em `observatorio/extracao/classificacao.py` e na página de Metodologia):
- **Empresa:** natureza jurídica empresarial (2xxx), sem holdings. Condomínios, entidades e órgãos públicos são "outros CNPJs".
- **MEI e Simples em cada data:** pelas datas de opção e exclusão, não pela situação atual.
- **Saídas:** encerramento declarado, reorganização e saída administrativa (de ofício, inapta, suspensa), pelo motivo da Receita.

Definições do mapa, todas descritivas:
- **Mesma atividade:** mesma subclasse da CNAE na atividade principal.
- **Parecidas:** outra subclasse do mesmo grupo da CNAE (mesmos três primeiros dígitos).

O sistema é um projeto Django (`config/`, app `observatorio/`). Os dados agregados ficam no banco e as páginas os leem
de `/dados/dados.js`, `/dados/territorial.js`, `/dados/emprego.js` e `/dados/setores.js`, montados a partir das tabelas.
Os nomes dos grupos da CNAE ficam em `observatorio/extracao/cnae_grupos.json` (tabela oficial do IBGE). Há também uma API JSON
somente leitura em `/api/` (bairros, bairro, ranking, comparar, atividades) e uma área de gestão própria em `/gestao/`.

## Fontes

- Cadastro Nacional da Pessoa Jurídica, dados abertos da Receita Federal (estabelecimentos, empresas e Simples/MEI).
- Censo 2022 do IBGE por setor censitário (pessoas por faixa de idade, domicílios ocupados e renda média do responsável pelo domicílio), somado pelo código de bairro do IBGE.
- RAIS 2025 e CAGED, do Ministério do Trabalho e Emprego.
- Malha oficial de bairros de Porto Alegre.

Os arquivos de dados não têm CNPJ, nome, endereço, contato nem posição de empresa: só contagens por bairro,
por atividade e por ano, e totais da cidade.

## Como rodar

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # ajuste DJANGO_SECRET_KEY e, em produção, DATABASE_URL (PostgreSQL)
.venv/bin/python manage.py migrate
.venv/bin/python manage.py carregar_dados     # lê extracao/saida/*.js
.venv/bin/python manage.py createsuperuser    # acesso à gestão (/gestao/)
.venv/bin/python manage.py runserver
```

## Dados e extração

Os dados do site são agregados por bairro e ficam no banco (PostgreSQL com PostGIS). A carga inicial veio de uma cópia única, em
`extracao/saida/*.js` (`manage.py carregar_dados`). O Invest POA não se conecta a nenhum banco de outro sistema: os extratores
foram copiados de outra plataforma (só o código) e leem as fontes públicas direto.

Fluxo, cada passo é um comando (`observatorio/management/commands/`, código em `observatorio/extracao/`):

```bash
manage.py baixar_fontes cnpj malha cnefe eixos censo rais caged iss   # --listar mostra o que baixaria
manage.py carregar_malha                                    # limite e bairros (IBGE), recortados ao limite
manage.py carregar_enderecos                                # CNEFE e eixos de logradouros, base da geocodificação local
manage.py carregar_cnpj                                     # CNPJ da Receita, só Porto Alegre, em fluxo, sem nome/CNPJ/contato
manage.py geocodificar                                      # endereço → ponto → bairro (PostGIS), tudo local
manage.py agregar_empresas                                  # contagens por bairro: mapa e panorama; porte e capital social por setor
manage.py comparar_aberturas                                # aberturas de estabelecimentos por mês em Porto Alegre, RS e Brasil (arquivos nacionais do CNPJ)
manage.py carregar_censo                                    # Censo 2022 por setor, somado pelo código de bairro: população, renda, faixa de idade
manage.py carregar_potencial                                # página Bairros: faixas de idade e renda somada (Censo) e endereços por tipo (CNEFE), por bairro
manage.py carregar_rais                                     # RAIS: perfil, remuneração, massa salarial, vínculos por setor e por bairro (via CEP); vínculos CLT de POA, RS e Brasil
manage.py carregar_caged                                    # CAGED: admissões e desligamentos por mês, setor e ocupação (CBO); salário de admissão; saldo do RS e do Brasil
manage.py carregar_iss                                      # ISS: séries anual e mensal, subitens por mês e totais por bairro e tipo de recolhimento
manage.py carregar_cbo --baixar                                # nomes das ocupações (CBO 2002, dicionário do MTE no layout do Novo CAGED); sem --baixar usa var/fontes/cbo
manage.py exportar_dados                                    # grava extracao/saida/*.js a partir do banco (cópia do que o site mostra)
manage.py limpar_trabalho                                   # esvazia as tabelas de trabalho
```

Arquivos baixados ficam em `var/fontes/` (fora do Git). A estimativa da RAIS por bairro simplifica o método original: o rateio dos CEPs
ambíguos usa o CNPJ da edição mais recente carregada e só o nível de mesma atividade, e as médias por porte usam CNAE × tamanho. O CAGED só fica
completo com os arquivos `FOR` e `EXC` além do `MOV` (o `baixar_fontes caged` baixa os três).
O ISS vem do painel público da Receita Municipal. A carga guarda valores em centavos no resumo `iss` do banco.
Os valores são nominais e excluem a arrecadação em dívida ativa.

### Atualização mensal do CAGED

Com os arquivos do mês já em `var/fontes/caged/`, um comando relê o CAGED e regrava os arquivos de dados do site:

```bash
manage.py atualizar_caged                 # carregar_caged + exportar_dados; não baixa nada
manage.py atualizar_caged --baixar        # baixa antes os meses que faltam (baixar_fontes caged) e depois atualiza
```

`--meses-caged N` (com `--baixar`) escolhe quantos meses para trás baixar; `--sem-exportar` não regrava `extracao/saida/*.js`.

## Gestão

`/<INVESTPOA_GESTAO_URL>`: visão geral, uso do site (visitas, páginas, bairros, atividades e setores mais consultados; só contadores por dia, sem IP nem cookies de rastreio),
uso da IA Rê, usuários, boletim e atualização dos dados. As fontes (CAGED, CNPJ, RAIS, ISS) são atualizadas sozinhas por Celery (verificação diária às 5h; Redis local);
a gestão mostra o andamento e tem o botão "Atualizar agora". O gestor entra com o e-mail e pode trocá-lo em "Minha conta", com um código enviado ao e-mail antigo.

## Domínios

- Principal: **https://investpoa.com.br** (use em `INVESTPOA_URL_PUBLICA` e `DJANGO_CSRF_TRUSTED_ORIGINS`).
- `investpoa.com` (e `www`) só redireciona (301) para o `.br`, no Nginx:

```nginx
server {
    listen 80; listen 443 ssl;
    server_name investpoa.com www.investpoa.com www.investpoa.com.br;
    # ssl_certificate ... (cobrir todos os nomes)
    return 301 https://investpoa.com.br$request_uri;
}
```

## IA Rê, a assistente

A IA Rê é um círculo no canto das páginas (menos o telão) com a mensagem "Pergunte à IA Rê"; ao clicar, abre um cartão azul escuro que ocupa a nona parte inferior direita da tela (grade 3x3). Tem três camadas (`observatorio/roteador.py`):

1. **Consulta aos indicadores**: aberta a todos, sem IA e sem custo.
2. **Explicações**: modelo aberto (`INVESTPOA_MODELO_ABERTO_URL`), só com login.
3. **Análises e planejamento**: Claude (`ANTHROPIC_API_KEY`), só com login e com cota diária.

Sem login, o que a camada 1 não resolve recebe o convite para entrar (`/entrar`). As contas são criadas na gestão (seção "Usuários da IA Rê") e não têm acesso à gestão.
