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
BASE = Estado(TEXTO, (Card("c", "primeiro segundo terceiro"),))
w = j.Janela(Documento(BASE)); w.setGeometry(0, 0, 1400, 850); w.show(); w.activateWindow()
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
def campo(id_): return (w.esquerda.recorte(id_) or w.direita.recorte(id_)).campo
def no_card(id_, pos):
    ed = campo(id_); c = QTextCursor(ed.document()); c.setPosition(pos); r = ed.cursorRect(c)
    return ed.viewport().mapToGlobal(QPoint(r.left() + 2, r.center().y()))
def sel_card(id_, a, b):
    ed = campo(id_); c = ed.textCursor(); c.setPosition(a); c.setPosition(b, c.MoveMode.KeepAnchor); ed.setTextCursor(c); ed.setFocus()
def abaixo(id_):
    r = w.esquerda.recorte(id_); return r.mapToGlobal(QPoint(80, r.height() + 60))
def textos(l): return [c.texto for c in doc.estado.lado(l)]
def roteiro():
    yield 800
    for ciclo in range(CICLOS):
        f = (lambda n: n if ciclo == 0 else None)
        assert doc.estado == BASE
        sel_card("c", 9, 17); yield 80
        yield from arrastar(no_card("c", 12), lambda: abaixo("c"), foto=f("real_extrair"))
        conferir("trecho -> novo card na mesma coluna", textos("esquerda") == ["primeiro terceiro", "segundo "] and doc.total_desfazer == 1)
        sel_card("c", 9, 17); yield 80
        yield from arrastar(no_card("c", 11), lambda: na_coluna("direita"), ctrl=True)
        conferir("copiar trecho -> coluna oculta", textos("esquerda") == ["primeiro terceiro", "segundo "] and textos("direita") == ["terceiro"])
        antes = doc.estado; sel_card("c", 0, 8); yield 80
        yield from arrastar(no_card("c", 2), lambda: no_card("c", 15))
        conferir("soltar no proprio card nao muda nada", doc.estado is antes)
        sel_card("c", 0, 9); yield 80
        yield from arrastar(no_card("c", 2), lambda: no_texto(5))
        conferir("trecho -> roteiro", doc.estado.texto == TEXTO[:5] + "primeiro " + TEXTO[5:] and textos("esquerda")[0] == "terceiro")
        antes = doc.estado; sel_card("c", 0, 4); yield 80
        yield from arrastar(no_card("c", 2), lambda: no_texto(0), esc=True)
        conferir("Esc cancela", doc.estado is antes)
        sel_card("c", 0, 8); yield 80
        yield from arrastar(no_card("c", 3), lambda: na_coluna("direita", fim=True))
        conferir("texto inteiro move o card", [c.id for c in doc.estado.direita][-1] == "c" and textos("esquerda") == ["segundo "])
        n, final = doc.total_desfazer, doc.estado
        while doc.total_desfazer: w.desfazer()
        conferir(f"desfazer tudo ({n} passos)", n == 4 and doc.estado == BASE)
        while doc.total_refazer: w.refazer()
        conferir("refazer tudo", doc.estado == final)
        while doc.total_desfazer: w.desfazer()
        yield 100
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
