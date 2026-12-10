#!/bin/bash
# =============================================================================
# Instalacao do Invest POA no VPS (Ubuntu 24.04). Rode como root, de dentro do pacote
# ja extraido:   cd investpoa/deploy && sudo bash instalar.sh [opcoes]
#
# Opcoes:
#   --dominio NOME        dominio principal (padrao: investpoa.com.br)
#   --certificado EMAIL   emite o certificado Let's Encrypt (certbot) e ativa o nginx definitivo
#   --sem-dados           nao carrega extracao/saida/*.js no banco
#   --ajuda
#
# Seguro para rodar de novo: nao recria o que ja existe, nao apaga banco, nao troca .env.
# Cria SO o que e do Invest POA (usuario, banco, servico, vhost). Nao mexe nos outros sistemas do VPS.
# Nao faz download de fontes publicas nem backup.
# =============================================================================
set -euo pipefail

DOMINIO=investpoa.com.br; EMAIL_CERT=""; DADOS=1
while [ $# -gt 0 ]; do
  case "$1" in
    --dominio) DOMINIO=$2; shift ;;
    --certificado) EMAIL_CERT=$2; shift ;;
    --sem-dados) DADOS=0 ;;
    -h|--help|--ajuda) sed -n '2,/^# ====*$/p' "$0" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
    *) echo "Opcao desconhecida: $1" >&2; exit 2 ;;
  esac; shift
done

V='\033[0;32m'; A='\033[1;33m'; R='\033[0;31m'; N='\033[0m'
step() { echo -e "${A}→ $*${N}"; }; ok() { echo -e "${V}✓ $*${N}"; }; warn() { echo -e "${A}! $*${N}"; }
die() { echo -e "${R}✗ $*${N}" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "Rode como root."
AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); ORIGEM=$(dirname "$AQUI")
[ -f "$ORIGEM/manage.py" ] || die "manage.py nao encontrado em $ORIGEM (rode de dentro do pacote)."
USUARIO=investpoa; HOME_APP=/home/investpoa; APP=$HOME_APP/investpoa; VENV=$APP/venv
DB=investpoa_db; DBUSER=investpoa
as_app() { runuser -u "$USUARIO" -- env HOME="$HOME_APP" "$@"; }
manage() { as_app "$VENV/bin/python" manage.py "$@"; }

step "Pacotes do sistema (python, nginx, certbot, GDAL/GEOS, PostGIS)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv python3-dev build-essential rsync curl nginx certbot \
  gdal-bin libgdal-dev libgeos-dev libproj-dev postgresql postgresql-contrib >/dev/null
PGV=$(pg_lsclusters -h | awk 'NR==1{print $1}'); [ -n "$PGV" ] || die "Nenhum cluster PostgreSQL encontrado."
apt-get install -y -qq "postgresql-$PGV-postgis-3" >/dev/null
systemctl enable --now postgresql >/dev/null 2>&1 || true
ok "Pacotes instalados (PostgreSQL $PGV)"

step "Usuario e pastas..."
id "$USUARIO" >/dev/null 2>&1 || adduser --system --group --home "$HOME_APP" --shell /bin/bash "$USUARIO"
chmod 751 "$HOME_APP"
mkdir -p "$APP"
rsync -a --exclude .env --exclude venv --exclude var --exclude staticfiles --exclude .git --exclude dist "$ORIGEM/" "$APP/"
mkdir -p "$APP/var/logs" "$APP/var/fontes"
chown -R "$USUARIO:$USUARIO" "$APP"; chmod 751 "$APP"
ok "Codigo em $APP"

step "Arquivo .env..."
SENHA_DB=""
if [ -f "$APP/.env" ]; then
  ok ".env ja existe: mantido (nao foi alterado)"
else
  MODELO="$AQUI/env.producao.exemplo"
  for c in "$AQUI/.env.producao" "$ORIGEM/.env.producao"; do [ -f "$c" ] && MODELO=$c && break; done
  install -m 600 -o "$USUARIO" -g "$USUARIO" "$MODELO" "$APP/.env"
  SENHA_DB=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
  CHAVE=$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))')
  GESTAO=$(python3 -c 'import secrets; print("g-"+secrets.token_hex(5))')
  sed -i "s|__GERAR_CHAVE__|$CHAVE|; s|__GERAR_SENHA_BANCO__|$SENHA_DB|; s|__GERAR_GESTAO__|$GESTAO|" "$APP/.env"
  [ "$MODELO" = "$AQUI/env.producao.exemplo" ] && [ "$DOMINIO" != investpoa.com.br ] && sed -i "s|investpoa\.com\.br|$DOMINIO|g" "$APP/.env"
  # .env enxuto (ex.: so DJANGO_DEBUG=0): completa o que o sistema exige, sem sobrescrever o que ja tem valor
  garantir() { grep -qE "^$1=.+" "$APP/.env" || { sed -i "/^$1=/d" "$APP/.env"; echo "$1=$2" >> "$APP/.env"; }; }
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
  ok ".env criado a partir de $(basename "$MODELO") (modo 600). Gestao em /$GESTAO/"
