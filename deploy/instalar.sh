#!/bin/bash
# =============================================================================
# Instalacao do Invest POA no VPS (Ubuntu 24.04), pelo git. Rode como root. Este arquivo e o unico
# que precisa ser enviado antes (scp); o resto vem do clone.
#
#   bash instalar.sh [opcoes]        (rode duas vezes: a 1a para na chave de deploy do GitHub)
#
# Opcoes:
#   --dominio NOME        dominio principal (padrao: investpoa.com.br)
#   --certificado EMAIL   emite o certificado Let's Encrypt e ativa o nginx definitivo
#   --sem-com             o certificado cobre so o dominio e o www (nao inclui o .com de redirecionamento)
#   --env ARQUIVO         usa este .env (valores vazios sao completados); padrao: deploy/env.producao.exemplo
#   --sem-dados           nao carrega extracao/saida/*.js no banco
#   --ajuda
#
# Repetivel: nao recria banco, nao troca .env, nao reescreve o que ja existe. Cria SO o que e do Invest POA
# (usuario, banco, servico, vhost); nao mexe nos outros sistemas. Nao baixa fontes publicas nem faz backup.
# =============================================================================
set -euo pipefail

DOMINIO=investpoa.com.br; EMAIL_CERT=""; DADOS=1; COM=1; ENV_ARQ=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dominio) DOMINIO=$2; shift ;;
    --certificado) EMAIL_CERT=$2; shift ;;
    --sem-com) COM=0 ;;
    --env) ENV_ARQ=$2; shift ;;
    --sem-dados) DADOS=0 ;;
    -h|--help|--ajuda) sed -n '2,/^# ====*$/p' "$0" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
    *) echo "Opcao desconhecida: $1" >&2; exit 2 ;;
  esac; shift
done

