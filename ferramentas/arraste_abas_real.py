"""Arraste REAL (Qt/X11 com XTest, só dentro do Xephyr): texto entre a mesa e um arquivo de apoio aberto ao lado,
e abas levadas de um painel para o outro (um embaixo do outro).

Pega o que os testes não pegam: o laço do Qt durante o arraste (drag.exec) e o layout mudando no meio dele. Em
13/12, soltar todo o roteiro num arquivo de apoio derrubava o app (o lado era empurrado pelas colunas da mesa)."""
import ctypes, os, sys, tempfile
from pathlib import Path
assert os.environ["DISPLAY"] == ":97", "so no Xephyr"

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication
from evr.aparencia import Preferencias
from evr.controle_projetos import ControleProjetos
from evr.projetos import Biblioteca
X, T = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p; X.XOpenDisplay.argtypes = [ctypes.c_char_p]
X.XFlush.argtypes = [ctypes.c_void_p]
T.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
T.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
D = X.XOpenDisplay(b":97"); assert D
def mover(p): T.XTestFakeMotionEvent(D, -1, p.x(), p.y(), 0); X.XFlush(D)
def botao(v): T.XTestFakeButtonEvent(D, 1, v, 0); X.XFlush(D)

TEXTO = "linha um com texto\nlinha dois com texto\nlinha tres"
base = Path(tempfile.mkdtemp())
(base / "fora").mkdir()
(base / "fora" / "apoio.md").write_text("apoio\n")
app = QApplication([]); app.setStyle("Fusion")
c = ControleProjetos(Biblioteca(base / "app"), Preferencias())
w = c.iniciar(); w.setGeometry(0, 0, 1400, 850); w.show(); w.activateWindow()
c.trazer([base / "fora" / "apoio.md"])
c.abrir_ao_lado("apoio.md")
editor, v = c.lado.ativa().pagina, c.janela.veio
falhas, ok = [], 0

def conferir(nome, cond, detalhe=""):
    global ok
    if cond: ok += 1
    else: falhas.append(nome); print("FALHA", nome, detalhe, flush=True)

def arrastar(ate):
    v.setFocus(); v.selectAll()
    yield 300
    cur = QTextCursor(v.document()); cur.setPosition(3); r = v.cursorRect(cur)
    ini = v.viewport().mapToGlobal(QPoint(r.left() + 2, r.center().y()))
    mover(ini); yield 150
    botao(True); yield 150
    for i in range(1, 21):
        mover(ini + (ate() - ini) * i / 20); yield 40
    botao(False); yield 800

def arrastar_aba(nome, ate):
    grupo = c._grupo_de(nome)
    r = grupo.barra.tabRect(grupo.indice(nome))
    ini = grupo.barra.mapToGlobal(r.center())
    mover(ini); yield 150
    botao(True); yield 150
    for i in range(1, 21):
        mover(ini + (ate() - ini) * i / 20); yield 40
    botao(False); yield 800

def passos():
    for rodada in range(3):                              # a falha de 13/12 vinha em toda rodada
        c.janela._executar(lambda: c.janela.documento.substituir(0, len(c.janela.documento.estado.texto), TEXTO))
        editor.setPlainText("apoio\n")
        yield 300
        # O ponto é lido durante o arraste, com as colunas da mesa já abertas.
        yield from arrastar(lambda: editor.viewport().mapToGlobal(QPoint(editor.viewport().width() // 2, 200)))
        conferir(f"{rodada}: saiu do roteiro", c.janela.documento.estado.texto == "", repr(c.janela.documento.estado.texto))
        conferir(f"{rodada}: chegou ao apoio", TEXTO in editor.toPlainText(), repr(editor.toPlainText()))
    # Para fora da janela: sempre cópia, o roteiro fica como está.
    c.janela._executar(lambda: c.janela.documento.substituir(0, len(c.janela.documento.estado.texto), TEXTO))
    yield from arrastar(lambda: QPoint(1395, 845))
    conferir("fora da janela: copia", c.janela.documento.estado.texto == TEXTO)

    # Abas entre painéis, um embaixo do outro: de cima para baixo e de volta; o painel vazio continua aberto.
    from evr import controle_projetos as cp
    c.orientar_divisao(cp.EMPILHADO)
    c.mover_de_lado("apoio.md")                          # sobe para o painel principal
    yield 400
    conferir("painel de baixo vazio e aberto", not c.lado.isHidden() and not c.lado.abas)
    embaixo = lambda: c.lado.mapToGlobal(QPoint(c.lado.width() // 2, c.lado.height() // 2))   # noqa: E731
    yield from arrastar_aba("apoio.md", embaixo)
    conferir("aba desceu", c._grupo_de("apoio.md") is c.lado, str(c._grupo_de("apoio.md")))
    conferir("em cima ficou só o roteiro", [a.nome for a in c.area.abas] == ["roteiro.md"])
    em_cima = lambda: c.area.barra.mapToGlobal(QPoint(c.area.barra.width() - 40, 10))   # noqa: E731
    yield from arrastar_aba("apoio.md", em_cima)
    conferir("aba subiu", c._grupo_de("apoio.md") is c.area)
    conferir("embaixo continua aberto, vazio", not c.lado.isHidden() and not c.lado.abas)
    # E o texto, com os painéis empilhados: do roteiro para o arquivo de apoio embaixo.
    c.mover_de_lado("apoio.md")
    c.janela._executar(lambda: c.janela.documento.substituir(0, len(c.janela.documento.estado.texto), TEXTO))
    editor.setPlainText("apoio\n")
    yield 300
    yield from arrastar(lambda: editor.viewport().mapToGlobal(QPoint(editor.viewport().width() // 2, 40)))
    conferir("empilhado: saiu do roteiro", c.janela.documento.estado.texto == "")
    conferir("empilhado: chegou ao apoio", TEXTO in editor.toPlainText())

    # O roteiro também muda de painel: desce, recebe e manda texto de lá, e sobe de novo.
    c.mover_de_lado("apoio.md")                          # apoio em cima, com o roteiro
    yield 300
    yield from arrastar_aba("roteiro.md", embaixo)
    conferir("roteiro desceu", c._grupo_de("roteiro.md") is c.lado and c.lado.ativa().pagina is c.janela.divisor)
    c.area.barra.setCurrentIndex(c.area.indice("apoio.md"))
    c.janela._executar(lambda: c.janela.documento.substituir(0, len(c.janela.documento.estado.texto), TEXTO))
    editor.setPlainText("apoio\n")
    yield 400
    yield from arrastar(lambda: editor.viewport().mapToGlobal(QPoint(editor.viewport().width() // 2, 40)))
    conferir("mesa embaixo: saiu do roteiro", c.janela.documento.estado.texto == "")
    conferir("mesa embaixo: chegou ao apoio em cima", TEXTO in editor.toPlainText())
    yield from arrastar_aba("roteiro.md", em_cima)
    conferir("roteiro subiu", c._grupo_de("roteiro.md") is c.area and not c.lado.abas)
    print(f"{ok} ok, {len(falhas)} falha(s)", flush=True)
    app.exit(1 if falhas else 0)

g = passos()
def seguir():
    try: QTimer.singleShot(next(g), seguir)
    except StopIteration: pass
QTimer.singleShot(800, seguir)
QTimer.singleShot(90000, lambda: app.exit(2))
codigo = app.exec()
c.salvamento.finalizar(); c._desativar()
sys.exit(codigo)
