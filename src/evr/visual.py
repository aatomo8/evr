"""A parte visual do EVR: temas, fontes, a página no centro e as colunas de cards. A janela (janela.py) herda de
TelaBase e liga tudo ao documento. Os dados de exemplo daqui só aparecem na TelaBase usada sozinha.

Abre sempre em tela cheia. F11 sai da tela cheia ou volta a ela; Ctrl+Q fecha.

Usa apenas QtCore, QtGui e QtWidgets (veja docs/INTERFACE.md).
"""

from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QActionGroup, QColor, QFont, QFontDatabase, QFontMetrics, QFontMetricsF,
                           QGuiApplication, QKeySequence,
                           QPainter, QPen, QPolygonF, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextLayout, QTextOption)
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QMenuBar, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter, QSplitterHandle,
                               QTextEdit, QVBoxLayout, QWidget)

PASTA_FONTES = Path(__file__).resolve().parent / "fontes"
LEITURA = "Literata"
INTERFACE = "Atkinson Hyperlegible Next"

MARGEM_PAGINA = 56
MINIMO_VEIO, MINIMO_LADO = 320, 160
LARGURA_SOLTAR = 200                     # coluna vazia que aparece só durante um arraste
CENTRAL_PADRAO = 1 / 3                   # com as duas colunas, três partes iguais (como no PMT)
CENTRAL_MIN, CENTRAL_MAX = 0.15, 0.9


# ====================================================================== aparência

@dataclass(frozen=True)
class Tema:
    mesa: str
    malha: str
    na_mesa: str                         # texto e foco sobre a mesa
    na_mesa_suave: str
    sombra: str
    pagina: str
    tinta: str
    tinta_suave: str
    foco: str                            # contorno do card em foco
    selecao: str
    papeis: dict[str, str]               # "" = papel do card; as outras, fundo dos trechos com etiqueta no texto
    faixas: dict[str, str]               # cor da etiqueta na faixa do card; nunca indica o lado


CLARO = Tema(
    mesa="#2f5d50", malha="#376758", na_mesa="#f1f7f4", na_mesa_suave="#c9ddd4", sombra="#1f4439",
    pagina="#f6f9f7", tinta="#18302b", tinta_suave="#536861", foco="#a3284f",
    selecao="#86c9ae",
    papeis={"": "#e9efec", "Etiqueta A": "#cfe0f0", "Etiqueta B": "#f3d3dc", "Etiqueta C": "#f3e6a8"},
    faixas={"Etiqueta A": "#3d7cc0", "Etiqueta B": "#c2456b", "Etiqueta C": "#b8961c"})

ESCURO = Tema(
    mesa="#10231d", malha="#173028", na_mesa="#e2ece7", na_mesa_suave="#9fb8ad", sombra="#081410",
    pagina="#1d322b", tinta="#e2ece7", tinta_suave="#a6bab1", foco="#f08fab",
    selecao="#3b6858",
    papeis={"": "#34483f", "Etiqueta A": "#2d475e", "Etiqueta B": "#5b3643", "Etiqueta C": "#544b22"},
    faixas={"Etiqueta A": "#6fa8dc", "Etiqueta B": "#e07a9b", "Etiqueta C": "#d9c25a"})


TEMAS = {"claro": "&Claro", "sistema": "&Sistema", "escuro": "&Escuro"}       # na ordem do menu
TEMA_INICIAL = "escuro"