V='\033[0;32m'; A='\033[1;33m'; R='\033[0;31m'; N='\033[0m'
step() { echo -e "${A}→ $*${N}"; }; ok() { echo -e "${V}✓ $*${N}"; }; warn() { echo -e "${A}! $*${N}"; }
die() { echo -e "${R}✗ $*${N}" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "Rode como root."
[ -z "$ENV_ARQ" ] || [ -f "$ENV_ARQ" ] || die "Arquivo $ENV_ARQ nao existe."

USUARIO=investpoa; HOME_APP=/home/investpoa; APP=$HOME_APP/investpoa; VENV=$APP/venv
DB=investpoa_db; DBUSER=investpoa; REPO=git@github-investpoa:FabricioLealRS/investpoa.git
as_app() { runuser -u "$USUARIO" -- env HOME="$HOME_APP" "$@"; }
manage() { as_app "$VENV/bin/python" manage.py "$@"; }

# ---------- 1. Pacotes, usuario e chave de deploy do GitHub ----------
step "Pacotes do sistema (git, python, nginx, certbot, GDAL/GEOS, PostgreSQL + PostGIS)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq git python3-venv python3-dev build-essential rsync curl nginx certbot \
  gdal-bin libgdal-dev libgeos-dev libproj-dev postgresql postgresql-contrib redis-server >/dev/null
PGV=$(pg_lsclusters -h | awk 'NR==1{print $1}'); [ -n "$PGV" ] || die "Nenhum cluster PostgreSQL encontrado."
apt-get install -y -qq "postgresql-$PGV-postgis-3" >/dev/null
systemctl enable --now postgresql redis-server >/dev/null 2>&1 || true
ok "Pacotes instalados (PostgreSQL $PGV)"

id "$USUARIO" >/dev/null 2>&1 || adduser --system --group --home "$HOME_APP" --shell /bin/bash "$USUARIO"
chmod 751 "$HOME_APP"
K=$HOME_APP/.ssh/investpoa_deploy
if [ ! -f "$K" ]; then
  runuser -u "$USUARIO" -- bash -c 'mkdir -p ~/.ssh && chmod 700 ~/.ssh && ssh-keygen -t ed25519 -N "" -C investpoa-deploy -f ~/.ssh/investpoa_deploy >/dev/null
    printf "Host github-investpoa\n  HostName github.com\n  User git\n  IdentityFile ~/.ssh/investpoa_deploy\n  IdentitiesOnly yes\n" > ~/.ssh/config
    chmod 600 ~/.ssh/config; ssh-keyscan github.com >> ~/.ssh/known_hosts 2>/dev/null'
fi
# ssh -T sai com codigo 1 mesmo autenticando: guarda a saida antes de testar.
SSH_OUT=$(runuser -u "$USUARIO" -- ssh -T github-investpoa 2>&1 || true)
if ! echo "$SSH_OUT" | grep -q "successfully authenticated"; then
  echo "Resposta do GitHub: $SSH_OUT"; echo
  echo "Cadastre esta chave em GitHub > FabricioLealRS/investpoa > Settings > Deploy keys (SEM write access) e rode este script de novo:"
  cat "$K.pub"; exit 0
fi
ok "Chave de deploy autenticada no GitHub"

# ---------- 2. Codigo ----------
[ -d "$APP/.git" ] || runuser -u "$USUARIO" -- git clone "$REPO" "$APP"
chmod 751 "$APP"
as_app git -C "$APP" pull -q --ff-only origin main || true
mkdir -p "$APP/var/logs" "$APP/var/fontes"; chown -R "$USUARIO:$USUARIO" "$APP/var"
AQUI=$APP/deploy
ok "Codigo em $APP ($(as_app git -C "$APP" log -1 --format='%h - %s'))"

# ---------- 3. .env ----------
step "Arquivo .env..."
SENHA_DB=""
# Completa o que estiver ausente ou vazio, sem sobrescrever o que ja tem valor.
garantir() { grep -qE "^$1=.+" "$APP/.env" || { sed -i "/^$1=/d" "$APP/.env"; echo "$1=$2" >> "$APP/.env"; }; }
if [ -f "$APP/.env" ]; then
  ok ".env ja existe: mantido (nao foi alterado)"
else
  install -m 600 -o "$USUARIO" -g "$USUARIO" "${ENV_ARQ:-$AQUI/env.producao.exemplo}" "$APP/.env"
  SENHA_DB=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
  CHAVE=$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))')
  GESTAO=$(python3 -c 'import secrets; print("g-"+secrets.token_hex(5))')
  garantir DJANGO_DEBUG 0
  garantir DJANGO_SECRET_KEY "$CHAVE"
  garantir DATABASE_URL "postgres://$DBUSER:$SENHA_DB@127.0.0.1:5432/$DB"
  garantir DJANGO_ALLOWED_HOSTS "$DOMINIO,www.$DOMINIO"
  garantir DJANGO_CSRF_TRUSTED_ORIGINS "https://$DOMINIO,https://www.$DOMINIO"
  garantir INVESTPOA_GESTAO_URL "$GESTAO/"
  garantir INVESTPOA_URL_PUBLICA "https://$DOMINIO"
  garantir EMAIL_HOST smtp-relay.brevo.com
  garantir EMAIL_PORT 587
  garantir EMAIL_USE_TLS True
  garantir SECURE_HSTS_SECONDS 0
  ok ".env criado (modo 600). Gestao em /$(grep -m1 '^INVESTPOA_GESTAO_URL' "$APP/.env" | cut -d= -f2)"
fi
garantir INVESTPOA_REDIS_URL redis://127.0.0.1:6379/11   # db 11: os outros sistemas do servidor usam 0 e 5 a 10
chown "$USUARIO:$USUARIO" "$APP/.env"; chmod 600 "$APP/.env"

# ---------- 4. Banco ----------
step "Banco $DB (PostgreSQL + PostGIS)..."
if ! runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DBUSER'" | grep -q 1; then
  [ -n "$SENHA_DB" ] || SENHA_DB=$(grep -m1 '^DATABASE_URL' "$APP/.env" | sed -E 's|^[^:]*://[^:]*:([^@]*)@.*|\1|')
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE ROLE $DBUSER LOGIN PASSWORD '$SENHA_DB'" >/dev/null
fi
runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB'" | grep -q 1 || \
  runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DB OWNER $DBUSER ENCODING 'UTF8' TEMPLATE template0" >/dev/null
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -c "REVOKE ALL ON DATABASE $DB FROM PUBLIC" >/dev/null
runuser -u postgres -- psql -v ON_ERROR_STOP=1 -d "$DB" -c "CREATE EXTENSION IF NOT EXISTS postgis" >/dev/null
ok "Banco pronto, com PostGIS"

