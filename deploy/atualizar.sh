#!/bin/bash
# =============================================================================
# Atualiza o Invest POA ja instalado com um pacote novo. Rode como root, de dentro do
# pacote novo ja extraido:   cd investpoa/deploy && sudo bash atualizar.sh [opcoes]
#
# Mantem .env, var/ e o banco. Copia o codigo, instala dependencias, migra, coleta estaticos e reinicia.
#   --backup       dump do banco (so este) antes de migrar. Nunca e feito sem esta opcao.
#   --dados        recarrega extracao/saida/*.js no banco (substitui os agregados; padrao: nao mexe)
#   --sem-deps     nao roda pip install
#   --dry-run      mostra o que mudaria no codigo, sem alterar nada
#   --ajuda
# =============================================================================
set -euo pipefail
BACKUP=0; DADOS=0; DEPS=1; DRY=0
for a in "$@"; do case "$a" in
  --backup) BACKUP=1 ;; --dados) DADOS=1 ;; --sem-deps) DEPS=0 ;; --dry-run) DRY=1 ;;
  -h|--help|--ajuda) sed -n '2,/^# ====*$/p' "$0" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
  *) echo "Opcao desconhecida: $a" >&2; exit 2 ;; esac; done
V='\033[0;32m'; A='\033[1;33m'; R='\033[0;31m'; N='\033[0m'
step() { echo -e "${A}→ $*${N}"; }; ok() { echo -e "${V}✓ $*${N}"; }; warn() { echo -e "${A}! $*${N}"; }
die() { echo -e "${R}✗ $*${N}" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "Rode como root."
AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); ORIGEM=$(dirname "$AQUI")
USUARIO=investpoa; HOME_APP=/home/investpoa; APP=$HOME_APP/investpoa; VENV=$APP/venv
[ -f "$APP/.env" ] || die "Invest POA nao esta instalado em $APP (use instalar.sh)."
[ -f "$ORIGEM/manage.py" ] || die "manage.py nao encontrado em $ORIGEM."
as_app() { runuser -u "$USUARIO" -- env HOME="$HOME_APP" "$@"; }
manage() { as_app "$VENV/bin/python" manage.py "$@"; }
EXCL=(--exclude .env --exclude venv --exclude var --exclude staticfiles --exclude .git --exclude dist)

if [ "$DRY" = 1 ]; then
  warn "DRY-RUN: nada sera alterado. Arquivos de codigo que mudariam:"
  rsync -rcn --delete --itemize-changes "${EXCL[@]}" "$ORIGEM/" "$APP/" | head -60
  exit 0
fi

step "Copiando o codigo..."
rsync -a --delete "${EXCL[@]}" "$ORIGEM/" "$APP/"
chown -R "$USUARIO:$USUARIO" "$APP"; chmod 751 "$APP"
cd "$APP"
[ "$DEPS" = 0 ] || { step "Dependencias..."; as_app "$VENV/bin/pip" install -q -r requirements.txt; }

PEND=$(manage showmigrations --plan | grep -c '^\[ \]' || true)
if [ "$PEND" -gt 0 ]; then warn "$PEND migracao(oes) pendente(s):"; manage showmigrations --plan | grep '^\[ \]' | sed 's/^/    /'; fi
if [ "$BACKUP" = 1 ]; then
  DEST=/backups/investpoa/investpoa_predeploy_$(date +%Y%m%d_%H%M%S).sql.gz
  step "Backup do banco -> $DEST"
  mkdir -p /backups/investpoa; chmod 700 /backups/investpoa
  runuser -u postgres -- pg_dump investpoa_db | gzip > "$DEST" || { rm -f "$DEST"; die "Backup falhou; nada foi migrado."; }
  chmod 600 "$DEST"; ok "Backup feito ($(du -h "$DEST" | cut -f1))"
elif [ "$PEND" -gt 0 ]; then warn "Sem backup (so com --backup). Seguindo com a migracao."; fi

manage migrate --noinput; ok "Migracoes aplicadas"
[ "$DADOS" = 0 ] || { step "Recarregando dados agregados..."; manage carregar_dados; }
manage collectstatic --noinput -v 0; ok "Estaticos coletados"
manage check >/dev/null; ok "manage.py check sem erros"

install -m 644 "$AQUI/systemd/investpoa-gunicorn.service" /etc/systemd/system/investpoa-gunicorn.service
systemctl daemon-reload
systemctl restart investpoa-gunicorn; sleep 2
systemctl is-active --quiet investpoa-gunicorn || { journalctl -u investpoa-gunicorn -n 30 --no-pager; die "gunicorn nao subiu."; }
nginx -t 2>/dev/null && systemctl reload nginx
H=$(grep -m1 '^DJANGO_ALLOWED_HOSTS' .env | cut -d= -f2 | cut -d, -f1)
echo -e "${V}✓ Atualizacao concluida (HTTP $(curl -s -o /dev/null -w '%{http_code}' -H "Host: $H" --unix-socket /run/investpoa/gunicorn.sock http://localhost/ || true) em /)${N}"
