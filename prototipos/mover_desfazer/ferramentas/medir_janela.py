import sys, time, platform, resource, tempfile, pathlib; sys.path.insert(0, sys.argv[1])
import PySide6, janela as j, arquivo as a
from documento import Card, Documento, Estado
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication
app = QApplication([]); app.setStyle("Fusion"); j.estudo.carregar_fontes()
print(platform.python_version(), "PySide6", PySide6.__version__, app.platformName(), app.primaryScreen().size().toTuple())
def p95(v): return sorted(v)[max(0, int(len(v) * .95) - 1)]
def pronto():
    for _ in range(3): app.processEvents()
def ms(f, w):
    x = time.perf_counter(); f(); w.repaint(); pronto(); return (time.perf_counter() - x) * 1000
def digitar(w, ed, pos, n=60):
    ed.setFocus(); c = ed.textCursor(); c.setPosition(pos); ed.setTextCursor(c); pronto(); nosso, total = [], []; orig = ed._registrar
    def reg(): x = time.perf_counter(); orig(); nosso.append((time.perf_counter() - x) * 1000)
    ed._registrar = reg
    for _ in range(n):
        total.append(ms(lambda: app.sendEvent(ed, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a")), ed.viewport()))
    ed._registrar = orig; return p95(nosso), p95(total)
P = "palavra " * 80 + "\n"
def caso(nome, texto, n, enorme=""):
    cards = [[Card(f"{l}{i}", "palavra " * 60) for i in range(n // 2)] for l in "ed"]
    if enorme: cards[0].insert(0, Card("enorme", enorme))
    elif n == 0: pass
    x = time.perf_counter(); w = j.Janela(Documento(Estado(texto, *map(tuple, cards)))); w.resize(1920, 1080); w.show(); w.activateWindow(); pronto(); abrir = (time.perf_counter() - x) * 1000
    meio = len(texto) // 2; tv = digitar(w, w.veio, meio)
    tc = None
    if cards[0]:
        campo = w.esquerda.recortes[0].campo; tc = digitar(w, campo, len(campo.espelho) // 2)
    mv, d, r = [], [], []
    for _ in range(15):
        c = w.veio.textCursor(); c.setPosition(meio); c.setPosition(meio + 300, c.MoveMode.KeepAnchor); w.veio.setTextCursor(c); w.veio.setFocus(); pronto()
        mv.append(ms(lambda: w._guardar("direita"), w)); d.append(ms(w.desfazer, w)); r.append(ms(w.refazer, w)); w.desfazer(); pronto()
    ida, volta = [], []
    if enorme:
        for _ in range(5):
            w._focar("enorme"); c = w.veio.textCursor(); c.setPosition(meio); w.veio.setTextCursor(c); pronto()
            ida.append(ms(lambda: w._para_texto(copiar=False), w)); volta.append(ms(w.desfazer, w))
    div = []
    for i in range(20):
        w.largura_central = .3 + .015 * i; div.append(ms(w._distribuir, w))
    assert w.veio.texto() == w.documento.estado.texto and all(x.campo.texto() == x.texto for x in w.esquerda.recortes + w.direita.recortes)
    cartao = f"{tc[0]:.1f}/{tc[1]:.1f}" if tc else "-"
    extra = f" | card enorme -> texto {p95(ida):.0f}, desfazer {p95(volta):.0f}" if enorme else ""
    print(f"{nome:36} abrir {abrir:5.0f} | tecla EVR/total: texto {tv[0]:.1f}/{tv[1]:.1f}, card {cartao} | mover {p95(mv):.0f} desfazer {p95(d):.0f} refazer {p95(r):.0f} | divisoria {p95(div):.0f}{extra}", flush=True)
    w.close(); w.deleteLater(); pronto()
G = P * 625
caso("50 mil, sem cards", G, 0)
caso("50 mil, 10 cards", G, 10)
caso("50 mil, 200 cards", G, 200)
caso("50 mil + card de 50 mil em paragrafos", G, 10, G)
caso("paragrafos de 10 mil, 10 cards", ("palavra " * 10_000 + "\n") * 5, 10)
caso("uma so linha, 10 cards", "palavra " * 50_000, 10)
caso("card de 50 mil em uma so linha", G, 2, "palavra " * 50_000)
print("memoria maxima MB:", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
