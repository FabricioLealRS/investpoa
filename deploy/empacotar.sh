#!/bin/bash
# Gera dist/investpoa-AAAAMMDD-HHMM.tar.gz com o ultimo commit (git archive), pronto para levar ao VPS.
# Nao inclui .env, banco, var/ nem fontes baixadas. Uso: bash deploy/empacotar.sh [arquivo-env-pronto]
#   Com um .env de producao ja preenchido (ex.: com o e-mail), ele entra no pacote como deploy/.env.producao.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
[ -z "$(git status --porcelain)" ] || { echo "Ha mudancas nao commitadas: o pacote leva so o ultimo commit." >&2; }
N=investpoa-$(date +%Y%m%d-%H%M); mkdir -p dist; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir "$T/investpoa"; git archive HEAD | tar -x -C "$T/investpoa"
chmod +x "$T"/investpoa/deploy/*.sh
if [ -n "${1:-}" ]; then install -m 600 "$1" "$T/investpoa/deploy/.env.producao"; echo "Incluido .env de producao (guarde o pacote como segredo)."; fi
tar -C "$T" -czf "dist/$N.tar.gz" investpoa
( cd dist && sha256sum "$N.tar.gz" > "$N.tar.gz.sha256" )
echo "Pacote: $PWD/dist/$N.tar.gz ($(du -h "dist/$N.tar.gz" | cut -f1))"
