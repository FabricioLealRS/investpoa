# Invest POA: planejamento para virar um sistema

Origem: o site estático "Observatório Econômico" que vivia em outra plataforma. Foi movido sem alterações para esta pasta.
Este documento serve de ponto de partida para montar o sistema em outra sessão.

## 1. O que existe hoje (o que veio da pasta antiga)

| Parte | Onde | O que faz |
|---|---|---|
| Site estático | `site/` | 4 páginas (Início, Mapa, Panorama das empresas, Emprego e renda), HTML + JS puro + Leaflet + Chart.js (`site/vendor/`) |
| Dados | `site/dados/*.js` | `dados.js` (mapa e bordas dos bairros, ~600 KB), `territorial.js` (panorama), `emprego.js`. Só contagens agregadas por bairro, atividade e ano |
| Extração | `extracao/gerar_*.py` | 3 scripts que leem um PostgreSQL/PostGIS externo (variável `OBSERVATORIO_FONTE_DB`) e gravam os `.js` acima |
| Marca | `site/imagens/`, `site/marca.png` | logos do Fundo Amanhã e da Prefeitura de Porto Alegre |
| Efeitos | `site/efeitos*.js`, `inicio.js`, `painel.js` | animações do cabeçalho, indicadores e mapa; fundo azul ou imagem, guardado em `localStorage` (`investpoa-fundo`) |

Pontos de atenção do código atual:
- Os dados são arquivos JS carregados no navegador. Não há API, servidor, banco nem login.
- O nome interno ainda é "observatório" (variável `OBSERVATORIO_FONTE_DB`, comentários). O nome do produto é **Invest POA**.
- Regra de privacidade já respeitada: nenhum CNPJ, nome, endereço, contato ou posição de empresa sai da extração. Só contagens. Manter isso.

## 2. Fontes de dados

- CNPJ aberto da Receita Federal (estabelecimentos, empresas, Simples/MEI), em edições.
- Censo 2022 do IBGE por setor censitário (pessoas, domicílios, renda do responsável), rateado por área.
- RAIS 2025 e CAGED (MTE).
- Malha oficial de bairros de Porto Alegre.
- Recorte territorial: somente Porto Alegre (IBGE `4314902`, Receita `8801`).

Os dados foram **copiados uma única vez** de outra plataforma (que tem outro propósito) e nunca mais. O Invest POA tem banco próprio (`investpoa_db`) e não faz conexão com banco de outro sistema. Se precisar de extrator, copiar o código de lá para cá.

## 3. Arquitetura proposta (igual aos outros sistemas)

Seguir o padrão técnico das outras plataformas: Django 5, PostgreSQL, gunicorn atrás do Nginx, deploy pela chave `vps-deploy`.

- **Projeto Django** `config/` + uma app `observatorio` (ou `investpoa`), sem criar apps demais.
- **Banco** `investpoa_db` (PostgreSQL local 18, porta 5432). Modelos sugeridos, todos agregados:
  - `Bairro` (código, nome, geometria simplificada em GeoJSON, população, domicílios, renda média)
  - `Atividade` (CNAE subclasse, grupo, divisão, seção)
  - `EmpresasBairroAtividade` (bairro, atividade, ano/edição, porte, ativas, aberturas, saídas)
  - `EmpregoBairro` (bairro, ano, vínculos, remuneração, setor) e `MovimentoCaged` (mês, saldo)
  - `EdicaoDados` (fonte, data de referência, data da carga) para mostrar "dados de…" nas páginas
- **API** JSON somente leitura (Django views, sem DRF no início): bairros, indicadores por bairro, ranking, comparação A x B, por atividade. Substitui os `dados.js` gigantes e permite filtros no servidor.
- **Front-end**: manter o visual e os JS atuais, trocando a leitura de `site/dados/*.js` por chamadas à API. Mover `site/` para `static/` e `templates/` (HTML com `{% extends %}`).
- **Carga**: comando `manage.py carregar_dados` que adapta os `extracao/gerar_*.py` (hoje geram JS) para gravar nas tabelas.
- **Contas**: o site é público. Login só para gestão (admin Django com prefixo secreto, como em outra plataforma). Avaliar depois se haverá área de empreendedor (salvar buscas, comparações).
- **Cache**: respostas agregadas mudam só a cada carga; usar cache em memória ou Redis (opcional) e invalidar na carga.
- **Arquivos**: não há upload. Logos ficam em estático. Se um dia houver documentos, seguir a regra de proxy protegido de outra plataforma.

## 4. "Conexões" a decidir

| Item | Proposta | Status |
|---|---|---|
| Banco do sistema | `investpoa_db` no PostgreSQL local; usuário próprio, não `postgres` | a criar |
| Banco fonte | não existe: cópia única já feita | decidido |
| Redis/Celery | só se a carga ficar agendada; no início, comando manual | opcional |
| E-mail | só se houver contato/cadastro; seguir o padrão único de e-mail das outras plataformas | opcional |
| Domínio e VPS | mesmo VPS dos outros sistemas; precisa de entrada nova na chave `vps-deploy` (hoje aceita as outras plataformas), unit systemd, Nginx e backup | a criar |
| Git | repositório novo `FabricioLealRS/investpoa`, commit e push direto na `main` | a criar |

## 5. Etapas sugeridas

1. Criar o projeto Django (`config/`, `manage.py`, `requirements.txt`, `.env.example`, `.gitignore`) e o banco `investpoa_db`.
2. Modelos e migrations; comando de carga a partir dos `extracao/gerar_*.py`.
3. Rotas das 4 páginas servindo os HTML atuais como templates, ainda com os dados em JS (site idêntico ao de hoje, já dentro do Django).
4. API JSON e troca gradual dos `dados.js` por chamadas; remover os arquivos grandes de `site/dados/`.
5. Nome e textos: trocar "observatório" por Invest POA em variáveis e comentários.
6. Deploy: `deploy/` com `DEPLOY_E_BACKUP.md`, script, systemd, Nginx e sudoers, copiando o modelo de outra plataforma; registrar o sistema na chave `vps-deploy`.
7. Só depois: contas de empreendedor, salvar buscas, novas fontes, atualização automática dos dados.

## 6. Regras a levar para o `CLAUDE.md` do novo projeto

- Commit e push direto na `main`; deploy só quando o usuário pedir; backup só com "sim" claro.
- Só Porto Alegre. Só dados agregados: nunca CNPJ, nome, endereço ou posição de empresa.
- Dado ausente é "sem informação", nunca zero.
- Toda definição do mapa é descritiva (mesma atividade = mesma subclasse CNAE; parecidas = mesmo grupo, 3 primeiros dígitos).
- Não rodar nem escrever testes sem autorização (regra atual do usuário nos outros projetos; confirmar se vale aqui).

## 7. Pendências em aberto

- Nome do pacote Django e do domínio.
- O Invest POA terá algum login de público ou é 100% aberto?
- Fundo Amanhã e Prefeitura: confirmar uso das marcas no sistema público.
