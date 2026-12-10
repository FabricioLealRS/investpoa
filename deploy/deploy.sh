#!/bin/bash
# =============================================================================
# Deploy do Invest POA: um script so. Roda como root no servidor, sem perguntas.
#
#   bash /home/investpoa/investpoa/deploy/deploy.sh [acao] [opcoes]
#
# Acoes:
#   atualizar   (padrao) git pull, dependencias, migrate, collectstatic e restart
#   status      commit, atraso em relacao ao GitHub, migracoes pendentes, servicos
#   rollback    volta ao commit anterior ao ultimo deploy (migracoes NAO sao desfeitas)
#   backup      dump do banco (pg_dump -Fc) em /backups/investpoa
#
# Opcoes (atualizar):
#   --backup          dump do banco antes de migrar (tambem --backup=sim). SO acontece com esta opcao; sem ela nunca ha backup
#   (--sem-backup e --backup=auto|nao sao aceitas e ignoradas)
#   --sem-pull        nao busca codigo novo
#   --sem-deps        nao roda pip install
#   --sem-migrate     nao migra
#   --sem-static      nao roda collectstatic (CUIDADO: arquivo novo em static/ gera erro 500)
#   --sem-restart     nao reinicia os servicos
#   --sem-celery      nao mexe no worker e no agendador da atualizacao automatica
#   --rapido          = --sem-deps --sem-migrate --sem-static
#   --dados           recarrega extracao/saida/*.js no banco (substitui os agregados)
#   --dry-run         mostra o que seria feito, sem alterar nada
#
# Tudo dentro de main(): o git merge pode atualizar este arquivo sem corromper a execucao.
# =============================================================================
set -euo pipefail