fi
chmod 600 "$APP/.env"
grep -q '__GERAR_' "$APP/.env" && die "O .env ainda tem valores __GERAR_...__: edite $APP/.env e rode de novo."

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

step "Ambiente Python e dependencias..."
[ -x "$VENV/bin/python" ] || as_app python3 -m venv "$VENV"
as_app "$VENV/bin/pip" install -q -U pip
as_app "$VENV/bin/pip" install -q -r "$APP/requirements.txt"
ok "Dependencias instaladas"

cd "$APP"
step "Verificando o Django..."
manage check --deploy 2>&1 | grep -v "^$" | head -20 || true
manage migrate --noinput
ok "Migracoes aplicadas"
if [ "$DADOS" = 1 ]; then
  step "Carregando os dados agregados (extracao/saida/*.js)..."
  manage carregar_dados
fi
manage collectstatic --noinput -v 0
ok "Estaticos coletados"

step "Servico systemd..."
install -m 644 "$AQUI/systemd/investpoa-gunicorn.service" /etc/systemd/system/investpoa-gunicorn.service
systemctl daemon-reload
systemctl enable investpoa-gunicorn >/dev/null 2>&1
systemctl restart investpoa-gunicorn
sleep 2
systemctl is-active --quiet investpoa-gunicorn || { journalctl -u investpoa-gunicorn -n 30 --no-pager; die "gunicorn nao subiu."; }
ok "investpoa-gunicorn rodando"

step "nginx..."
mkdir -p /var/www/certbot
NG=/etc/nginx/sites-available/investpoa
CERT=/etc/letsencrypt/live/$DOMINIO/fullchain.pem
if [ -n "$EMAIL_CERT" ] || [ -f "$CERT" ]; then
  [ -f "$CERT" ] || { install -m 644 "$AQUI/nginx/investpoa-bootstrap.conf" "$NG"; sed -i "s|investpoa\.com\.br|$DOMINIO|g" "$NG"
    ln -sf "$NG" /etc/nginx/sites-enabled/investpoa; nginx -t && systemctl reload nginx
    certbot certonly --webroot -w /var/www/certbot --non-interactive --agree-tos -m "$EMAIL_CERT" -d "$DOMINIO" -d "www.$DOMINIO" || die "certbot falhou (DNS apontando para este VPS?)."; }
  install -m 644 "$AQUI/nginx/investpoa.conf" "$NG"; sed -i "s|investpoa\.com\.br|$DOMINIO|g" "$NG"
  warn "O .com/www.com so redirecionam se o certificado cobrir os 4 nomes; confira com 'certbot certificates'."
else
  install -m 644 "$AQUI/nginx/investpoa-bootstrap.conf" "$NG"; sed -i "s|investpoa\.com\.br|$DOMINIO|g" "$NG"
  warn "Sem HTTPS ainda. Rode de novo com --certificado SEU_EMAIL quando o DNS apontar para este servidor."
fi
ln -sf "$NG" /etc/nginx/sites-enabled/investpoa
nginx -t || { rm -f /etc/nginx/sites-enabled/investpoa; die "nginx -t falhou; vhost do Invest POA removido, os outros sites nao foram tocados."; }
systemctl reload nginx
ok "nginx recarregado"

CODIGO=$(curl -s -o /dev/null -w '%{http_code}' -H "Host: $DOMINIO" --unix-socket /run/investpoa/gunicorn.sock http://localhost/ || true)
GESTAO_URL=$(grep -m1 '^INVESTPOA_GESTAO_URL' "$APP/.env" | cut -d= -f2)
echo -e "${V}=========================================
  Invest POA instalado
  Resposta do gunicorn em /: HTTP $CODIGO
  Site:    http://$DOMINIO/ (https depois do certificado)
  Gestao:  /$GESTAO_URL
=========================================${N}"
echo "Falta (manual):"
echo "  1. Usuario de gestao:  cd $APP && runuser -u $USUARIO -- venv/bin/python manage.py createsuperuser"
echo "  2. DNS: registros A de $DOMINIO e www apontando para este VPS; depois: bash $AQUI/instalar.sh --certificado SEU_EMAIL"
echo "  3. E-mail: confira EMAIL_HOST_USER/EMAIL_HOST_PASSWORD/DEFAULT_FROM_EMAIL no $APP/.env e teste:"
echo "       cd $APP && runuser -u $USUARIO -- venv/bin/python manage.py enviar_boletim --teste SEU_EMAIL"
echo "  4. Depois do HTTPS validado: SECURE_HSTS_SECONDS=31536000 no .env e 'systemctl restart investpoa-gunicorn'."
