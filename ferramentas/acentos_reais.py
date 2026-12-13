"""Teclas mortas REAIS (XTest + teclado ABNT2) no Xephyr, com a composicao do proprio Qt."""
import os, sys
assert os.environ["DISPLAY"] == ":97"
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "arraste_real.py")).read(); cab = src[:src.index("TEXTO = ")]
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2], "1"]
exec(cab)
X.XKeycodeToKeysym.argtypes = [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int]; X.XKeycodeToKeysym.restype = ctypes.c_ulong
def apertar(nome, shift=False):
    sym = X.XStringToKeysym(nome.encode()); kc = X.XKeysymToKeycode(D, sym)
    if not kc: raise SystemExit(f"sem tecla para {nome}")
    if X.XKeycodeToKeysym(D, kc, 0) != sym: shift = True
    if shift: tecla(b"Shift_L", 1)
    T.XTestFakeKeyEvent(D, kc, 1, 0); T.XTestFakeKeyEvent(D, kc, 0, 0); X.XFlush(D)
    if shift: tecla(b"Shift_L", 0)
M = {"á": ["dead_acute", "a"], "ã": ["dead_tilde", "a"], "ç": ["ccedilla"], "ê": ["dead_circumflex", "e"], "à": ["dead_grave", "a"], "ü": ["dead_diaeresis", "u"], "ó": ["dead_acute", "o"], "é": ["dead_acute", "e"], "õ": ["dead_tilde", "o"], " ": ["space"], ",": ["comma"]}
w = j.Janela(Documento(Estado("palavra fim", (Card("c", "palavra card"),)))); w.setGeometry(0, 0, 1400, 850); w.show(); w.activateWindow(); w.veio.setFocus()
doc = w.documento; falhas = 0; comp = [0]
from PySide6.QtCore import QObject, QEvent
class Olho(QObject):
    def eventFilter(self, o, e):
        if e.type() == QEvent.InputMethod and isinstance(o, j.EdicaoLigada): comp[0] += 1
        return False
olho = Olho(); app.installEventFilter(olho)
FRASE = "ação, você, avó, àquela, pingüim, põe, é"
def escrever(txt):
    for ch in txt:
        for n in M.get(ch, [ch]): apertar(n); yield 25
    yield 80
def conferir(nome, cond):
    global falhas
    igual = w.veio.texto() == doc.estado.texto and all(r.campo.texto() == r.campo.espelho for r in w.esquerda.recortes)
    print(("OK    " if cond and igual else "FALHA ") + nome, "" if cond and igual else (repr(doc.estado.texto), [c.texto for c in doc.estado.esquerda], "passos", doc.total_desfazer), flush=True)
    falhas += not (cond and igual)
def sel(ed, a, b):
    c = ed.textCursor(); c.setPosition(a); c.setPosition(b, c.MoveMode.KeepAnchor); ed.setTextCursor(c); ed.setFocus()
def ctrl_z(): tecla(b"Control_L", 1); apertar("z"); tecla(b"Control_L", 0)
def roteiro():
    yield 1000
    for nome, ed, ler in (("roteiro", w.veio, lambda: doc.estado.texto), ("card", w.esquerda.recortes[0].campo, lambda: doc.estado.esquerda[0].texto)):
        orig = ler(); n0 = doc.total_desfazer; fim = len(orig); sel(ed, fim, fim); yield 1200
        yield from escrever(" " + FRASE)
        conferir(f"{nome}: frase com acentos ({comp[0]} eventos de composicao)", ler() == orig + " " + FRASE)
        conferir(f"{nome}: digitacao continua em um passo", doc.total_desfazer == n0 + 1)
        ctrl_z(); yield 200; conferir(f"{nome}: um Ctrl+Z tira a frase", ler() == orig)
        sel(ed, 0, 7); yield 100
        yield from escrever("é")
        conferir(f"{nome}: acento sobre selecao", ler() == "é" + orig[7:] and doc.total_desfazer == n0 + 1)
        ctrl_z(); yield 200; conferir(f"{nome}: um Ctrl+Z devolve a palavra", ler() == orig)
        sel(ed, fim, fim); apertar("dead_acute"); yield 100
        antes = doc.estado; ctrl_z(); yield 150
        conferir(f"{nome}: Ctrl+Z no meio do acento nao perde nada", doc.estado is antes or ler() in (orig, orig + "´"))
        apertar("a"); yield 200
        conferir(f"{nome}: depois disso, tela = documento ({ler()[len(orig):]!r})", ler().startswith(orig))
        while doc.total_desfazer > n0: w.desfazer()
        yield 100
    app.exit(1 if falhas else 0)
g = roteiro()
def passo():
    try: QTimer.singleShot(next(g), passo)
    except StopIteration: pass
    except BaseException:
        import traceback; traceback.print_exc(); app.exit(2)
QTimer.singleShot(0, passo); sys.exit(app.exec())
