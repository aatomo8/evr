#!/usr/bin/env bash
# Roda um teste ou uma medição em uma tela X11 separada (Xephyr), sem usar o mouse nem o teclado do computador.
#
#   ./no_xephyr.sh arraste            trechos do roteiro e cards
#   ./no_xephyr.sh trechos            trechos dos cards
#   ./no_xephyr.sh acentos            teclas mortas do ABNT2 (composição do Qt, sem IBus)
#   ./no_xephyr.sh medir              janela completa
#   ./no_xephyr.sh comparar           só os editores: QTextEdit e QPlainTextEdit

set -euo pipefail

AQUI="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROTOTIPO="$(dirname -- "$AQUI")"
TELA=1400x850
AMBIENTE=(DISPLAY=:97 QT_QPA_PLATFORM=xcb PYTHONDONTWRITEBYTECODE=1)
SAIDA="$(mktemp -d)"                     # capturas de tela dos testes de arraste

case "${1:-}" in
    arraste)  ARGS=(arraste_real.py "$PROTOTIPO" "$SAIDA" 3) ;;
    trechos)  ARGS=(arraste_trechos_real.py "$PROTOTIPO" "$SAIDA" 3) ;;
    acentos)  ARGS=(acentos_reais.py "$PROTOTIPO" "$SAIDA"); AMBIENTE+=(QT_IM_MODULE=compose XMODIFIERS=) ;;
    medir)    ARGS=(medir_janela.py "$PROTOTIPO"); TELA=1920x1080 ;;
    comparar) ARGS=(comparar_editores.py "$PROTOTIPO/../tela_estudo"); TELA=1920x1080 ;;
    *)        sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac

if [[ -e /tmp/.X11-unix/X97 ]]; then
    echo "A tela :97 já está em uso." >&2
    exit 1
fi
# -noreset: sem ele, a tela volta ao teclado americano quando o xkbcomp termina.
Xephyr :97 -screen "$TELA" -ac -noreset -title "Teste do EVR (fecha sozinho)" >/dev/null 2>&1 &
XEPHYR=$!
trap 'kill "$XEPHYR" 2>/dev/null || true' EXIT
sleep 2
kill -0 "$XEPHYR"                        # para aqui se o Xephyr não abriu
if [[ "$1" == acentos ]]; then
    for id in "" 5 6; do xkbcomp -w0 ${id:+-i "$id"} "$AQUI/teclado_abnt2.xkb" :97; done
fi

echo "Capturas, se houver: $SAIDA"
env "${AMBIENTE[@]}" timeout 400 uv run --no-project --python 3.12 --with PySide6-Essentials==6.12.0 \
    python -X faulthandler "$AQUI/${ARGS[0]}" "${ARGS[@]:1}"
