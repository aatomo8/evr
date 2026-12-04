import sys, time; sys.path.insert(0, sys.argv[1])
import estudo as e
from PySide6.QtCore import Qt, QEvent, QPoint
from PySide6.QtGui import QKeyEvent, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QTextEdit, QPlainTextEdit
app = QApplication([]); app.setStyle("Fusion"); e.carregar_fontes()
def p95(v): return sorted(v)[max(0, int(len(v) * .95) - 1)]
def pronto(w):
    w.viewport().repaint()
    for _ in range(3): app.processEvents()
for caso, texto in (("paragrafos de 80", ("palavra " * 80 + "\n") * 625), ("paragrafos de 10 mil", ("palavra " * 10000 + "\n") * 5), ("uma so linha", "palavra " * 50000)):
    for C in (QTextEdit, QPlainTextEdit):
        w = C(); w.setFont(e.fonte(e.LEITURA, 14)); w.setUndoRedoEnabled(False); w.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        w.document().setDocumentMargin(56); w.resize(1876, 950); w.show(); pronto(w); w.setPlainText(texto)
        if C is QTextEdit:
            c = QTextCursor(w.document()); c.select(QTextCursor.SelectionType.Document); f = QTextBlockFormat(); f.setLineHeight(112, 1); f.setBottomMargin(16); c.setBlockFormat(f)
        c = w.textCursor(); c.setPosition(len(texto) // 2); w.setTextCursor(c); w.ensureCursorVisible(); pronto(w)
        larg, tec = [], []
        for i in range(12):
            topo = w.cursorForPosition(QPoint(0, 0)).position(); x = time.perf_counter(); w.resize((1236, 1876)[i % 2], 950)
            c = QTextCursor(w.document()); c.setPosition(topo)          # como o EVR: mantem o trecho no topo
            if C is QTextEdit: w.verticalScrollBar().setValue(w.verticalScrollBar().value() + w.cursorRect(c).top())
            else:
                b = c.block(); w.verticalScrollBar().setValue(b.firstLineNumber() + b.layout().lineForTextPosition(c.positionInBlock()).lineNumber())
            pronto(w); larg.append((time.perf_counter() - x) * 1000)
        dif = abs(w.cursorForPosition(QPoint(0, 0)).position() - topo)
        w.setTextCursor(c)
        for _ in range(30):
            x = time.perf_counter(); app.sendEvent(w, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a")); pronto(w); tec.append((time.perf_counter() - x) * 1000)
        print(f"{caso:21} {C.__name__:15} mudar largura no meio do texto {p95(larg):6.0f} ms (topo muda {dif} caracteres) | tecla {p95(tec):6.1f} ms", flush=True); w.close()
