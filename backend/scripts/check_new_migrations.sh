#!/usr/bin/env bash
# Roda no PostgreSQL o `upgrade()` das migrations que o branch acrescenta.
#
# Em banco vazio o Alembic cria o schema direto dos models (bootstrap), sem executar migration
# nenhuma. Aqui o banco nasce no schema do branch base e depois recebe o `upgrade head` do branch
# atual, como acontece em produção. As tabelas ficam vazias: erro que só aparece com dados não é pego.
#
# Uso (dentro de backend/, com DATABASE_URL apontando para um banco vazio):
#   scripts/check_new_migrations.sh <ref-base>
set -euo pipefail

base_ref="${1:?informe o ref base (ex.: origin/main)}"
: "${DATABASE_URL:?defina DATABASE_URL com um banco vazio}"

repo_root="$(git rev-parse --show-toplevel)"
base_dir="$(mktemp -d)"
trap 'rm -rf "$base_dir"' EXIT
git -C "$repo_root" archive "$base_ref" backend | tar -x -C "$base_dir"

echo "== schema do branch base ($base_ref)"
(cd "$base_dir/backend" && python -m alembic upgrade head)

echo "== migrations deste branch"
python -m alembic upgrade head
python -m alembic current | grep "(head)"
python -m alembic check