# ---------- 5. Python e Django ----------
step "Ambiente Python e dependencias..."
[ -x "$VENV/bin/python" ] || as_app python3 -m venv "$VENV"
as_app "$VENV/bin/pip" install -q -U pip
as_app "$VENV/bin/pip" install -q -r "$APP/requirements.txt"
ok "Dependencias instaladas"
cd "$APP"
step "Verificando o Django e migrando..."
manage check --deploy 2>&1 | grep -v "^$" | head -20 || true
manage migrate --noinput; manage carregar_pontos || true; ok "Migracoes aplicadas"
if [ "$DADOS" = 1 ]; then
  if manage shell -c "from observatorio.models import Bairro; import sys; sys.exit(0 if Bairro.objects.exists() else 1)" 2>/dev/null; then
    ok "Banco ja tem dados: carga inicial pulada"
  else step "Carregando os dados agregados (extracao/saida/*.js)..."; manage carregar_dados; fi
fi
manage collectstatic --noinput -v 0; ok "Estaticos coletados"

# ---------- 6. Servico e nginx ----------
step "Servico systemd..."
for u in gunicorn celery celerybeat; do install -m 644 "$AQUI/systemd/investpoa-$u.service" "/etc/systemd/system/investpoa-$u.service"; done
systemctl daemon-reload; systemctl enable investpoa-gunicorn investpoa-celery investpoa-celerybeat >/dev/null 2>&1
systemctl restart investpoa-gunicorn investpoa-celery investpoa-celerybeat; sleep 2
systemctl is-active --quiet investpoa-gunicorn || { journalctl -u investpoa-gunicorn -n 30 --no-pager; die "gunicorn nao subiu."; }
ok "investpoa-gunicorn rodando"
systemctl is-active --quiet investpoa-celery && systemctl is-active --quiet investpoa-celerybeat && ok "Atualizacao automatica dos dados ligada (worker + agendador, verificacao diaria as 5h)" \
  || warn "worker/agendador nao subiram: journalctl -u investpoa-celery -n 30"

step "nginx..."
mkdir -p /var/www/certbot
NG=/etc/nginx/sites-available/investpoa
CERT=/etc/letsencrypt/live/$DOMINIO/fullchain.pem
instalar_conf() { install -m 644 "$AQUI/nginx/$1" "$NG"; sed -i "s|investpoa\.com\.br|$DOMINIO|g" "$NG"; ln -sf "$NG" /etc/nginx/sites-enabled/investpoa
  nginx -t || { rm -f /etc/nginx/sites-enabled/investpoa; die "nginx -t falhou; vhost do Invest POA removido, os outros sites nao foram tocados."; }
  systemctl reload nginx; }
if [ -n "$EMAIL_CERT" ] && [ ! -f "$CERT" ]; then
  instalar_conf investpoa-bootstrap.conf
  NOMES=(-d "$DOMINIO" -d "www.$DOMINIO"); [ "$COM" = 0 ] || [ "$DOMINIO" != investpoa.com.br ] || NOMES+=(-d investpoa.com -d www.investpoa.com)
  certbot certonly --webroot -w /var/www/certbot --non-interactive --agree-tos -m "$EMAIL_CERT" "${NOMES[@]}" \
    || die "certbot falhou (DNS no Cloudflare apontando para o VPS? 'Always Use HTTPS' pode atrapalhar a validacao)."
fi
if [ -f "$CERT" ]; then instalar_conf investpoa.conf; ok "nginx definitivo (HTTPS)"
else instalar_conf investpoa-bootstrap.conf; warn "Sem HTTPS ainda: rode de novo com --certificado SEU_EMAIL."; fi

CODIGO=$(curl -s -o /dev/null -w '%{http_code}' -H "Host: $DOMINIO" --unix-socket /run/investpoa/gunicorn.sock http://localhost/ || true)
echo -e "${V}=========================================
  Invest POA instalado (gunicorn respondeu HTTP $CODIGO em /)
  Site:   https://$DOMINIO/
  Gestao: /$(grep -m1 '^INVESTPOA_GESTAO_URL' "$APP/.env" | cut -d= -f2)
=========================================${N}"
echo "Falta (manual):"
echo "  1. Usuario de gestao:  cd $APP && runuser -u $USUARIO -- venv/bin/python manage.py createsuperuser"
echo "  2. E-mail: preencha EMAIL_HOST_USER, EMAIL_HOST_PASSWORD e DEFAULT_FROM_EMAIL no $APP/.env; 'systemctl restart investpoa-gunicorn'; teste:"
echo "       cd $APP && runuser -u $USUARIO -- venv/bin/python manage.py enviar_boletim --teste SEU_EMAIL"
echo "  3. Depois do HTTPS validado: SECURE_HSTS_SECONDS=31536000 no .env e restart."
echo "Proximas atualizacoes: git push na main e 'bash $AQUI/deploy.sh'."