main() {
  local PROJECT_DIR=/home/investpoa/investpoa VENV=/home/investpoa/investpoa/venv BRANCH=main
  local DB_NAME=investpoa_db BACKUP_DIR=/backups/investpoa PREV_FILE=/home/investpoa/.previous_deploy_commit
  local DOMAIN; DOMAIN=$(grep -m1 '^DJANGO_ALLOWED_HOSTS' "$PROJECT_DIR/.env" 2>/dev/null | cut -d= -f2 | cut -d, -f1 || true)
  local ACAO=atualizar CELERY=1 BACKUP=0 DEPS=1 MIGRATE=1 STATIC=1 RESTART=1 PULL=1 DADOS=0 DRY=0
  uso() { sed -n '2,/^# ====*$/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; }
  case "${1:-}" in atualizar|backup|status|rollback) ACAO=$1; shift ;; esac
  while [ $# -gt 0 ]; do
    case "$1" in
      --backup|--backup=sim) BACKUP=1 ;; --sem-backup|--backup=nao|--backup=auto) ;;  # repassadas pelo despachante; aqui nao se aplicam
      --sem-celery) CELERY=0 ;;
      --sem-pull) PULL=0 ;; --sem-deps) DEPS=0 ;; --sem-migrate) MIGRATE=0 ;;
      --sem-static) STATIC=0 ;; --sem-restart) RESTART=0 ;; --rapido) DEPS=0; MIGRATE=0; STATIC=0 ;;
      --dados) DADOS=1 ;; --dry-run) DRY=1 ;; -h|--help|ajuda) uso; exit 0 ;;
      *) echo "Opcao desconhecida: $1" >&2; exit 2 ;;
    esac; shift
  done

  local VERDE='\033[0;32m' AMARELO='\033[1;33m' VERMELHO='\033[0;31m' NC='\033[0m'
  [ -z "${NO_COLOR:-}" ] || { VERDE=''; AMARELO=''; VERMELHO=''; NC=''; }
  step() { echo -e "${AMARELO}→ $*${NC}"; }; ok() { echo -e "${VERDE}✓ $*${NC}"; }
  warn() { echo -e "${AMARELO}! $*${NC}"; }; die() { echo -e "${VERMELHO}✗ $*${NC}" >&2; exit 1; }
  run() { if [ "$DRY" = 1 ]; then echo "  [dry-run] $*"; else "$@"; fi; }

  [ "$(id -u)" -eq 0 ] || die "Rode como root."
  [ -d "$PROJECT_DIR/.git" ] || die "Projeto nao encontrado em $PROJECT_DIR"
  cd "$PROJECT_DIR"
  local APP_USER APP_HOME; APP_USER=$(stat -c %U "$PROJECT_DIR"); APP_HOME=$(getent passwd "$APP_USER" | cut -d: -f6)
  as_app() { runuser -u "$APP_USER" -- env HOME="$APP_HOME" "$@"; }
  manage() { as_app env PYTHONIOENCODING=utf-8 "$VENV/bin/python" manage.py "$@"; }
  local TITULO=Deploy; case "$ACAO" in status) TITULO=Status ;; backup) TITULO=Backup ;; rollback) TITULO=Rollback ;; esac
  [ "$DRY" = 0 ] || TITULO="$TITULO (simulação)"
  echo -e "${VERDE}========================================\n  INVEST POA - $TITULO\n========================================${NC}"

  backup_banco() {  # $1 = prefixo do arquivo
    local dest="$BACKUP_DIR/$1_$(date +%Y%m%d_%H%M%S).dump"
    step "Backup do banco ($DB_NAME)..."
    [ "$DRY" = 0 ] || { echo "  [dry-run] pg_dump -Fc $DB_NAME -> $dest"; return 0; }
    mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
    runuser -u postgres -- pg_dump -Fc "$DB_NAME" > "$dest" || { rm -f "$dest"; die "Backup falhou; interrompido."; }
    chmod 600 "$dest"; ok "Backup: $dest ($(du -h "$dest" | cut -f1))"
    ls -1t "$BACKUP_DIR/$1"_*.dump 2>/dev/null | tail -n +4 | xargs -r rm -f
  }

  case "$ACAO" in
    backup) backup_banco manual; return 0 ;;
    status)
      as_app git fetch -q origin || warn "git fetch falhou"
      echo "Commit:     $(as_app git log -1 --format='%h %s')"
      echo "Atras de origin/$BRANCH: $(as_app git rev-list --count "HEAD..origin/$BRANCH" 2>/dev/null || echo '?') commit(s)"
      echo "Migracoes pendentes: $(manage showmigrations --plan 2>/dev/null | grep -c '^\[ \]' || true)"
      local s; for s in investpoa-gunicorn nginx postgresql; do echo "  $s: $(systemctl is-active "$s" || true)"; done
      echo "Ultimo backup: $(ls -1t "$BACKUP_DIR"/*.dump 2>/dev/null | head -1 || echo nenhum)"
      return 0 ;;
    rollback)
      [ -f "$PREV_FILE" ] || die "Nao ha commit anterior registrado ($PREV_FILE)."
      local PREV; PREV=$(cat "$PREV_FILE"); step "Rollback para ${PREV:0:7}..."
      run as_app git checkout -q "$PREV"
      [ "$DEPS" = 0 ] || run as_app "$VENV/bin/pip" install -q -r requirements.txt
      run manage collectstatic --noinput -v 0
      [ "$RESTART" = 0 ] || run systemctl restart investpoa-gunicorn
      warn "Migracoes NAO foram desfeitas. Para voltar a main: rode 'atualizar'."
      return 0 ;;
  esac

  [ "$DRY" = 0 ] || warn "DRY-RUN: nada sera alterado"
  if [ "$PULL" = 1 ]; then
    step "Atualizando codigo (origin/$BRANCH)..."
    as_app git fetch -q origin
    local ANTES REMOTO; ANTES=$(as_app git rev-parse HEAD); REMOTO=$(as_app git rev-parse "origin/$BRANCH")
    if [ "$ANTES" = "$REMOTO" ]; then ok "Codigo ja esta atualizado"
    elif [ "$DRY" = 1 ]; then echo "  [dry-run] entrariam:"; as_app git log --oneline "HEAD..origin/$BRANCH" | sed 's/^/    /'
    else
      echo "$ANTES" > "$PREV_FILE"; chown "$APP_USER:$APP_USER" "$PREV_FILE" 2>/dev/null || true
      [ "$(as_app git branch --show-current)" = "$BRANCH" ] || as_app git checkout -q "$BRANCH"
      as_app git merge --ff-only -q "origin/$BRANCH"
      ok "Commit atual: $(as_app git log -1 --format='%h - %s') (anterior ${ANTES:0:7})"
    fi
  fi
  [ "$DEPS" = 0 ] || { step "Dependencias..."; run as_app "$VENV/bin/pip" install -q -r requirements.txt; }
  if [ "$MIGRATE" = 1 ]; then
    if [ "$DRY" = 0 ]; then
      local PEND; PEND=$(manage showmigrations --plan | grep -c '^\[ \]' || true)
      [ "$PEND" = 0 ] || { warn "$PEND migracao(oes) pendente(s):"; manage showmigrations --plan | grep '^\[ \]' | sed 's/^/    /'; }
      if [ "$BACKUP" = 1 ]; then backup_banco predeploy; elif [ "$PEND" != 0 ]; then warn "Sem backup (so com --backup)."; fi
    elif [ "$BACKUP" = 1 ]; then backup_banco predeploy; fi
    step "Migracoes..."; run manage migrate --noinput; run manage carregar_pontos || warn "Pontos da cidade nao carregados"
  fi
  [ "$DADOS" = 0 ] || { step "Recarregando dados agregados..."; run manage carregar_dados; }
  [ "$STATIC" = 0 ] || { step "Estaticos..."; run manage collectstatic --noinput -v 0; }
  step "Verificando (check)..."; run manage check
  # worker e agendador da atualizacao automatica dos dados: instala unidades/Redis se faltarem
  celery_preparar() {
    command -v redis-server >/dev/null || { step "Instalando o Redis..."; run apt-get install -y -qq redis-server >/dev/null; }
    run systemctl enable --now redis-server >/dev/null 2>&1 || true
    grep -q '^INVESTPOA_REDIS_URL=.\+' "$PROJECT_DIR/.env" || { [ "$DRY" = 1 ] || { sed -i '/^INVESTPOA_REDIS_URL=/d' "$PROJECT_DIR/.env"; echo 'INVESTPOA_REDIS_URL=redis://127.0.0.1:6379/11' >> "$PROJECT_DIR/.env"; }; }
    local u; for u in celery celerybeat; do run install -m 644 "$PROJECT_DIR/deploy/systemd/investpoa-$u.service" "/etc/systemd/system/investpoa-$u.service"; done
    run systemctl daemon-reload; run systemctl enable investpoa-celery investpoa-celerybeat >/dev/null 2>&1
  }
  if [ "$RESTART" = 1 ]; then
    [ "$CELERY" = 0 ] || celery_preparar
    step "Reiniciando..."; run systemctl restart investpoa-gunicorn; run systemctl reload nginx
    [ "$CELERY" = 0 ] || run systemctl restart investpoa-celery investpoa-celerybeat
    if [ "$DRY" = 0 ]; then
      sleep 2; systemctl is-active --quiet investpoa-gunicorn || { journalctl -u investpoa-gunicorn -n 30 --no-pager; die "gunicorn nao esta rodando."; }
      [ "$CELERY" = 0 ] || { systemctl is-active --quiet investpoa-celery && systemctl is-active --quiet investpoa-celerybeat && ok "Worker e agendador rodando" || warn "worker/agendador parados: journalctl -u investpoa-celery -n 30"; }
      ok "Gunicorn rodando (HTTP $(curl -s -o /dev/null -w '%{http_code}' -H "Host: ${DOMAIN:-localhost}" --unix-socket /run/investpoa/gunicorn.sock http://localhost/ || true) em /)"
    fi
  fi
  if [ "$DRY" = 0 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $ACAO | $(as_app git log -1 --pretty='%h - %s')" >> "$PROJECT_DIR/var/logs/deploy.log" 2>/dev/null || true
    echo -e "${VERDE}=========================================\n  ✓ Deploy concluído: $(as_app git log -1 --pretty='%h - %s')\n=========================================${NC}"
  else warn "fim do dry-run"; fi
}
main "$@"
exit 0
