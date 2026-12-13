"""Seleção REAL com o mouse (Qt/X11, só dentro do Xephyr): a BarraFormato não aparece com o botão apertado; depois
de soltar, aparece do lado para onde o mouse se move (acima ao subir, abaixo ao descer)."""
import ctypes, os, sys
assert os.environ["DISPLAY"] == ":97", "so no Xephyr"

from evr import janela as j
from evr.documento import Card, Documento, Estado
from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication
X, T = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p; X.XOpenDisplay.argtypes = [ctypes.c_char_p]
X.XFlush.argtypes = [ctypes.c_void_p]; X.XStringToKeysym.restype = ctypes.c_ulong; X.XStringToKeysym.argtypes = [ctypes.c_char_p]
X.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]; X.XKeysymToKeycode.restype = ctypes.c_ubyte
T.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
D = X.XOpenDisplay(b":97"); assert D
def mover(p): T.XTestFakeMotionEvent(D, -1, p.x(), p.y(), 0); X.XFlush(D)
def botao(v): T.XTestFakeButtonEvent(D, 1, v, 0); X.XFlush(D)
def tecla(nome, v): T.XTestFakeKeyEvent(D, X.XKeysymToKeycode(D, X.XStringToKeysym(nome)), v, 0); X.XFlush(D)


app = QApplication([]); app.setStyle("Fusion"); j.visual.carregar_fontes(); app.setFont(j.visual.fonte(j.visual.INTERFACE, 11))
TEXTO = "\n".join(f"linha {i} com algum texto para selecionar com o mouse" for i in range(14))
w = j.Janela(Documento(Estado(TEXTO))); w.setGeometry(0, 0, 1400, 850); w.show(); w.activateWindow()
v, falhas, ok = w.veio, [], 0
N = len(TEXTO.split("\n")[0]) + 1
def no_texto(pos):
    c = QTextCursor(v.document()); c.setPosition(pos); r = v.cursorRect(c)
    return v.viewport().mapToGlobal(QPoint(r.left() + 2, r.center().y()))
def topo_da_linha(pos):
    c = QTextCursor(v.document()); c.setPosition(pos); return v.cursorRect(c)
def conferir(nome, cond):
    global ok
    if cond: ok += 1
    else: falhas.append(nome); print("FALHA", nome, "| barra visível:", v.barra.isVisible(), "y:", v.barra.y(), flush=True)

def selecionar_e_mover(linha, sobe):
    """Seleciona um trecho de uma linha arrastando, solta e move o mouse para cima ou para baixo."""
    inicio, fim = N * linha + 3, N * linha + 30
    mover(no_texto(inicio)); yield 100
    botao(1); yield 100
    for passo_ in (10, 20, 30):
        mover(no_texto(N * linha + passo_)); yield 120
        conferir(f"barra escondida com o botão apertado (linha {linha})", not v.barra.isVisible())
    solto = no_texto(fim)
    botao(0); yield 150
    conferir(f"barra escondida logo depois de soltar (linha {linha})", not v.barra.isVisible())
    for k in (1, 2, 3):
        mover(solto + QPoint(10 * k, (-5 if sobe else 5) * k)); yield 60
    yield 120
    linha_rect = topo_da_linha(inicio)
    conferir(f"barra visível depois de mover (linha {linha})", v.barra.isVisible())
    if sobe:
        conferir(f"barra acima ao subir (linha {linha})", v.barra.geometry().bottom() < linha_rect.top())
    else:
        conferir(f"barra abaixo ao descer (linha {linha})", v.barra.y() > linha_rect.bottom())
    mover(no_texto(N * 12)); yield 80
    botao(1); botao(0); yield 150                       # um clique desfaz a seleção

def roteiro():
    yield 600
    yield from selecionar_e_mover(4, sobe=True)
    yield from selecionar_e_mover(6, sobe=False)
    print(f"{ok} verificacoes certas, {len(falhas)} falhas", flush=True)
    botao(0); w.acao_sair.trigger(); app.exit(1 if falhas else 0)

g = roteiro()
def passo():
    try: QTimer.singleShot(next(g), passo)
    except StopIteration: pass
    except Exception:
        import traceback; traceback.print_exc(); botao(0); app.exit(2)
QTimer.singleShot(0, passo)
sys.exit(app.exec())
