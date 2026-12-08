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
- **Panorama das empresas** (`site/panorama.html`): evolução de 2019 até a última edição do cadastro (empresas
  ativas, aberturas, saídas, natalidade e mortalidade), MEI e Simples, capital social, tabela bairro a bairro e mapas.
  Dá para escolher um ou mais bairros.
- **Emprego e renda** (`site/emprego.html`): vínculos formais da RAIS, perfil dos trabalhadores, remuneração,
  setores, bairros (estimados pelo CEP), movimento mensal do CAGED, relação entre empresas e empregos, e mapas.

Definições do mapa, todas descritivas:
- **Mesma atividade:** mesma subclasse da CNAE na atividade principal.
- **Parecidas:** outra subclasse do mesmo grupo da CNAE (mesmos três primeiros dígitos).

O sistema é um projeto Django (`config/`, app `observatorio/`). Os dados agregados ficam no banco e as páginas os leem
de `/dados/dados.js`, `/dados/territorial.js` e `/dados/emprego.js`, montados a partir das tabelas. Há também uma API JSON
somente leitura em `/api/` (bairros, bairro, ranking, comparar, atividades) e uma área de gestão própria em `/gestao/`.

## Fontes

- Cadastro Nacional da Pessoa Jurídica, dados abertos da Receita Federal (estabelecimentos, empresas e Simples/MEI).
- Censo 2022 do IBGE por setor censitário (pessoas por faixa de idade, domicílios ocupados e renda média do responsável pelo domicílio), rateado por área.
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
manage.py baixar_fontes cnpj malha cnefe eixos censo rais caged   # --listar mostra o que baixaria; nada baixa sozinho
manage.py carregar_malha                                    # limite e bairros (IBGE), recortados ao limite
manage.py carregar_enderecos                                # CNEFE e eixos de logradouros, base da geocodificação local
manage.py carregar_cnpj                                     # CNPJ da Receita, só Porto Alegre, em fluxo, sem nome/CNPJ/contato
manage.py geocodificar                                      # endereço → ponto → bairro (PostGIS), tudo local
manage.py agregar_empresas                                  # contagens por bairro: mapa e panorama
manage.py carregar_censo                                    # Censo 2022 por setor, rateado por área: população, renda, faixa de idade
manage.py carregar_rais                                     # RAIS: perfil, remuneração, vínculos por setor e por bairro (via CEP)
manage.py carregar_caged                                    # CAGED: admissões e desligamentos por mês e por setor
manage.py limpar_trabalho                                   # esvazia as tabelas de trabalho
```

Arquivos baixados ficam em `var/fontes/` (fora do Git). A estimativa da RAIS por bairro simplifica o método original: o rateio dos CEPs
ambíguos usa o CNPJ da edição mais recente carregada e só o nível de mesma atividade, e as médias por porte usam CNAE × tamanho. O CAGED só fica
completo com os arquivos `FOR` e `EXC` além do `MOV` (o `baixar_fontes caged` baixa os três).
