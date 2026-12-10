#!/usr/bin/env bash
set -euo pipefail

uso() {
    printf '%s\n' 'Uso: bash correr_pruebas.sh [--todo]' \
        'Sin opciones: ejecuta pruebas unitarias y de integración con cobertura.' \
        '--todo: incluye las pruebas de navegador con Playwright y Chromium.'
}

case "${1:-}" in
    -h|--help) uso; exit 0 ;;
    ""|--todo)
        if [ "$#" -gt 1 ]; then
            uso >&2
            exit 2
        fi
        ;;
    *) uso >&2; exit 2 ;;
esac

cd "$(dirname "${BASH_SOURCE[0]}")"
if [ ! -f requirements-dev.txt ] || [ ! -d tests ]; then
    printf '%s\n' 'Coloca este script en la carpeta MesaAgil_v1, junto a requirements-dev.txt.' >&2
    exit 1
fi

python_cmd=python3
if [ -x .venv/bin/python ]; then
    python_cmd=./.venv/bin/python
fi

if ! "$python_cmd" -c 'import flask, pytest, pytest_cov' >/dev/null 2>&1; then
    printf 'Instala las dependencias de prueba con: %s -m pip install -r requirements-dev.txt\n' "$python_cmd" >&2
    exit 1
fi

carpetas=(tests)
if [ "${1:-}" = "--todo" ]; then
    if ! "$python_cmd" -c 'import playwright' >/dev/null 2>&1; then
        printf 'Instala Playwright con: %s -m pip install playwright\n' "$python_cmd" >&2
        printf 'Instala Chromium con: %s -m playwright install chromium\n' "$python_cmd" >&2
        exit 1
    fi
    carpetas+=(e2e)
fi

exec "$python_cmd" -m pytest -q --cov=app --cov=dominio --cov-report=term-missing "${carpetas[@]}"
