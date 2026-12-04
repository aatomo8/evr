"""Arraste REAL do Qt/X11, só dentro do Xephyr (DISPLAY próprio), com o mouse simulado pelo XTest."""
import ctypes, os, sys
assert os.environ["DISPLAY"] == ":97", "so no Xephyr"
sys.path.insert(0, sys.argv[1]); S = sys.argv[2]; CICLOS = int(sys.argv[3])
import janela as j
from documento import Card, Documento, Estado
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

app = QApplication([]); app.setStyle("Fusion"); j.estudo.carregar_fontes(); app.setFont(j.estudo.fonte(j.estudo.INTERFACE, 11))
TEXTO = "alfa beta gama delta\nsegundo paragrafo aqui\nterceiro \U0001F3AC fim"
w = j.Janela(Documento(Estado(TEXTO))); w.setGeometry(0, 0, 1400, 850); w.show(); w.activateWindow()
doc, falhas, ok = w.documento, [], 0
def no_texto(pos):
    c = QTextCursor(w.veio.document()); c.setPosition(j.tamanho_qt(w.veio.espelho[:pos])); r = w.veio.cursorRect(c)
    return w.veio.viewport().mapToGlobal(QPoint(r.left() + 2, r.center().y()))
def na_coluna(lado, fim=False):
    c = getattr(w, lado)
    if not c.recortes: return w.mapToGlobal(QPoint(110 if lado == "esquerda" else w.width() - 110, 400))
    r = c.recortes[-1 if fim else 0]; return r.mapToGlobal(QPoint(60, r.height() - 3 if fim else 3))
def faixa(id_): return (w.esquerda.recorte(id_) or w.direita.recorte(id_)).mapToGlobal(QPoint(12, 26))
def selecionar(a, b):
    c = w.veio.textCursor(); c.setPosition(j.tamanho_qt(w.veio.espelho[:a])); c.setPosition(j.tamanho_qt(w.veio.espelho[:b]), c.MoveMode.KeepAnchor); w.veio.setTextCursor(c); w.veio.setFocus()
def iguais():
    return (w.veio.texto() == doc.estado.texto == w.veio.espelho and w._arrasto is None and not w.recebendo and not w.veio.lupa.isVisible()
            and all(getattr(w, l).isVisible() == bool(doc.estado.lado(l)) and [r.property("id_card") for r in getattr(w, l).recortes] == [c.id for c in doc.estado.lado(l)] for l in j.LADOS))
def conferir(nome, cond):
    global ok
    if cond and iguais(): ok += 1
    else: falhas.append(nome); print("FALHA", nome, repr(doc.estado.texto[:60]), [c.texto[:12] for c in doc.estado.esquerda], [c.texto[:12] for c in doc.estado.direita], w.aviso.text(), flush=True)
def arrastar(de, para, ctrl=False, esc=False, foto=None):
    mover(de); yield 80
    botao(1); yield 80
    for k in (1, 2, 3): mover(de + QPoint(8 * k, 3 * k)); yield 60
    yield 120
    para = para() if callable(para) else para
    visto.append(w._arrasto is not None)
    if ctrl: tecla(b"Control_L", 1); yield 60
    meio = QPoint((de.x() + para.x()) // 2, (de.y() + para.y()) // 2)
    for p in (meio, para - QPoint(6, 0), para): mover(p); yield 90
    if foto: w.grab().save(f"{S}/{foto}.png"); app.primaryScreen().grabWindow(0).save(f"{S}/{foto}_tela.png")
    if esc: tecla(b"Escape", 1); tecla(b"Escape", 0); yield 150
    botao(0); yield 250
    if ctrl: tecla(b"Control_L", 0); yield 60
visto = []
def roteiro():
    yield 800
    for ciclo in range(CICLOS):
        f = (lambda n: n if ciclo == 0 else None)
        base = doc.estado; assert base.texto == TEXTO and not base.esquerda and not base.direita
        selecionar(5, 10); yield 50
        yield from arrastar(no_texto(7), lambda: na_coluna("direita"), foto=f("real_coluna"))
        conferir("trecho -> coluna oculta", doc.estado.texto == TEXTO[:5] + TEXTO[10:] and [c.texto for c in doc.estado.direita] == ["beta "] and doc.total_desfazer == 1)
        selecionar(0, 4); yield 50
        yield from arrastar(no_texto(2), lambda: na_coluna("esquerda"), ctrl=True)
        conferir("copiar com Ctrl", doc.estado.texto == TEXTO[:5] + TEXTO[10:] and [c.texto for c in doc.estado.esquerda] == ["alfa"])
        a, b = doc.estado.esquerda[0].id, doc.estado.direita[0].id
        yield from arrastar(faixa(a), lambda: na_coluna("direita", fim=True))
        conferir("card -> outra coluna, no fim", [c.id for c in doc.estado.direita] == [b, a] and not doc.estado.esquerda)
        yield from arrastar(faixa(a), lambda: na_coluna("direita"))
        conferir("reordenar", [c.id for c in doc.estado.direita] == [a, b])
        antes = doc.estado
        yield from arrastar(faixa(a), lambda: no_texto(3), esc=True)
        conferir("Esc cancela", doc.estado is antes)
        yield from arrastar(faixa(b), lambda: no_texto(5), foto=f("real_texto"))
        conferir("card -> texto", doc.estado.texto.count("beta ") == 1 and [c.id for c in doc.estado.direita] == [a])
        t1 = doc.estado.texto; selecionar(0, 5); yield 50
        yield from arrastar(no_texto(2), lambda: no_texto(t1.index("\n") + 1))
        conferir("texto -> texto", doc.estado.texto != t1 and sorted(doc.estado.texto) == sorted(t1))
        yield from arrastar(faixa(a), lambda: no_texto(0))
        conferir("ultimo card -> texto: colunas somem", not doc.estado.direita and not doc.estado.esquerda)
        n = doc.total_desfazer; final = doc.estado
        while doc.total_desfazer: w.desfazer()
        conferir(f"desfazer tudo ({n} passos)", n == 7 and doc.estado == base)
        while doc.total_refazer: w.refazer()
        conferir("refazer tudo", doc.estado == final)
        while doc.total_desfazer: w.desfazer()
        yield 50
    print(f"{ok} verificacoes certas, {len(falhas)} falhas, em {CICLOS} ciclos | arrastes reais iniciados: {sum(visto)} de {len(visto)}", flush=True)
    botao(0); w.acao_sair.trigger(); app.exit(1 if falhas else 0)
g = roteiro()
def passo():
    try: QTimer.singleShot(next(g), passo)
    except StopIteration: pass
    except Exception:
        import traceback; traceback.print_exc(); botao(0); app.exit(2)
QTimer.singleShot(0, passo)
sys.exit(app.exec())
