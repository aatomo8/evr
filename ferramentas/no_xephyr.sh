#!/usr/bin/env bash
# Roda um teste ou uma medição em uma tela X11 separada (Xephyr), sem usar o mouse nem o teclado do computador.
#
#   ferramentas/no_xephyr.sh arraste            trechos do roteiro e cards
#   ferramentas/no_xephyr.sh trechos            trechos dos cards
#   ferramentas/no_xephyr.sh abas               texto entre a mesa e um arquivo de apoio aberto ao lado
#   ferramentas/no_xephyr.sh selecao            BarraFormato: espera soltar e o próximo movimento do mouse
#   ferramentas/no_xephyr.sh acentos            teclas mortas do ABNT2 (composição do Qt, sem IBus)
#   ferramentas/no_xephyr.sh medir              janela completa
#   ferramentas/no_xephyr.sh comparar           só os editores: QTextEdit e QPlainTextEdit

set -euo pipefail

AQUI="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(dirname -- "$AQUI")"                # o evr vem do projeto (uv run), não do sys.path
TELA=1400x850
AMBIENTE=(DISPLAY=:97 QT_QPA_PLATFORM=xcb PYTHONDONTWRITEBYTECODE=1)
SAIDA="$(mktemp -d)"                     # capturas de tela dos testes de arraste

case "${1:-}" in
    arraste)  ARGS=(arraste_real.py "$RAIZ" "$SAIDA" 3) ;;
    trechos)  ARGS=(arraste_trechos_real.py "$RAIZ" "$SAIDA" 3) ;;
    abas)     ARGS=(arraste_abas_real.py "$RAIZ") ;;
    selecao)  ARGS=(selecao_real.py "$RAIZ") ;;
    acentos)  ARGS=(acentos_reais.py "$RAIZ" "$SAIDA"); AMBIENTE+=(QT_IM_MODULE=compose XMODIFIERS=) ;;
    medir)    ARGS=(medir_janela.py "$RAIZ"); TELA=1920x1080 ;;
    comparar) ARGS=(comparar_editores.py "$RAIZ"); TELA=1920x1080 ;;
    *)        sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 2 ;;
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
env "${AMBIENTE[@]}" timeout 400 uv run --project "$RAIZ" \
    python -X faulthandler "$AQUI/${ARGS[0]}" "${ARGS[@]:1}"