def sistema_claro() -> bool:
    """Se o computador informa a cor clara. Se não informar, vale o escuro, que é o padrão do EVR."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light


def resolver_tema(escolha: str) -> Tema:
    """"sistema" acompanha o computador."""
    if escolha == "sistema":
        return CLARO if sistema_claro() else ESCURO
    return CLARO if escolha == "claro" else ESCURO


def fonte(familia: str, tamanho: float, peso: int = 400) -> QFont:
    f = QFont(familia)
    f.setPointSizeF(tamanho)
    f.setWeight(QFont.Weight(peso))
    f.setVariableAxis(QFont.Tag("wght"), peso)        # peso real da fonte variável, e não negrito simulado
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


OPACIDADE_BARRA_FORMATO = 0.85             # o fundo deixa ver um pouco do texto; os botões ficam nítidos
ESPERA_BARRA_MS = 700                      # soltou e não mexeu o mouse: a BarraFormato aparece mesmo assim
MOVIMENTO_BARRA = 4                        # pixels na vertical para o movimento escolher o lado


def _rgba(cor: str, opacidade: float) -> str:
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {round(opacidade * 255)})"


def estilo(t: Tema) -> str:
    return f"""
        QMenuBar {{ background: {t.sombra}; color: {t.na_mesa}; padding: 2px 14px; }}
        QMenuBar::item {{ background: transparent; padding: 6px 10px; }}
        QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {t.mesa}; }}
        QMenu {{ background: {t.pagina}; color: {t.tinta}; border: 1px solid {t.sombra}; padding: 5px 0; }}
        QMenu::item {{ padding: 6px 28px 6px 32px; }}
        QMenu::indicator {{ width: 8px; height: 8px; left: 12px; }}
        QMenu::indicator:checked {{ background: {t.tinta}; }}
        QMenu::item:selected {{ background: {t.selecao}; }}
        QMenu::item:disabled {{ color: {t.tinta_suave}; background: transparent; }}
        QMenu::separator {{ height: 1px; background: {t.papeis[""]}; margin: 5px 0; }}
        QMessageBox, QDialog {{ background: {t.mesa}; }}
        QDialog QCheckBox {{ color: {t.na_mesa}; }}
        QDialog QTreeWidget {{ background: {t.pagina}; color: {t.tinta}; border: 1px solid {t.na_mesa_suave}; outline: 0;
            selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        QDialog QTreeWidget::item {{ padding: 5px 4px; }}
        QDialog QTreeWidget::item:disabled {{ color: {t.tinta_suave}; }}
        QDialog QHeaderView::section {{ background: {t.sombra}; color: {t.na_mesa}; border: none; padding: 5px 6px; }}
        QDialog QLineEdit {{ background: {t.pagina}; color: {t.tinta}; border: 1px solid {t.na_mesa_suave};
            padding: 4px 6px; selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        QLabel {{ color: {t.na_mesa}; background: transparent; }}
        QDialog QComboBox {{ background: {t.pagina}; color: {t.tinta}; border: 1px solid {t.na_mesa_suave};
            padding: 3px 8px; }}
        QDialog QComboBox QAbstractItemView {{ background: {t.pagina}; color: {t.tinta};
            selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        QDialog QLineEdit[erro="true"] {{ border: 2px solid {t.foco}; }}
        QLabel#aviso_metadados {{ color: {t.na_mesa}; font-weight: 600; }}
        #barra_edicao QLabel {{ color: {t.na_mesa_suave}; padding: 0 6px; }}
        #barra_edicao QToolButton {{ color: {t.na_mesa_suave}; background: transparent; border: none;
            padding: 3px 9px; }}
        #barra_edicao QToolButton:hover {{ color: {t.na_mesa}; background: {t.malha}; }}
        #barra_edicao QToolButton:pressed, #barra_edicao QToolButton:open {{ color: {t.na_mesa}; background: {t.sombra}; }}
        #barra_edicao QToolButton::menu-indicator {{ image: none; width: 0; }}
        #barra_edicao QToolButton#negrito {{ padding: 1px 9px; }}
        #barra_edicao QToolButton#negrito:checked, #barra_edicao QToolButton#espacos:checked {{
            color: {t.mesa}; background: {t.na_mesa}; }}
        #barra_edicao QFrame#divisa {{ background: {t.malha}; }}
        QLabel[suave="true"] {{ color: {t.na_mesa_suave}; }}
        #barra_localizar QLineEdit {{ background: {t.pagina}; color: {t.tinta}; border: 1px solid {t.na_mesa_suave};
            padding: 3px 6px; selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        #barra_localizar QPushButton {{ color: {t.na_mesa}; background: transparent; border: 1px solid {t.malha};
            padding: 3px 10px; }}
        #barra_localizar QPushButton:hover {{ background: {t.malha}; }}
        QDialog QFrame#detalhes {{ background: {t.pagina}; border: 1px solid {t.na_mesa_suave}; }}
        #detalhes QLabel {{ color: {t.tinta}; }}
        #detalhes QLabel[suave="true"] {{ color: {t.tinta_suave}; }}
        #detalhes QLabel#nome_projeto {{ font-size: 19px; font-weight: 600; }}
        #detalhes QLabel#selo {{ color: {t.tinta}; background: {t.selecao}; padding: 2px 8px; }}
        #detalhes QFrame#separador {{ background: {t.selecao}; border: none; }}
        #detalhes QPushButton {{ color: {t.tinta}; text-align: left; padding: 6px 10px; }}
        #detalhes QPushButton:hover {{ background: {t.selecao}; }}
        #detalhes QPushButton:focus {{ border-color: {t.tinta}; }}
        #detalhes QPushButton:disabled {{ color: {t.tinta_suave}; }}
        #detalhes QPushButton[principal="true"] {{ color: {t.pagina}; background: {t.tinta}; font-weight: 600;
            text-align: center; padding: 8px 10px; }}
        #detalhes QPushButton[principal="true"]:hover {{ background: {t.tinta_suave}; }}
        #detalhes QPushButton[principal="true"]:disabled {{ color: {t.pagina}; background: {t.selecao}; }}
        #detalhes QPushButton[perigo="true"] {{ color: {t.foco}; }}
        #detalhes QPushButton[perigo="true"]:disabled {{ color: {t.tinta_suave}; }}
        QWidget#barra_lateral {{ background: {t.sombra}; }}
        #barra_lateral QComboBox {{ background: {t.mesa}; color: {t.na_mesa}; border: 1px solid {t.malha};
            padding: 6px 10px; font-weight: 600; }}
        #barra_lateral QComboBox QAbstractItemView {{ background: {t.pagina}; color: {t.tinta};
            selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        #barra_lateral QTreeWidget {{ background: transparent; color: {t.na_mesa}; border: none; outline: 0; }}
        #barra_lateral QTreeWidget::item {{ padding: 4px 2px; }}
        #barra_lateral QTreeWidget::item:hover {{ background: {t.mesa}; }}
        #barra_lateral QTreeWidget::item:selected {{ background: {t.malha}; color: {t.na_mesa}; }}
        #barra_lateral QLabel {{ color: {t.na_mesa_suave}; }}
        #barra_lateral QLabel#titulo_arquivos {{ letter-spacing: 1px; padding: 4px 4px 0; }}
        QTabBar#abas {{ background: transparent; }}
        QTabBar#abas {{ background: transparent; color: {t.na_mesa}; }}
        QTabBar#abas::tab {{ background: transparent; border: none; padding: 7px 14px; margin-right: 2px; }}
        QTabBar#abas::tab:hover {{ background: {t.sombra}; }}
        QTabBar#abas::tab:selected {{ background: {t.pagina}; }}
        QSplitter#divisor_grupos::handle {{ background: transparent; }}
        QSplitter#divisor_grupos::handle:hover {{ background: {t.sombra}; }}
        QLabel#grupo_vazio {{ color: {t.na_mesa_suave}; background: {t.pagina}; }}
        #area_lado[recebendo="true"] QLabel#grupo_vazio, #area_abas[recebendo="true"] QTabBar#abas {{
            background: {t.sombra}; }}
        QPlainTextEdit#editor_texto {{ background: {t.pagina}; color: {t.tinta}; border: none; }}
        QLabel#titulo_outro {{ font-size: 20px; font-weight: 600; }}
        #barra_lateral QToolButton {{ color: {t.na_mesa_suave}; background: transparent; border: none;
            padding: 2px 6px; font-weight: 600; }}
        #barra_lateral QToolButton:hover {{ color: {t.na_mesa}; background: {t.mesa}; }}
        #barra_lateral QTreeWidget {{ qproperty-corRoteiro: {t.foco}; }}
        #barra_lateral QLineEdit#campo_nome {{ background: {t.mesa}; color: {t.na_mesa}; border: 1px solid {t.na_mesa_suave};
            border-radius: 4px; padding: 4px 6px; }}
        #barra_lateral QLabel#rotulo_campo {{ color: {t.na_mesa_suave}; font-size: 11px; }}
        #titulo_roteiro {{ padding: 0 14px; }}
        #aviso {{ padding: 0 6px; }}
        QLabel#aviso[alerta="true"] {{ color: {t.foco}; font-weight: 600; }}
        QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
        QPushButton {{
            color: {t.na_mesa}; background: transparent; border: 2px solid transparent; padding: 5px 9px; }}
        QPushButton:hover {{ background: {t.malha}; }}
        QPushButton:pressed {{ background: {t.sombra}; }}
        QPushButton:focus {{ border-color: {t.na_mesa}; }}
        QPushButton:disabled {{ color: {t.na_mesa_suave}; }}
        QTextEdit {{ background: {t.pagina}; color: {t.tinta}; border: none;
            selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        QPlainTextEdit {{ background: transparent; color: {t.tinta}; border: none;
            selection-background-color: {t.selecao}; selection-color: {t.tinta}; }}
        #ampliar {{ color: {t.tinta}; padding: 1px 5px; }}
        #ampliar:hover {{ background: {t.selecao}; }}
        #ampliar:focus {{ border-color: {t.tinta}; }}
        #marca {{ background: {t.foco}; }}
        #barra_formato {{ background: {_rgba(t.tinta, OPACIDADE_BARRA_FORMATO)}; }}
        #barra_formato QPushButton {{ color: {t.pagina}; }}
        #barra_formato QPushButton:hover {{ background: {t.tinta_suave}; }}
        #barra_formato QPushButton:focus {{ border-color: {t.pagina}; }}
        #barra_formato QPushButton:checked {{ background: {t.pagina}; color: {t.tinta}; }}
        #barra_formato QPushButton#estilo_marca {{ border-bottom: 3px solid #e8b923; }}
        #barra_formato QFrame#divisa_formato {{ background: {t.tinta_suave}; }}
        QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
        QScrollBar::handle:vertical {{ background: {t.na_mesa_suave}; min-height: 36px; margin: 0 2px; }}
        QTextEdit QScrollBar::handle:vertical, QPlainTextEdit QScrollBar::handle:vertical {{ background: {t.tinta_suave}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """


# ====================================================================== conteúdo de exemplo (neutro)

_PALAVRAS = ("lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et "
             "dolore magna aliqua enim ad minim veniam quis nostrud exercitation ullamco laboris nisi aliquip ex ea "
             "commodo consequat duis aute irure in reprehenderit voluptate velit esse cillum").split()


def _texto(rnd: random.Random, frases: int) -> str:
    partes = []
    for _ in range(frases):
        palavras = rnd.choices(_PALAVRAS, k=rnd.randint(7, 16))
        partes.append(" ".join(palavras).capitalize() + ".")
    return " ".join(partes)


def roteiro_exemplo() -> list[tuple[str, str]]:
    """Pares (tipo, texto). O tipo é "titulo", "" ou o nome de uma etiqueta."""
    rnd = random.Random(7)
    partes: list[tuple[str, str]] = []
    for secao in range(4):
        partes.append(("titulo", "Título da seção"))
        partes += [("", _texto(rnd, 4)), ("Etiqueta A" if secao == 0 else "", _texto(rnd, 3)), ("", _texto(rnd, 4))]
    return partes


def cards_exemplo() -> dict[str, list[tuple[str, str]]]:
    """Por lado, pares (etiqueta, texto). As mesmas cores aparecem dos dois lados, e há textos enormes."""
    rnd = random.Random(3)
    enorme = "\n\n".join(_texto(rnd, 6) for _ in range(60))       # cerca de 4 mil palavras
    return {
        "esquerda": [("Etiqueta C", _texto(rnd, 2)), ("Etiqueta A", enorme), ("", _texto(rnd, 1)),
                     ("", _texto(rnd, 2))],
        "direita": [("", _texto(rnd, 3)), ("Etiqueta B", _texto(rnd, 1)), ("Etiqueta C", _texto(rnd, 60))],
    }


# ====================================================================== recortes

class TextoCard(QPlainTextEdit):
    """O texto de um card, com rolagem própria.

    A roda do mouse só rola o card em foco; sobre os outros, rola a lista. Sem isso, um card longo prenderia a
    rolagem no meio da lista. No fim do card em foco, a lista também não se move, para não dar um salto.
    """

    foco_mudou = Signal()

    def __init__(self, texto: str):
        super().__init__()
        self.setFont(fonte(LEITURA, 11))
        self.document().setDocumentMargin(0)
        self.setUndoRedoEnabled(False)
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.setFocusPolicy(Qt.StrongFocus)              # a roda do mouse, sozinha, não dá foco
        self.setPlainText(texto)
        self.setAcceptDrops(False)                       # quem recebe é a coluna
        self.viewport().setAcceptDrops(False)

    def wheelEvent(self, e):
        if self.hasFocus() and self.verticalScrollBar().maximum() > 0:
            super().wheelEvent(e)
            e.accept()
        else:
            e.ignore()

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.foco_mudou.emit()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.foco_mudou.emit()


class Recorte(QWidget):
    """Um card: papel com um canto cortado. O texto longo rola dentro dele, e "Ampliar" usa a altura do lado.

    Arrastar o texto o seleciona. Para mover o card, há a faixa com pontos (ou qualquer parte fora do texto).
    """

    CORTE, SOMBRA, FAIXA, MAX_LINHAS = 18, 3, 26, 9
    FAIXA_ETIQUETA = 5
    CARACTERES_POR_LINHA = 200                           # folga: nenhuma linha de um card chega a tanto

    TIPO_CAMPO = TextoCard                               # a janela do editor troca pela classe dele

    ampliar_pedido = Signal()
    arrasto_pedido = Signal()

    def __init__(self, etiqueta: str, texto: str, tema: Tema):
        super().__init__()
        self.etiqueta, self.texto, self.tema = etiqueta, texto, tema
        self.altura_ampliada = 0                         # 0 = tamanho normal
        self._pressionado: QPoint | None = None
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.OpenHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.campo = self.TIPO_CAMPO(texto)
        self.campo.setAccessibleName(f"Card, {etiqueta or 'sem etiqueta'}")
        self.campo.foco_mudou.connect(self.update)
        self.botao = QPushButton("Ampliar")
        self.botao.setObjectName("ampliar")
        self.botao.setFont(fonte(INTERFACE, 9.5, 600))
        self.botao.setCursor(Qt.ArrowCursor)
        self.botao.clicked.connect(self.ampliar_pedido)
        self.botao.hide()
        rodape = QHBoxLayout()
        rodape.addStretch(1)
        rodape.addWidget(self.botao)
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(self.FAIXA, 16, 8 + self.SOMBRA, 9 + self.SOMBRA)
        self.coluna.setSpacing(7)
        self.coluna.addWidget(self.campo)
        self.coluna.addLayout(rodape)

    def aplicar_tema(self, tema: Tema) -> None:
        self.tema = tema
        self.update()

    def ampliar(self, altura: int) -> None:
        """Usa até `altura` pixels; 0 volta ao tamanho normal. A posição da leitura é mantida."""
        if altura != self.altura_ampliada:
            self.altura_ampliada = altura
            self._dispor()

    def _contar_linhas(self, limite: int) -> int:
        """Linhas que o texto ocupa, até `limite`. Mede só o começo: o custo não cresce com o tamanho do card."""
        margens = self.coluna.contentsMargins()
        largura = max(40, self.width() - margens.left() - margens.right())
        comeco = self.texto[:limite * self.CARACTERES_POR_LINHA].replace("\n", "\u2028")
        layout = QTextLayout(comeco, self.campo.font())
        layout.setTextOption(QTextOption(Qt.AlignLeft))
        total = 0
        layout.beginLayout()
        while total < limite and (linha := layout.createLine()).isValid():
            linha.setLineWidth(largura)
            total += 1
        layout.endLayout()
        return max(1, total)

    def _altura_linha(self) -> int:
        """A altura que o editor do card dá a cada linha, medida no layout dele. A da fonte não serve: o arredondamento
        muda com o sistema e a fonte, e o lineSpacing() inteiro deixava o card 1 px menor por linha (com rolagem já
        na segunda), no Windows e no Linux com algumas fontes."""
        bloco = self.campo.document().firstBlock()
        altura = self.campo.document().documentLayout().blockBoundingRect(bloco).height()
        linhas = bloco.layout().lineCount() if bloco.layout() is not None else 0
        if altura > 0 and linhas > 0:
            return math.ceil(altura / linhas - 0.001)    # todas as linhas do card têm a mesma fonte
        return math.ceil(QFontMetricsF(self.campo.font()).lineSpacing())

    def _dispor(self) -> None:
        altura_linha = self._altura_linha()
        margens = self.coluna.contentsMargins()
        longo = self._contar_linhas(self.MAX_LINHAS + 1) > self.MAX_LINHAS
        self.botao.setVisible(longo)
        self.botao.setText("Reduzir" if self.altura_ampliada and longo else "Ampliar")
        self.coluna.setSpacing(7 if longo else 0)        # o rodapé só existe nos cards longos
        extra = margens.top() + margens.bottom()
        if longo:
            extra += self.coluna.spacing() + self.botao.sizeHint().height()
        maximo = self.MAX_LINHAS
        if self.altura_ampliada:
            maximo = max(maximo, (self.altura_ampliada - extra - 2) // altura_linha)
        linhas = self._contar_linhas(maximo + 1)
        rola = linhas > maximo
        self.campo.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn if rola else Qt.ScrollBarAlwaysOff)
        self.campo.setFixedHeight(min(linhas, maximo) * altura_linha + 2)
        self.setFixedHeight(self.campo.height() + extra)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.oldSize().width() != e.size().width():
            self._dispor()

    def paintEvent(self, _e):
        t = self.tema
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(1, 1, self.width() - self.SOMBRA - 2, self.height() - self.SOMBRA - 2)
        papel = QPolygonF([area.topLeft(), QPointF(area.right() - self.CORTE, area.top()),
                           QPointF(area.right(), area.top() + self.CORTE), area.bottomRight(), area.bottomLeft()])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.sombra))
        p.drawPolygon(papel.translated(self.SOMBRA, self.SOMBRA))
        p.setBrush(QColor(t.papeis[""]))
        if self.campo.hasFocus():
            p.setPen(QPen(QColor(t.foco), 2))
        elif self.underMouse():
            p.setPen(QPen(QColor(t.tinta_suave), 1))
        p.drawPolygon(papel)
        p.setPen(Qt.NoPen)
        if self.etiqueta:                                # a etiqueta é uma faixa: o papel fica livre para as cores do card
            p.setBrush(QColor(t.faixas[self.etiqueta]))
            p.drawRect(QRectF(area.left(), area.top(), self.FAIXA_ETIQUETA, area.height()))
        p.setBrush(QColor(t.tinta_suave))
        for linha in range(3):                           # os pontos mostram por onde arrastar
            for coluna in range(2):
                p.drawEllipse(QPointF(10 + 6 * coluna, 22 + 6 * linha), 1.6, 1.6)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._pressionado = e.position().toPoint()
            self.campo.setFocus()

    def mouseMoveEvent(self, e):
        if self._pressionado is not None and (e.position().toPoint() - self._pressionado).manhattanLength() \
                >= QApplication.startDragDistance():
            self._pressionado = None
            self.arrasto_pedido.emit()

    def mouseReleaseEvent(self, _e):
        self._pressionado = None


class Lado(QWidget):
    """Uma coluna de cards. Os dois lados são iguais, e uma coluna sem cards não aparece."""

    def __init__(self, nome: str, cards: list[tuple[str, str]], tema: Tema):
        super().__init__()
        self.nome = nome
        self.recortes = [Recorte(etiqueta, texto, tema) for etiqueta, texto in cards]
        self.setMinimumWidth(MINIMO_LADO)

        lista = QWidget()
        self.itens = QVBoxLayout(lista)
        self.itens.setContentsMargins(0, 2, 6, 12)
        self.itens.setSpacing(12)
        for recorte in self.recortes:
            recorte.ampliar_pedido.connect(lambda r=recorte: self.alternar_ampliado(r))
            self.itens.addWidget(recorte)
        self.itens.addStretch(1)
        self.rolagem = QScrollArea()
        self.rolagem.setAccessibleName(f"Cards da {nome}")
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rolagem.setFocusPolicy(Qt.NoFocus)
        self.rolagem.setWidget(lista)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.rolagem)

    def alternar_ampliado(self, escolhido: Recorte) -> None:
        """Só um card por lado fica ampliado."""
        altura = 0 if escolhido.altura_ampliada else self._altura_disponivel()
        for recorte in self.recortes:
            recorte.ampliar(altura if recorte is escolhido else 0)
        # Depois que a lista se reorganizar: o card ampliado aparece inteiro; o reduzido continua à vista.
        QTimer.singleShot(0, self, lambda: self._mostrar(escolhido))

    def atualizar_lista(self) -> None:
        """A lista precisa crescer antes de rolar: com o tamanho antigo, a barra não chegaria até o card."""
        lista = self.rolagem.widget()
        lista.layout().activate()
        lista.resize(lista.width(), max(lista.minimumSizeHint().height(), self.rolagem.viewport().height()))

    def _mostrar(self, recorte: Recorte) -> None:
        self.atualizar_lista()
        if recorte.altura_ampliada:
            self.rolagem.verticalScrollBar().setValue(recorte.y() - 2)
        else:
            self.rolagem.ensureWidgetVisible(recorte, 0, 8)

    def _altura_disponivel(self) -> int:
        return max(1, self.rolagem.viewport().height() - 6)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self, self._reajustar_ampliado)

    def _reajustar_ampliado(self) -> None:
        for recorte in self.recortes:
            if recorte.altura_ampliada:
                recorte.ampliar(self._altura_disponivel())


# ====================================================================== veio principal

class BarraFormato(QFrame):
    """Aparece junto do trecho selecionado, como a Minibarra de Ferramentas do Word: formatação e guardar em um
    card.

    Com o mouse, não aparece enquanto o botão está apertado (até soltar, não se sabe onde a seleção termina). Depois
    de soltar, espera o próximo movimento: subindo, aparece acima da seleção; descendo, abaixo, na altura do mouse.
    Assim fica no caminho da mão. Parado, aparece depois de um instante. Pelo teclado, fica do lado para onde a
    seleção cresce."""

    guardar = Signal(str)                                # o lado escolhido
    formatar = Signal(str)                               # negrito, italico, sublinhado ou marca
    limpar = Signal()

    def __init__(self, editor: QTextEdit):
        super().__init__(editor.viewport())
        self.setObjectName("barra_formato")
        self.setAccessibleName("BarraFormato")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.ArrowCursor)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(3, 3, 3, 3)
        linha.setSpacing(2)
        self.botoes_estilo: dict[str, QPushButton] = {}
        for estilo, rotulo, dica in (("negrito", "N", "Negrito (Ctrl+B)"), ("italico", "I", "Itálico (Ctrl+I)"),
                                     ("sublinhado", "S", "Sublinhado (Ctrl+U)"),
                                     ("marca", "Marca", "Marca-texto (Ctrl+Shift+H)")):
            botao = QPushButton(rotulo)
            botao.setObjectName(f"estilo_{estilo}")
            botao.setCheckable(True)
            botao.setToolTip(dica)
            botao.setAccessibleName(dica.split(" (")[0])
            f = fonte(LEITURA if estilo != "marca" else INTERFACE, 11, 800 if estilo == "negrito" else 600)
            f.setItalic(estilo == "italico")
            f.setUnderline(estilo == "sublinhado")
            botao.setFont(f)
            botao.setFocusPolicy(Qt.TabFocus)            # o clique não tira a seleção do texto
            botao.clicked.connect(lambda _marcado=False, e=estilo: self.formatar.emit(e))
            linha.addWidget(botao)
            self.botoes_estilo[estilo] = botao
        limpar = QPushButton("Limpar")
        limpar.setToolTip("Limpar formatação (Ctrl+Espaço)")
        limpar.setFont(fonte(INTERFACE, 10.5, 600))
        limpar.setFocusPolicy(Qt.TabFocus)
        limpar.clicked.connect(self.limpar)
        linha.addWidget(limpar)
        divisa = QFrame()
        divisa.setObjectName("divisa_formato")
        divisa.setFixedSize(1, 18)
        linha.addWidget(divisa)
        for lado in ("esquerda", "direita"):
            botao = QPushButton(f"Guardar à {lado}")
            botao.setObjectName(f"guardar_{lado}")
            botao.setFont(fonte(INTERFACE, 10.5, 600))
            botao.setFocusPolicy(Qt.TabFocus)            # o clique não tira a seleção do texto
            botao.clicked.connect(lambda _marcado=False, l=lado: self.guardar.emit(l))
            linha.addWidget(botao)
        self.hide()


class Veio(QTextEdit):
    """O roteiro. Só para leitura nesta tela.

    QTextEdit permite ajustar o espaço entre linhas e parágrafos. A etapa 3 ainda precisa medir se ele aguenta
    roteiros longos; QPlainTextEdit costuma ser mais leve, mas oferece menos controle visual.
    """

    def __init__(self, tema: Tema):
        super().__init__()
        self.tema = tema
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setAccessibleName("Roteiro")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMinimumWidth(MINIMO_VEIO)
        self.setFont(fonte(LEITURA, 14))
        self.barra = BarraFormato(self)
        # Onde a BarraFormato aparece depois de uma seleção com o mouse (veja BarraFormato).
        self._segurando = False                  # o botão do mouse está apertado
        self._esperando_movimento: QPoint | None = None   # soltou aqui; o próximo movimento escolhe o lado
        self._barra_acima: bool | None = None    # None: pelo teclado, decide a direção da seleção
        self._barra_x: int | None = None         # o centro horizontal escolhido pelo mouse
        self._espera_barra = QTimer(self, singleShot=True, interval=ESPERA_BARRA_MS, timeout=self._mostrar_sem_mover)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)
        self._preencher()
        self.moveCursor(QTextCursor.MoveOperation.Start)       # montar o texto deixa o cursor no fim
        self.verticalScrollBar().valueChanged.connect(self._posicionar_barra)
        self.selectionChanged.connect(self._posicionar_barra)

    def eventFilter(self, objeto, e):
        """Só observa o mouse do texto para posicionar a BarraFormato; o evento segue para o editor."""
        if objeto is self.viewport():
            tipo = e.type()
            if tipo == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                self._segurando, self._esperando_movimento = True, None
                self._espera_barra.stop()
                self.barra.hide()
            elif tipo == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton:
                self._segurando = False
                self._esperando_movimento = e.position().toPoint()
                self._barra_acima = self._barra_x = None
                self._espera_barra.start()
                self.barra.hide()
            elif tipo == QEvent.MouseMove and self._esperando_movimento is not None and not e.buttons():
                ponto = e.position().toPoint()
                subiu = ponto.y() - self._esperando_movimento.y()
                if abs(subiu) >= MOVIMENTO_BARRA:
                    self._esperando_movimento = None
                    self._espera_barra.stop()
                    self._barra_acima, self._barra_x = subiu < 0, ponto.x()
                    self._posicionar_barra()
        return super().eventFilter(objeto, e)

    def mouse_liberado(self) -> None:
        """Um arraste do Qt (mover um trecho) termina sem o editor receber a soltura do botão."""
        self._segurando, self._esperando_movimento, self._barra_acima, self._barra_x = False, None, None, None
        self._espera_barra.stop()

    def _mostrar_sem_mover(self) -> None:
        self._esperando_movimento = None
        self._posicionar_barra()

    def keyPressEvent(self, e):
        # Pelo teclado, a barra volta a seguir a direção da seleção.
        self._segurando, self._esperando_movimento, self._barra_acima, self._barra_x = False, None, None, None
        self._espera_barra.stop()
        super().keyPressEvent(e)

    def _preencher(self) -> None:
        doc = self.document()
        doc.clear()
        cursor = QTextCursor(doc)
        for i, (tipo, texto) in enumerate(roteiro_exemplo()):
            bloco, letra = QTextBlockFormat(), QTextCharFormat()
            bloco.setLeftMargin(10)
            bloco.setRightMargin(10)
            if tipo == "titulo":
                letra.setFont(fonte(LEITURA, 19, 700))
                bloco.setTopMargin(0 if i == 0 else 26)
                bloco.setBottomMargin(10)
            else:
                letra.setFont(fonte(LEITURA, 14))
                bloco.setLineHeight(112, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
                bloco.setBottomMargin(16)
                if tipo:
                    bloco.setBackground(QColor(self.tema.papeis[tipo]))
            if i:
                cursor.insertBlock(bloco, letra)
            else:
                cursor.setBlockFormat(bloco)
            cursor.insertText(texto, letra)
        moldura = doc.rootFrame().frameFormat()
        moldura.setTopMargin(44)
        moldura.setBottomMargin(80)
        moldura.setLeftMargin(MARGEM_PAGINA)
        moldura.setRightMargin(MARGEM_PAGINA)
        doc.rootFrame().setFrameFormat(moldura)

    def aplicar_tema(self, tema: Tema) -> None:
        anterior, rolagem = self.textCursor(), self.verticalScrollBar().value()
        ancora, posicao = anterior.anchor(), anterior.position()
        self.tema = tema
        self._preencher()
        cursor = self.textCursor()
        cursor.setPosition(ancora)
        cursor.setPosition(posicao, QTextCursor.KeepAnchor)
        self.setTextCursor(cursor)
        self.verticalScrollBar().setValue(rolagem)
        self._posicionar_barra()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._posicionar_barra()

    def _posicionar_barra(self) -> None:
        cursor = self.textCursor()
        if not cursor.hasSelection() or self._segurando or self._esperando_movimento is not None:
            self.barra.hide()                            # sem seleção, ou o mouse ainda vai dizer onde
            return
        inicio, fim = QTextCursor(cursor), QTextCursor(cursor)
        inicio.setPosition(cursor.selectionStart())
        fim.setPosition(cursor.selectionEnd())
        topo, base = self.cursorRect(inicio), self.cursorRect(fim)
        if base.bottom() < 0 or topo.top() > self.viewport().height():
            self.barra.hide()                            # a seleção saiu da tela
            return
        self.barra.adjustSize()
        tamanho: QSize = self.barra.size()
        altura_util = self.viewport().height()
        acima, abaixo = topo.top() - tamanho.height() - 8, base.bottom() + 8
        cabe_acima, cabe_abaixo = acima >= 4, abaixo + tamanho.height() <= altura_util - 4
        # Com o mouse, o lado para onde ele se moveu depois de soltar; pelo teclado, o lado para onde a seleção
        # cresce. Sem espaço desse lado, vai para o outro.
        para_cima = self._barra_acima if self._barra_acima is not None else cursor.position() < cursor.anchor()
        if para_cima:
            y = acima if cabe_acima or not cabe_abaixo else abaixo
        else:
            y = abaixo if cabe_abaixo or not cabe_acima else acima
        y = max(4, min(y, altura_util - tamanho.height() - 4))
        if self._barra_x is not None:
            x = self._barra_x - tamanho.width() // 2     # centrada no mouse: perto de onde a mão já está
        else:
            x = (topo if para_cima else base).left()
        x = max(4, min(x, self.viewport().width() - tamanho.width() - 12))
        self.barra.move(x, y)
        self.barra.show()
        self.barra.raise_()


# ====================================================================== janela

class Alca(QSplitterHandle):
    """Divisória ao lado do veio, com uma marca visível para arrastar. Duplo clique volta ao padrão."""

    def __init__(self, orientacao: Qt.Orientation, divisor: Divisor):
        super().__init__(orientacao, divisor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip("Arraste para ajustar a largura do texto (os dois lados acompanham).\n"
                        "Duplo clique: volta ao padrão")

    def mouseDoubleClickEvent(self, _e):
        self.splitter().restaurar.emit()

    def paintEvent(self, _e):
        tema = self.splitter().tema
        p = QPainter(self)
        altura = min(64, self.height())
        p.fillRect((self.width() - 4) // 2, (self.height() - altura) // 2, 4, altura,
                   QColor(tema.na_mesa if self.underMouse() else tema.na_mesa_suave))


class Divisor(QSplitter):
    restaurar = Signal()
    largura_mudou = Signal()

    def __init__(self, tema: Tema):
        self.tema = tema
        super().__init__(Qt.Horizontal)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(22)

    def createHandle(self) -> QSplitterHandle:
        return Alca(self.orientation(), self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.largura_mudou.emit()


class TelaBase(QWidget):
    """A mesa de corte, com a página no centro e os recortes dos dois lados."""

    # A janela do editor troca estas classes pelas dele.
    TIPO_LADO, TIPO_VEIO = Lado, Veio
    recebendo = False                                    # durante um arraste, as duas colunas aparecem
    AVISO = ""

    def __init__(self, escolha_tema: str = TEMA_INICIAL, com_cards: bool = True):
        super().__init__()
        self.escolha_tema = escolha_tema
        self.tema = tema = resolver_tema(escolha_tema)
        self.setWindowTitle("EVR")
        self.resize(1440, 860)                           # tamanho ao sair da tela cheia
        self.setMinimumSize(900, 560)

        # O nome do roteiro fica na barra de título da janela e, como em tela cheia ela some, também no canto da
        # barra de menu, que já ocupa essa altura: nenhuma linha da tela é gasta com ele.
        self.titulo = QLabel("Título do roteiro")
        self.titulo.setObjectName("titulo_roteiro")
        self.titulo.setFont(fonte(INTERFACE, 11, 600))
        self.titulo.setProperty("suave", True)
        cards = cards_exemplo() if com_cards else {"esquerda": [], "direita": []}
        self.esquerda = self.TIPO_LADO("esquerda", cards["esquerda"], tema)
        self.direita = self.TIPO_LADO("direita", cards["direita"], tema)
        self.veio = self.TIPO_VEIO(tema)
        self.largura_central: float | None = None        # fração da largura com as duas colunas; None = padrão
        self._ajustando = False
        self.divisor = Divisor(tema)
        for w in (self.esquerda, self.veio, self.direita):
            self.divisor.addWidget(w)
        self.divisor.splitterMoved.connect(self._divisoria_movida)
        self.divisor.restaurar.connect(self._largura_padrao)
        self.divisor.largura_mudou.connect(self._distribuir)

        # A situação (salvo, avisos) também fica no canto do menu, e não em um rodapé: mais altura para o texto.
        self.aviso = QLabel()
        self.aviso.setObjectName("aviso")
        self.aviso.setFont(fonte(INTERFACE, 10))
        self.aviso.setProperty("suave", True)
        self.canto = QWidget()
        linha_canto = QHBoxLayout(self.canto)
        linha_canto.setContentsMargins(0, 0, 0, 0)
        linha_canto.setSpacing(0)
        linha_canto.addWidget(self.aviso)
        linha_canto.addWidget(self.titulo)
        self.mensagem = ""
        coluna = QVBoxLayout(self)
        coluna.setMenuBar(self._criar_menu())
        coluna.setContentsMargins(22, 10, 22, 10)
        coluna.setSpacing(0)
        coluna.addWidget(self.divisor, 1)
        self._avisar(self.AVISO)

        self._mostrar_lados()
        self.veio.barra.guardar.connect(self._guardar)
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._cor_do_sistema_mudou)
        self._estilizar()
        self._atualizar_menu()

    def definir_titulo(self, nome: str, janela: str) -> None:
        """O nome do roteiro no canto da barra de menu e o título da janela (que some em tela cheia)."""
        self.titulo.setText(nome)
        self.titulo.setToolTip(nome)
        self.setWindowTitle(janela)
        self._remedir_canto()

    def _remedir_canto(self) -> None:
        barra = self.layout().menuBar() if self.layout() is not None else None
        if barra is None:
            return
        self.canto.adjustSize()
        barra.setCornerWidget(self.canto, Qt.TopRightCorner)    # refaz a medida do canto para o texto novo
        barra.adjustSize()
        barra.update()

    def _guardar(self, _lado: str) -> None:
        self._avisar("Na tela de estudo, o trecho não é movido.")

    def _criar_menu(self) -> QMenuBar:
        """Itens sem ação ainda não existem: aparecem desativados."""
        barra = QMenuBar()
        barra.setFont(fonte(INTERFACE, 11, 500))
        padrao = QKeySequence.StandardKey

        def item(menu: QMenu, texto: str, atalho=None, acao=None):
            a = menu.addAction(texto)
            if atalho is not None:
                a.setShortcut(QKeySequence(atalho))
            if acao is None:
                a.setEnabled(False)
            else:
                a.triggered.connect(lambda _marcado=False: acao())
            return a

        def menu(titulo: str) -> QMenu:
            m = barra.addMenu(titulo)
            m.setFont(fonte(INTERFACE, 11))
            return m

        arquivo = menu("&Arquivo")
        self.menu_arquivo = arquivo
        self.acao_novo = item(arquivo, "&Novo roteiro", padrao.New)
        self.acao_abrir = item(arquivo, "&Abrir…", padrao.Open)
        arquivo.addSeparator()
        self.acao_salvar = item(arquivo, "&Salvar", padrao.Save)
        self.acao_salvar_como = item(arquivo, "Salvar &como…", "Ctrl+Shift+S")
        arquivo.addSeparator()
        self.acao_sair = item(arquivo, "Sai&r", "Ctrl+Q", self.close)

        editar = menu("&Editar")
        self.menu_editar = editar
        self.acao_desfazer = item(editar, "&Desfazer", padrao.Undo)
        self.acao_refazer = item(editar, "&Refazer", "Ctrl+Shift+Z")
        editar.addSeparator()
        self.acao_recortar = item(editar, "Recor&tar", padrao.Cut)
        self.acao_copiar = item(editar, "&Copiar", padrao.Copy, lambda: self._no_texto("copy"))
        self.acao_colar = item(editar, "Co&lar", padrao.Paste)
        editar.addSeparator()
        self.acao_tudo = item(editar, "&Selecionar tudo", padrao.SelectAll, lambda: self._no_texto("selectAll"))
        self.acao_localizar = item(editar, "Locali&zar…", padrao.Find)

        exibir = menu("E&xibir")
        self.menu_exibir = exibir
        self.acao_tela = item(exibir, "", "F11", self.alternar_tela_cheia)
        cor = exibir.addMenu("&Cor do tema")
        cor.setFont(exibir.font())
        self.menu_cor = cor
        grupo = QActionGroup(cor)                        # só uma opção fica marcada
        self.acoes_tema = {}
        for escolha, texto in TEMAS.items():
            acao = item(cor, texto, None, lambda e=escolha: self.escolher_tema(e))
            acao.setCheckable(True)
            acao.setChecked(escolha == self.escolha_tema)
            grupo.addAction(acao)
            self.acoes_tema[escolha] = acao

        ajuda = menu("A&juda")
        item(ajuda, "&Sobre o EVR", None, self._sobre)
        barra.setCornerWidget(self.canto, Qt.TopRightCorner)
        return barra

    @staticmethod
    def _no_texto(metodo: str) -> None:
        """Copiar e Selecionar tudo valem para o texto em foco: o roteiro ou um card."""
        campo = QApplication.focusWidget()
        if isinstance(campo, (QTextEdit, QPlainTextEdit)):
            getattr(campo, metodo)()

    def _sobre(self) -> None:
        from evr import __version__
        QMessageBox.about(self, "Sobre o EVR", f"EVR {__version__}: editor de roteiros.\n\n"
                          "Usa Qt e PySide6 (LGPLv3) e as fontes Literata e Atkinson Hyperlegible Next (OFL 1.1). "
                          "Os avisos e as licenças ficam na pasta licencas, ao lado do programa.")

    def alternar_tela_cheia(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:         # inclui mudanças feitas pelo sistema
            self._atualizar_menu()

    def _atualizar_menu(self) -> None:
        self.acao_tela.setText("Sair da &tela cheia" if self.isFullScreen() else "&Tela cheia")

    def escolher_tema(self, escolha: str) -> None:
        self.escolha_tema = escolha
        self.acoes_tema[escolha].setChecked(True)
        self._atualizar_tema()

    def _cor_do_sistema_mudou(self, _cor: Qt.ColorScheme) -> None:
        self._atualizar_tema()                           # só tem efeito na opção "sistema"

    def _atualizar_tema(self) -> None:
        tema = resolver_tema(self.escolha_tema)
        if tema is not self.tema:
            self.aplicar_tema(tema)

    def aplicar_tema(self, tema: Tema) -> None:
        self.tema = tema
        self._estilizar()
        self.veio.aplicar_tema(tema)
        for recorte in self.esquerda.recortes + self.direita.recortes:
            recorte.aplicar_tema(tema)
        self.update()

    def _estilizar(self) -> None:
        self.divisor.tema = self.tema
        self.setStyleSheet(estilo(self.tema))

    AVISO_ALERTA = False                                 # o aviso padrão pede atenção (ex.: salvamento parado)
    LARGURA_AVISO = 620

    def _avisar(self, texto: str, alerta: bool | None = None) -> None:
        """No canto do menu. Texto longo é encurtado no meio; o inteiro aparece ao passar o mouse."""
        if alerta is None:
            alerta = self.AVISO_ALERTA and texto == self.AVISO
        self.mensagem = texto
        curto = QFontMetrics(self.aviso.font()).elidedText(texto, Qt.ElideMiddle, self.LARGURA_AVISO)
        self.aviso.setText(curto)
        self.aviso.setToolTip(texto if curto != texto else "")
        if bool(self.aviso.property("alerta")) != alerta:
            self.aviso.setProperty("alerta", alerta)
            self.aviso.style().unpolish(self.aviso)
            self.aviso.style().polish(self.aviso)
        self._remedir_canto()

    # ------------------------------------------------------------------ divisão da tela (como no PMT)
    def _mostrar_lados(self) -> None:
        """Uma coluna só aparece se tiver cards; sem nenhuma, o veio ocupa a largura toda."""
        mudou = False
        for lado in (self.esquerda, self.direita):
            visivel = bool(lado.recortes) or self.recebendo
            if lado.isHidden() == visivel:
                lado.setVisible(visivel)
                mudou = True
        if mudou:
            self._distribuir()

    def _distribuir(self) -> int:
        """Aplica a proporção e devolve a largura de cada coluna. Com uma só coluna, ela mantém a largura que
        teria com as duas, e o veio fica com o resto: o texto não pula quando a outra aparece ou some."""
        lados = (self.esquerda, self.direita)
        n = sum(not lado.isHidden() for lado in lados)
        total = self.divisor.width() - n * self.divisor.handleWidth()
        central = CENTRAL_PADRAO if self.largura_central is None else self.largura_central
        maximo = (total - MINIMO_VEIO) // max(1, n)
        largura = max(MINIMO_LADO, min(maximo, round(total * (1 - central) / 2)))
        esquerda, direita = (0 if lado.isHidden() else largura if lado.recortes else min(largura, LARGURA_SOLTAR)
                             for lado in lados)
        self._ajustando = True
        self.divisor.setSizes([esquerda, max(1, total - esquerda - direita), direita])
        self._ajustando = False
        return largura

    def _divisoria_movida(self, _pos: int, indice: int) -> None:
        """Ao arrastar uma divisória, a outra acompanha, espelhada."""
        if self._ajustando:
            return
        tamanhos = self.divisor.sizes()
        total = sum(tamanhos)
        self.largura_central = self._fracao(tamanhos[0 if indice == 1 else 2], total)
        # Guarda a largura que coube de fato: senão, ao voltar do limite, o arrasto pareceria travado.
        self.largura_central = self._fracao(self._distribuir(), total)

    @staticmethod
    def _fracao(lado: int, total: int) -> float:
        return max(CENTRAL_MIN, min(CENTRAL_MAX, 1 - 2 * lado / max(1, total)))

    def _largura_padrao(self) -> None:
        self.largura_central = None
        self._distribuir()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(self.tema.mesa))
        p.setPen(QColor(self.tema.malha))
        for x in range(22, self.width(), 32):
            p.drawLine(x, 0, x, self.height())
        for y in range(22, self.height(), 32):
            p.drawLine(0, y, self.width(), y)


def carregar_fontes() -> None:
    for arquivo in sorted(PASTA_FONTES.glob("*.ttf")):
        if QFontDatabase.addApplicationFont(str(arquivo)) == -1:
            print(f"Não foi possível carregar a fonte {arquivo.name}; será usada uma do sistema.", file=sys.stderr)

