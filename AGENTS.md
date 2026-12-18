# Invest POA

Mapa de Porto Alegre para quem tem ou quer abrir uma empresa (Fundo Amanhã + Prefeitura de Porto Alegre). Django 5, PostgreSQL em produção (SQLite só em desenvolvimento), gunicorn atrás do Nginx.

## Estrutura
- `config/`: settings (tudo por `.env`), urls. Sem Django admin: a gestão é própria, em `observatorio/views_gestao.py` (prefixo `INVESTPOA_GESTAO_URL`, só `is_staff`). Usuário de gestão: `manage.py createsuperuser`.
- `observatorio/`: modelos agregados, `carga.py` (lê os .js e grava no banco), `payloads.py` (reconstrói `window.DADOS/TERRITORIAL/EMPREGO` do banco), views públicas e API JSON em `/api/`.
- `templates/observatorio/` e `static/`: o front-end original. Os dados chegam por `/dados/<arquivo>.js`, gerado do banco.
- `extracao/saida/*.js`: cópia única dos dados agregados (carga inicial: `manage.py carregar_dados` ou upload na gestão).
- `observatorio/extracao/` e os comandos `baixar_fontes`, `carregar_malha`, `carregar_enderecos`, `carregar_cnpj`, `geocodificar`, `agregar_empresas`, `limpar_trabalho`: extratores copiados (só o código) de outra plataforma; leem fontes públicas, nunca o banco dela. Downloads só quando o usuário pedir. Geocodificação só local (sem serviços externos).

## Regras
- **Atenção permanente:** o Invest POA é independente de qualquer outra plataforma: propósito e banco próprios. Os dados foram copiados uma única vez e nunca mais. Sem conexão com banco, API ou arquivos de outra plataforma, em nenhum ambiente. Se precisar de extrator, copiar o código de lá e adaptar; nada de ligação.
- **Nunca citar o nome de outra plataforma** no código, nos comentários, nos textos, na documentação nem nas mensagens de commit: escrever só "outra plataforma" ou "outras plataformas". Antes de cada commit, conferir com `grep -rni` nos nomes das plataformas conhecidas.
- Commit e push direto na `main`; deploy só quando o usuário pedir; backup só com "sim" claro.
- Só Porto Alegre. Só dados agregados: nunca CNPJ, nome, endereço ou posição de empresa.
- Dado ausente é NULL / "sem informação", nunca zero.
- Definições do mapa são descritivas: mesma atividade = mesma subclasse CNAE; parecidas = mesmo grupo (3 primeiros dígitos).
- Não rodar nem escrever testes sem autorização.
