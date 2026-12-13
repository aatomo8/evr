"""Peças visuais do arraste: a imagem que acompanha o mouse, a lupa e a rolagem perto das bordas."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QMimeData, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPixmap, QPolygonF, QRegion
from PySide6.QtWidgets import QScrollBar, QTextEdit, QWidget

from evr import visual
from evr.documento import Estado

TIPO = "application/x-evr-arrasto"
LARGURA_IMAGEM, ALTURA_IMAGEM = 260, 64
DESLOCAMENTO_IMAGEM = 12                 # ao lado do mouse, para não cobrir o ponto de inserção


@dataclass(frozen=True)
class Arrasto:
    """O que está sendo arrastado: um card inteiro (`id_card`) ou o trecho de `inicio` a `fim`, que vem do card
    `card_do_trecho` ou, sem ele, do roteiro.

    O que vale dentro do EVR fica aqui (posições, card, estado), e o QMimeData leva o código deste arraste. Ele leva
    também o texto puro, para soltar num arquivo de apoio ou em outro programa. A mesa só reconhece os próprios
    arrastes pelo código; o texto e os cards dela não recebem nada por conta própria do Qt.
    """
    estado: Estado                       # o documento no início: se ele mudar durante o arraste, nada é feito
    texto: str
    id_card: str | None = None
    card_do_trecho: str | None = None
    inicio: int = 0
    fim: int = 0
    codigo: bytes = field(default_factory=lambda: uuid.uuid4().hex.encode())

    def dados(self) -> QMimeData:
        dados = QMimeData()
        dados.setData(TIPO, self.codigo)
        dados.setText(self.texto)
        return dados

    def corresponde(self, dados: QMimeData) -> bool:
        return dados.hasFormat(TIPO) and dados.data(TIPO).data() == self.codigo


def imagem(texto: str, tema: visual.Tema, escala: float) -> QPixmap:
    """O começo do texto em um recorte de papel: um trecho já parece um card enquanto é arrastado."""
    largura, altura, corte = LARGURA_IMAGEM, ALTURA_IMAGEM, 14
    pix = QPixmap(round(largura * escala), round(altura * escala))
    pix.setDevicePixelRatio(escala)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(tema.foco), 2))
    p.setBrush(QColor(tema.papeis[""]))
    p.drawPolygon(QPolygonF([QPointF(1, 1), QPointF(largura - corte, 1), QPointF(largura - 1, corte),
                             QPointF(largura - 1, altura - 1), QPointF(1, altura - 1)]))
    p.setFont(visual.fonte(visual.LEITURA, 11))
    p.setPen(QColor(tema.tinta))
    comeco = " ".join(texto[:200].split())               # não processa um card enorme inteiro
    p.drawText(QRectF(12, 0, largura - 12 - corte, altura), Qt.AlignLeft | Qt.AlignVCenter,
               QFontMetrics(p.font()).elidedText(comeco, Qt.ElideRight, largura - 12 - corte))
    p.end()
    return pix


class Lupa(QWidget):
    """Como no PMT: amplia o texto em volta do ponto de inserção e aparece acima dele durante o arraste."""

    AUMENTO = 2.0

    def __init__(self, editor: QTextEdit):
        super().__init__(editor)                         # fora do viewport: não aparece na própria imagem
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedSize(320, 76)
        self._imagem = QPixmap()
        self._x = self._altura = 0.0
        self._tema = visual.ESCURO
        self.hide()

    def mostrar(self, cursor: QRect, tema: visual.Tema) -> None:
        """`cursor`: o ponto de inserção, em coordenadas do viewport."""
        vp, escala = self.parentWidget().viewport(), self.devicePixelRatioF()
        self._tema = tema
        largura, altura = round(self.width() / self.AUMENTO), round(self.height() / self.AUMENTO)
        origem = QRect(cursor.center().x() - largura // 2, cursor.center().y() - altura // 2, largura, altura)
        self._imagem = QPixmap(round(self.width() * escala), round(self.height() * escala))
        self._imagem.setDevicePixelRatio(escala)
        self._imagem.fill(QColor(tema.pagina))
        visivel = origem.intersected(vp.rect())
        if not visivel.isEmpty():
            p = QPainter(self._imagem)
            p.scale(self.AUMENTO, self.AUMENTO)          # redesenha o texto maior, sem ampliar pixels
            p.translate(-origem.topLeft())
            vp.render(p, visivel.topLeft(), QRegion(visivel), QWidget.RenderFlag.DrawChildren)
            p.end()
        self._x = (cursor.left() - origem.left()) * self.AUMENTO
        self._altura = cursor.height() * self.AUMENTO

        centro = vp.mapTo(self.parentWidget(), QPoint(cursor.center().x(), cursor.top()))
        y = centro.y() - self.height() - 18
        if y < 0:                                        # sem espaço acima: aparece abaixo da imagem arrastada
            base = vp.mapTo(self.parentWidget(), QPoint(0, cursor.bottom())).y()
            y = base + DESLOCAMENTO_IMAGEM + ALTURA_IMAGEM + 18
        limite = max(0, self.parentWidget().width() - self.width())
        self.move(max(0, min(limite, centro.x() - self.width() // 2)), y)
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._imagem)
        meio = self.height() / 2
        p.setPen(QPen(QColor(self._tema.foco), 3))
        p.drawLine(QPointF(self._x, meio - self._altura / 2), QPointF(self._x, meio + self._altura / 2))
        p.setPen(QPen(QColor(self._tema.tinta_suave), 2))
        p.drawRect(self.rect().adjusted(1, 1, -1, -1))


class RolagemNasBordas(QTimer):
    """Rola enquanto o mouse está perto da borda, mesmo parado. Mais perto da borda, mais rápido."""

    BORDA, INTERVALO_MS = 48, 30

    def __init__(self, barra: QScrollBar, ao_rolar: Callable[[], None]):
        super().__init__(barra)
        self._barra, self._ao_rolar, self._passo = barra, ao_rolar, 0
        self.setInterval(self.INTERVALO_MS)
        self.timeout.connect(self._rolar)

    def atualizar(self, y: int, altura: int) -> None:
        if y < self.BORDA:
            self._passo = -(self.BORDA - max(0, y)) // 2
        elif y > altura - self.BORDA:
            self._passo = (self.BORDA - max(0, altura - y) + 1) // 2
        else:
            self._passo = 0
        if not self._passo:
            self.stop()
        elif not self.isActive():
            self.start()

    def _rolar(self) -> None:
        antes = self._barra.value()
        self._barra.setValue(antes + self._passo)
        if self._barra.value() != antes:
            self._ao_rolar()                             # a marca acompanha o texto que passa sob o mouse
