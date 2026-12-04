# /// script
# requires-python = ">=3.12"
# dependencies = ["PySide6-Essentials==6.12.0"]
# ///
"""Etapas 3 e 4 do protótipo: o editor e os cards ligados ao documento, pelo teclado ou com o mouse.

Rodado direto, abre só o exemplo e nada é salvo. Para projetos e salvamento automático: uv run evr.py

    uv run janela.py                texto de exemplo
    uv run janela.py --vazio        roteiro vazio

Os perfis de cor ficam nas preferências deste computador (Exibir → Cor do tema). As cores próprias de um card
(Editar → Cards → Cores do card) ficam no documento, uma por perfil, e entram no histórico.

Digitar, colar e recortar mudam primeiro a tela. Em seguida, o texto completo da tela é comparado com o do
documento, e a diferença vira uma operação. Assim, nenhum caminho de edição do Qt fica fora do histórico. Mover,
desfazer e refazer seguem o sentido contrário: mudam o documento, e a tela aplica o passo devolvido.

Soltar só anota o destino. A operação, a mesma do teclado, é feita depois que o arraste do Qt termina: ele nunca
altera o texto, e nenhum card é removido enquanto ainda está sendo arrastado.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QMimeData, QPoint, QPointF, QRectF, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDrag, QKeySequence, QPainter, QPen, QTextBlockFormat,
                           QTextCursor)
from PySide6.QtWidgets import QApplication, QFrame, QMenu, QMessageBox, QPlainTextEdit, QTextEdit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tela_estudo"))

import estudo  # noqa: E402
import aparencia as ap  # noqa: E402
import cores_dialogo  # noqa: E402
from aparencia import Cores, ErroCores, Perfil, Preferencias  # noqa: E402
from arrastar import DESLOCAMENTO_IMAGEM, Arrasto, Lupa, RolagemNasBordas, imagem  # noqa: E402
from documento import (LADOS, Card, Documento, ErroOperacao, Estado, Passo, TrocaCard, TrocaTexto,  # noqa: E402
                       normalizar)

TAMANHO_VEIO, TAMANHO_CARD = 14, 11
PESO_NORMAL, PESO_NEGRITO = 400, 700
PAUSA_MS = 1000                          # depois desta pausa, a digitação começa outro passo
SEQUENCIAS_DO_MENU = (QKeySequence.StandardKey.Undo, QKeySequence.StandardKey.Redo)


# ====================================================================== posições e diferenças

def tamanho_qt(texto: str) -> int:
    """Tamanho em unidades UTF-16, como o Qt conta (um emoji ocupa duas)."""
    return len(texto.encode("utf-16-le")) // 2


def posicao_documento(texto: str, posicao_qt: int) -> int:
    """Converte uma posição do Qt em número de caracteres."""
    return len(texto.encode("utf-16-le")[:2 * posicao_qt].decode("utf-16-le"))


def _prefixo_comum(a: str, b: str, limite: int) -> int:
    """Busca binária: compara pedaços inteiros, muito mais rápido do que caractere por caractere."""
    inicio, fim = 0, limite
    while inicio < fim:
        meio = (inicio + fim + 1) // 2
        if a[inicio:meio] == b[inicio:meio]:
            inicio = meio
        else:
            fim = meio - 1
    return inicio


def _sufixo_comum(a: str, b: str, limite: int) -> int:
    inicio, fim = 0, limite
    while inicio < fim:
        meio = (inicio + fim + 1) // 2
        if a[len(a) - meio:len(a) - inicio] == b[len(b) - meio:len(b) - inicio]:
            inicio = meio
        else:
            fim = meio - 1
    return inicio


def diferenca(antes: str, depois: str, cursor: int, selecao: tuple[int, int] = (0, 0)) -> tuple[int, int, str]:
    """A troca (início, fim, texto novo) que transforma `antes` em `depois`.

    Em letras repetidas, há várias respostas certas: em "aa", qual "a" é o novo? `cursor`, a posição depois da
    edição, escolhe a que corresponde ao que a pessoa fez. Sem isso, a digitação contínua seria dividida em passos.

    `selecao` é o trecho selecionado antes da edição. Se só ele mudou, a troca é a seleção inteira. A menor diferença
    entre "bb" e "b", por exemplo, seria só uma exclusão, e digitar sobre a seleção viraria dois passos.
    """
    inicio, fim = selecao
    resto = len(antes) - fim
    if inicio < fim and len(depois) >= inicio + resto and antes[:inicio] == depois[:inicio] \
            and antes[fim:] == depois[len(depois) - resto:]:
        return inicio, fim, depois[inicio:len(depois) - resto]
    sufixo = _sufixo_comum(antes, depois, min(len(antes), len(depois) - cursor))
    prefixo = _prefixo_comum(antes, depois, min(len(antes), len(depois)) - sufixo)
    return prefixo, len(antes) - sufixo, depois[prefixo:len(depois) - sufixo]


def tema_do_perfil(perfil: Perfil) -> estudo.Tema:
    """Claro e Escuro com as cores padrão usam o tema desenhado à mão; os demais são calculados."""
    padrao = ap.PADRAO.get(perfil.id)
    if padrao is not None and (perfil.cores.fundo, perfil.cores.texto) == (padrao.cores.fundo, padrao.cores.texto):
        return estudo.CLARO if perfil.id == ap.CLARO else estudo.ESCURO
    base = estudo.CLARO if ap.luminancia(perfil.cores.fundo) > 0.18 else estudo.ESCURO
    return estudo.Tema(**ap.cores_da_tela(perfil.cores), papeis={**base.papeis, "": ap.papel_do_card(perfil.cores)},
                       faixas=base.faixas)


def tema_do_card(tema: estudo.Tema, cores: Cores) -> estudo.Tema:
    """O tema da janela, com o papel e o texto escolhidos para o card."""
    return replace(tema, papeis={**tema.papeis, "": cores.fundo}, tinta=cores.texto,
                   tinta_suave=ap.misturar(cores.texto, cores.fundo, 0.40),
                   selecao=ap.misturar(cores.fundo, cores.texto, 0.30))


def numerar_linhas(linhas: list[str]) -> list[int | None]:
    """O número de cada linha escrita; as vazias (ou só com espaços) ficam com None e não contam."""
    numeros, n = [], 0
    for linha in linhas:
        if linha.strip():
            n += 1
            numeros.append(n)
        else:
            numeros.append(None)
    return numeros


def _peso(fonte) -> int:
    peso = fonte.weight()
    return int(getattr(peso, "value", peso))             # no PySide6, o peso é um enum


def copiando(evento) -> bool:
    """Com Ctrl (Command no macOS), soltar copia em vez de mover. O cursor do mouse mostra qual dos dois será feito."""
    copiar = bool(evento.modifiers() & Qt.ControlModifier)
    evento.setDropAction(Qt.CopyAction if copiar else Qt.MoveAction)
    return copiar


# ====================================================================== edição ligada ao documento

class EdicaoLigada:
    """Liga um editor do Qt (QTextEdit ou QPlainTextEdit) a um texto do documento: o roteiro ou um card.

    `espelho` é o texto do documento que o editor já mostra. Toda a proteção fica aqui, para valer nos dois: um só
    histórico, acentos, posições com emoji, área de transferência só com texto e nenhum arraste feito pelo Qt.
    Usar antes da classe do Qt, e chamar `_ligar_edicao` no fim do `__init__`.
    """

    # Funções comuns, e não sinais: o texto não passa por conversões do Qt no caminho até o documento.
    ao_editar: Callable[[int, int, str, bool], str] | None = None     # devolve o texto atual do documento
    depois_de_editar: Callable[[], None] | None = None                # com o espelho já atualizado
    ao_avisar: Callable[[str], None] | None = None
    menu_contexto: Callable[[], QMenu] | None = None
    ao_encerrar_digitacao: Callable[[], None] | None = None
    ao_arrastar: Callable[[], None] | None = None                     # None: puxar a seleção não faz nada

    _aplicando = True                                    # a tela está recebendo mudanças do documento
    _digitacao = False                                   # a edição atual pode continuar o passo anterior
    _no_metodo_de_entrada = False
    _selecao = (0, 0)                                    # a seleção antes da edição atual
    _pressionado: QPoint | None = None                   # clique na seleção: pode virar um arraste
    espelho = ""

    def _ligar_edicao(self) -> None:
        self.setReadOnly(False)
        self.setUndoRedoEnabled(False)                   # o único histórico é o do documento
        self._duplo_clique, self._ponto_duplo = QElapsedTimer(), QPoint()
        self._pausa = QTimer(self)
        self._pausa.setSingleShot(True)
        self._pausa.setInterval(PAUSA_MS)
        self._pausa.timeout.connect(self._encerrar_digitacao)
        self.textChanged.connect(self._texto_mudou)

    # ------------------------------------------------------------------ documento → tela
    def carregar(self, texto: str) -> None:
        """Mostra o texto do zero. Também restaura a tela se ela ficar diferente do documento."""
        self._aplicando = True
        try:
            self.clear()
            cursor = QTextCursor(self.document())
            self._formatar(cursor)
            self._inserir(cursor, texto)
            self.moveCursor(QTextCursor.MoveOperation.Start)
            self.espelho = texto
        finally:
            self._aplicando = False

    def _formatar(self, cursor: QTextCursor) -> None:
        """Prepara o documento vazio. Os novos parágrafos herdam o formato do cursor."""

    @staticmethod
    def _inserir(cursor: QTextCursor, texto: str) -> None:
        if texto.startswith("\ufeff"):
            # Na conversão para o Qt, um U+FEFF no começo do trecho some. Com outro caractere antes, ele é mantido.
            inicio = cursor.position()
            cursor.insertText("x" + texto)
            fim = cursor.position()
            cursor.setPosition(inicio)
            cursor.deleteChar()
            cursor.setPosition(fim - 1)
        else:
            cursor.insertText(texto)

    def aplicar(self, troca: TrocaTexto | TrocaCard) -> None:
        """Aplica na tela uma troca já feita no documento e deixa o cursor no fim dela."""
        inicio = tamanho_qt(self.espelho[:troca.inicio])
        cursor = QTextCursor(self.document())
        self._aplicando = True
        try:
            cursor.beginEditBlock()
            cursor.setPosition(inicio)
            cursor.setPosition(inicio + tamanho_qt(troca.removido), QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            self._inserir(cursor, troca.inserido)
            cursor.endEditBlock()
            fim = troca.inicio + len(troca.removido)
            self.espelho = self.espelho[:troca.inicio] + troca.inserido + self.espelho[fim:]
            self.setTextCursor(cursor)
            self.ensureCursorVisible()
        finally:
            self._aplicando = False

    # ------------------------------------------------------------------ tela → documento
    def texto(self) -> str:
        # toPlainText() trocaria o espaço não separável por um espaço comum.
        return self.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")

    @property
    def compondo(self) -> bool:
        """Há um acento ou outro texto provisório, ainda não confirmado pelo método de entrada."""
        return bool(self.textCursor().block().layout().preeditAreaText())

    def trecho(self) -> tuple[int, int]:
        """A seleção, em posições do documento."""
        cursor = self.textCursor()
        return (posicao_documento(self.espelho, cursor.selectionStart()),
                posicao_documento(self.espelho, cursor.selectionEnd()))

    def posicao(self) -> int:
        return posicao_documento(self.espelho, self.textCursor().position())

    def posicionar(self, posicao: int) -> None:
        cursor = self.textCursor()
        cursor.setPosition(tamanho_qt(self.espelho[:posicao]))
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _texto_mudou(self) -> None:
        if not self._aplicando and not self._no_metodo_de_entrada:
            self._registrar()

    def _registrar(self) -> None:
        atual = self.texto()
        if atual == self.espelho or self.ao_editar is None:
            return                                       # só o formato mudou
        cursor = posicao_documento(atual, self.textCursor().position())
        inicio, fim, novo = diferenca(self.espelho, atual, cursor, self._selecao)
        self.espelho = self.ao_editar(inicio, fim, novo, self._digitacao)
        if self._digitacao:
            self._pausa.start()
        if self.espelho != atual:
            QTimer.singleShot(0, self, self.restaurar)   # fora do aviso de mudança do Qt
        if self.depois_de_editar:
            self.depois_de_editar()

    def restaurar(self) -> None:
        """O documento é a referência: se a tela ficar diferente, ela volta a mostrar o documento."""
        if self.texto() != self.espelho:
            posicao = self.textCursor().position()
            self.carregar(self.espelho)
            cursor = self.textCursor()
            cursor.setPosition(min(posicao, tamanho_qt(self.espelho)))
            self.setTextCursor(cursor)

    def _guardar_selecao(self) -> None:
        """Chamada antes de cada edição. Mudar uma seleção sempre começa outro passo."""
        self._selecao = self.trecho() if self.textCursor().hasSelection() else (0, 0)
        if self._selecao != (0, 0):
            self._encerrar_digitacao()

    def _encerrar_digitacao(self) -> None:
        self._pausa.stop()
        if self.ao_encerrar_digitacao:
            self.ao_encerrar_digitacao()

    # ------------------------------------------------------------------ teclado, acentos e mouse
    def event(self, e):
        # Sem isto, o QTextEdit ficaria com Ctrl+Z e Ctrl+Y, e o menu não receberia os atalhos.
        if e.type() == QEvent.ShortcutOverride and any(e.matches(s) for s in SEQUENCIAS_DO_MENU):
            e.ignore()
            return False
        return super().event(e)

    def keyPressEvent(self, e):
        antes, posicao = self.espelho, self.textCursor().position()
        modificadores = e.modifiers()
        # Ctrl+Alt é o AltGr do Windows e produz letras; só Ctrl (ou Meta) é um comando, como colar.
        comando = bool(modificadores & (Qt.ControlModifier | Qt.MetaModifier)) and not modificadores & Qt.AltModifier
        so_alt = bool(modificadores & Qt.AltModifier) and not modificadores & Qt.ControlModifier
        if so_alt and e.text() and sys.platform != "darwin":
            e.ignore()                                   # com a ação do menu desativada, Alt+1 digitaria "1"
            return                                       # (no macOS, Option é usado para digitar caracteres)
        self._guardar_selecao()
        # Conforme o sistema, Backspace e Delete podem vir sem texto.
        self._digitacao = (bool(e.text()) or e.key() in (Qt.Key_Backspace, Qt.Key_Delete)) and not comando
        try:
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and modificadores & Qt.ShiftModifier:
                self.textCursor().insertBlock()          # no Qt, Shift+Enter criaria outro tipo de quebra
                self.ensureCursorVisible()
            else:
                super().keyPressEvent(e)
        finally:
            self._digitacao, self._selecao = False, (0, 0)
        if self.espelho is antes and self.textCursor().position() != posicao:
            self._encerrar_digitacao()                   # só o cursor se moveu

    def inputMethodEvent(self, e):
        """Durante a composição, nada é registrado. No fim, o texto confirmado vira uma só mudança, inclusive
        quando substitui uma seleção que o Qt já tinha apagado no começo da composição."""
        if not self._no_metodo_de_entrada:
            self._guardar_selecao()                      # vale até o fim da composição
        self._no_metodo_de_entrada = True
        try:
            super().inputMethodEvent(e)
        finally:
            self._no_metodo_de_entrada = self.compondo
        self._registrar_composicao()

    def _registrar_composicao(self) -> None:
        if not self._no_metodo_de_entrada:
            self._digitacao = True
            try:
                self._registrar()
            finally:
                self._digitacao, self._selecao = False, (0, 0)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)                         # pode encerrar uma composição
        if self._no_metodo_de_entrada and not self.compondo:
            self._no_metodo_de_entrada = False
            self._registrar_composicao()
        self._encerrar_digitacao()

    def mousePressEvent(self, e):
        self._encerrar_digitacao()
        ponto = e.position().toPoint()
        triplo = (self._duplo_clique.isValid()
                  and self._duplo_clique.elapsed() < QApplication.doubleClickInterval()
                  and (ponto - self._ponto_duplo).manhattanLength() < QApplication.startDragDistance())
        # Só Shift, sozinho, ajusta a seleção. Com qualquer outra tecla (Alt, por exemplo), o Qt também arrastaria.
        if (e.button() == Qt.LeftButton and e.modifiers() != Qt.ShiftModifier and not triplo
                and not self.compondo and self._sobre_selecao(ponto)):
            # O arraste do Qt apagaria o trecho fora do nosso controle: daqui em diante, o clique é só nosso.
            self._pressionado = ponto
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._pressionado is None:
            super().mouseMoveEvent(e)
        elif (e.position().toPoint() - self._pressionado).manhattanLength() >= QApplication.startDragDistance():
            self._pressionado = None
            if self.ao_arrastar:
                self.ao_arrastar()

    def mouseReleaseEvent(self, e):
        if self._pressionado is None:
            super().mouseReleaseEvent(e)
        elif e.button() == Qt.LeftButton:
            self._pressionado = None                     # não virou arraste: é um clique comum
            self.setTextCursor(self.cursorForPosition(e.position().toPoint()))

    def mouseDoubleClickEvent(self, e):
        super().mouseDoubleClickEvent(e)
        self._duplo_clique.start()                       # o terceiro clique seleciona o parágrafo e não arrasta
        self._ponto_duplo = e.position().toPoint()

    def _sobre_selecao(self, ponto: QPoint) -> bool:
        cursor = self.textCursor()
        return cursor.hasSelection() and cursor.selectionStart() <= self._posicao_sob(ponto) <= cursor.selectionEnd()

    def _posicao_sob(self, ponto: QPoint) -> int:
        """A posição do texto sob o ponto; -1 se não houver texto ali."""
        raise NotImplementedError

    def contextMenuEvent(self, e):
        if self.menu_contexto:                           # o menu do Qt usaria o histórico dele, que está desligado
            self.menu_contexto().exec(e.globalPos())

    # ------------------------------------------------------------------ área de transferência (só texto)
    def createMimeDataFromSelection(self) -> QMimeData:
        dados = QMimeData()
        dados.setText(self.textCursor().selectedText().replace("\u2029", "\n").replace("\u2028", "\n"))
        return dados

    def canInsertFromMimeData(self, dados: QMimeData) -> bool:
        return dados.hasText()

    def insertFromMimeData(self, dados: QMimeData) -> None:
        try:
            texto = normalizar(dados.text())
        except ErroOperacao as exc:
            if self.ao_avisar:
                self.ao_avisar(f"Nada foi colado. {exc}.")
            return
        cursor = self.textCursor()
        cursor.beginEditBlock()                          # substituir a seleção ao colar é uma só mudança
        cursor.removeSelectedText()
        self._inserir(cursor, texto)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()


# ====================================================================== roteiro

class VeioEditavel(EdicaoLigada, estudo.Veio):
    """O roteiro editável, que também recebe trechos e cards arrastados."""

    aceita_arrasto: Callable[[QMimeData], bool] = staticmethod(lambda _dados: False)
    ao_soltar: Callable[[int, bool], None] | None = None

    sem_barra = False                                    # durante um arraste, a barra da seleção não aparece
    mostrar_numeros = True                               # número de cada linha escrita, na margem esquerda
    _numeros: tuple[int, list[int | None]] = (-1, [])    # (revisão do documento do Qt, números por bloco)
    _marca: int | None = None                            # onde o arraste vai cair, em posição do Qt
    _ancora = (0, 0, -1)                                 # posição e altura da linha do topo, e valor da barra

    def __init__(self, tema: estudo.Tema):
        super().__init__(tema)
        self.setAcceptRichText(False)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.lupa = Lupa(self)
        self._ponto = QPoint()
        self._rolagem = RolagemNasBordas(self.verticalScrollBar(), self._marcar)
        self._ligar_edicao()
        self.document().contentsChanged.connect(self._conferir_numeros)

    def _preencher(self) -> None:
        """O conteúdo vem do documento, em `carregar`, e não do exemplo da tela de estudo."""

    def aplicar_tema(self, tema: estudo.Tema) -> None:
        self.tema = tema                                 # sem etiquetas no texto, o estilo da janela já basta

    def _formatar(self, cursor: QTextCursor) -> None:
        formato = QTextBlockFormat()
        formato.setLineHeight(112, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        formato.setBottomMargin(16)
        cursor.setBlockFormat(formato)
        moldura = self.document().rootFrame().frameFormat()
        moldura.setTopMargin(44)
        moldura.setBottomMargin(80)
        moldura.setLeftMargin(estudo.MARGEM_PAGINA)
        moldura.setRightMargin(estudo.MARGEM_PAGINA)
        self.document().rootFrame().setFrameFormat(moldura)

    def _posicao_sob(self, ponto: QPoint) -> int:
        no_documento = QPointF(ponto.x() + self.horizontalScrollBar().value(),
                               ponto.y() + self.verticalScrollBar().value())
        return self.document().documentLayout().hitTest(no_documento, Qt.ExactHit)

    # ------------------------------------------------------------------ receber um arraste
    def dragEnterEvent(self, e):
        self.dragMoveEvent(e)

    def dragMoveEvent(self, e):
        if not self.aceita_arrasto(e.mimeData()):
            e.ignore()
            return
        self._ponto = e.position().toPoint()
        self._marcar()
        self._rolagem.atualizar(self._ponto.y(), self.viewport().height())
        copiando(e)
        e.accept()

    def dragLeaveEvent(self, _e):
        self.limpar_marca()

    def dropEvent(self, e):
        if not self.aceita_arrasto(e.mimeData()) or self.ao_soltar is None:
            e.ignore()
            return
        posicao = self.cursorForPosition(e.position().toPoint()).position()
        self.limpar_marca()
        self.ao_soltar(posicao_documento(self.espelho, posicao), copiando(e))
        e.accept()

    def _posicionar_barra(self) -> None:
        if self.sem_barra:
            self.barra.hide()
        else:
            super()._posicionar_barra()

    def _marcar(self) -> None:
        cursor = self.cursorForPosition(self._ponto)
        self._marca = None                               # a lupa tem a própria marca
        self.lupa.mostrar(self.cursorRect(cursor), self.tema)
        self._marca = cursor.position()
        self.viewport().update()

    def limpar_marca(self) -> None:
        self._rolagem.stop()
        self._marca = None
        self.lupa.hide()
        self.viewport().update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.mostrar_numeros:
            self._pintar_numeros()
        if self._marca is not None:
            cursor = QTextCursor(self.document())
            cursor.setPosition(self._marca)
            area = self.cursorRect(cursor)
            QPainter(self.viewport()).fillRect(area.left() - 1, area.top(), 3, area.height(), QColor(self.tema.foco))

    # ------------------------------------------------------------------ números das linhas
    def numeros(self) -> list[int | None]:
        """Um item por parágrafo do Qt (cada linha terminada com Enter). Recalculado só quando o texto muda."""
        revisao = self.document().revision()
        if self._numeros[0] != revisao:
            self._numeros = revisao, numerar_linhas(self.document().toRawText().split("\u2029"))
        return self._numeros[1]

    def _conferir_numeros(self) -> None:
        """O Qt só redesenha o trecho editado. Se uma linha deixou de ser vazia (ou passou a ser), os números de
        baixo mudam também: aí a margem inteira é redesenhada."""
        antes = self._numeros[1]
        if self.mostrar_numeros and self.numeros() != antes:
            self.viewport().update()

    def _pintar_numeros(self) -> None:
        numeros = self.numeros()
        if not any(n is not None for n in numeros):
            return
        p = QPainter(self.viewport())
        p.setFont(estudo.fonte(estudo.INTERFACE, 9.5))
        p.setPen(QColor(self.tema.tinta_suave))
        largura = estudo.MARGEM_PAGINA - 18              # cabe na margem da página: nenhuma área do texto é usada
        deslocamento = self.verticalScrollBar().value()
        layout = self.document().documentLayout()
        bloco = self.cursorForPosition(QPoint(0, 0)).block()
        altura = self.viewport().height()
        while bloco.isValid():
            area = layout.blockBoundingRect(bloco)
            topo = area.top() - deslocamento
            if topo > altura:
                break
            numero = numeros[bloco.blockNumber()] if bloco.blockNumber() < len(numeros) else None
            linha = bloco.layout().lineAt(0) if bloco.layout().lineCount() else None
            if numero is not None and linha is not None:
                y = topo + linha.y()
                p.drawText(QRectF(0, y, largura, linha.height()), Qt.AlignRight | Qt.AlignVCenter, str(numero))
            bloco = bloco.next()
        p.end()

    def resizeEvent(self, e):
        """Mantém no topo o trecho que estava lá. Quando uma coluna aparece ou some, as linhas mudam."""
        barra = self.verticalScrollBar()
        if barra.value() != self._ancora[2]:             # a pessoa rolou: há um novo trecho no topo
            cursor = self.cursorForPosition(QPoint(0, 0))
            self._ancora = cursor.position(), self.cursorRect(cursor).top(), barra.value()
        super().resizeEvent(e)
        posicao, topo, valor = self._ancora
        if valor > 0 and posicao < self.document().characterCount():
            cursor = QTextCursor(self.document())
            cursor.setPosition(posicao)
            barra.setValue(barra.value() + self.cursorRect(cursor).top() - topo)
        # O mesmo trecho serve de referência enquanto ninguém rolar; recalculá-lo faria o texto subir aos poucos.
        self._ancora = posicao, topo, barra.value()


# ====================================================================== cards

class CampoEditavel(EdicaoLigada, estudo.TextoCard):
    """O texto editável de um card. Um card esvaziado continua existindo: só "Apagar card" o apaga."""

    def __init__(self, texto: str):
        super().__init__("")
        self.setPlaceholderText("Card vazio")
        self.carregar(texto)
        self._ligar_edicao()

    def _posicao_sob(self, ponto: QPoint) -> int:
        # O layout do QPlainTextEdit não diz se há texto sob o ponto. Considerar o mais próximo cobre todos os
        # casos em que o Qt começaria o próprio arraste.
        return self.cursorForPosition(ponto).position()


class RecorteEditavel(estudo.Recorte):
    TIPO_CAMPO = CampoEditavel

    _aparencia: tuple | None = None

    def definir_aparencia(self, tema: estudo.Tema, cores: Cores | None, negrito: bool) -> None:
        """`cores=None`: o card segue o perfil. Só refaz o que mudou: com muitos cards, trocar de perfil é comum."""
        chave = (tema, cores, negrito)
        if chave == self._aparencia:
            return
        anterior, self._aparencia = self._aparencia, chave
        self.tema = tema_do_card(tema, cores) if cores is not None else tema
        if cores is None:
            self.campo.setStyleSheet("")
        else:
            selecao = self.tema.selecao
            self.campo.setStyleSheet(f"QPlainTextEdit {{ color: {cores.texto}; selection-background-color: {selecao};"
                                     f" selection-color: {cores.texto}; }}")
        if anterior is None or anterior[2] != negrito:
            self.campo.setFont(estudo.fonte(estudo.LEITURA, TAMANHO_CARD, PESO_NEGRITO if negrito else PESO_NORMAL))
            self._dispor()                               # o negrito ocupa mais espaço: a altura pode mudar
        self.update()

    def aplicar_tema(self, tema: estudo.Tema) -> None:
        """Quem decide a aparência é `definir_aparencia`, que considera as cores próprias do card."""

    def definir_texto(self, texto: str) -> bool:
        """Acompanha o documento. Devolve se o texto mudou, o que pode mudar também a altura do card."""
        if texto == self.texto:
            return False
        self.texto = texto
        if self.campo.espelho != texto:                  # as edições e o histórico já atualizaram o campo
            self.campo.carregar(texto)
        self._dispor()
        return True


class LadoVivo(estudo.Lado):
    """Um lado que acompanha o documento e só troca os recortes que mudaram."""

    tema: estudo.Tema
    ao_arrastar: Callable[[str], None] | None = None
    ao_criar_campo: Callable[[str, CampoEditavel], None] | None = None
    arrasto_de: Callable[[QMimeData], Arrasto | None] = staticmethod(lambda _dados: None)
    ao_soltar: Callable[[str, int, bool], None] | None = None
    # O tema, as cores próprias (ou None) e o negrito com que o card deve aparecer.
    aparencia_de: Callable[[Card], tuple[estudo.Tema, Cores | None, bool]] | None = None

    def __init__(self, nome: str, _exemplos: list[tuple[str, str]], tema: estudo.Tema):
        super().__init__(nome, [], tema)
        self.tema = tema
        self._cards: tuple[Card, ...] = ()
        self.setAcceptDrops(True)
        self.alvo = False
        self._ponto = QPoint()
        self._id_arrastado: str | None = None
        self._id_origem: str | None = None
        self.marca = QFrame(self.rolagem.widget())       # mostra entre quais cards o arraste vai cair
        self.marca.setObjectName("marca")
        self.marca.hide()
        self._rolagem_bordas = RolagemNasBordas(self.rolagem.verticalScrollBar(), self._marcar)

    # ------------------------------------------------------------------ receber um arraste
    def dragEnterEvent(self, e):
        # A entrada é sempre aceita: um trecho começa sobre o próprio card, e recusá-la impediria os movimentos
        # seguintes. Quem decide se o lugar serve é o movimento.
        self.dragMoveEvent(e)
        e.setAccepted(self.arrasto_de(e.mimeData()) is not None)

    def dragMoveEvent(self, e):
        arrasto = self.arrasto_de(e.mimeData())
        if arrasto is None:
            e.ignore()
            return
        self._ponto, self._id_arrastado = e.position().toPoint(), arrasto.id_card
        self._id_origem = arrasto.card_do_trecho
        self._copiar(e, arrasto)
        self._marcar()
        self._rolagem_bordas.atualizar(self._ponto.y(), self.height())
        e.setAccepted(self.alvo)

    def _sobre_a_origem(self) -> bool:
        """O trecho só vira outro card se sair do card dele: soltar ali mesmo não faz nada."""
        recorte = self.recorte(self._id_origem) if self._id_origem else None
        return recorte is not None and recorte.geometry().contains(self.rolagem.widget().mapFrom(self, self._ponto))

    def dragLeaveEvent(self, _e):
        self.limpar_marca()

    def dropEvent(self, e):
        arrasto = self.arrasto_de(e.mimeData())
        if arrasto is None or self.ao_soltar is None:
            e.ignore()
            return
        self._ponto, self._id_arrastado = e.position().toPoint(), arrasto.id_card
        self._id_origem = arrasto.card_do_trecho
        if self._sobre_a_origem():
            self.limpar_marca()
            e.ignore()
            return
        indice = self._indice()
        self.limpar_marca()
        self.ao_soltar(self.nome, indice, self._copiar(e, arrasto))
        e.accept()

    @staticmethod
    def _copiar(e, arrasto: Arrasto) -> bool:
        if arrasto.id_card is None:
            return copiando(e)
        e.setDropAction(Qt.MoveAction)                   # entre colunas, um card só pode ser movido
        return False

    def _outros(self) -> list[estudo.Recorte]:
        """Sem o card arrastado: o índice final é contado sem ele, como em `Documento.mover_card`."""
        return [r for r in self.recortes if r.property("id_card") != self._id_arrastado]

    def _indice(self) -> int:
        y = self.rolagem.widget().mapFrom(self, self._ponto).y()
        outros = self._outros()
        return next((i for i, r in enumerate(outros) if y < r.geometry().center().y()), len(outros))

    def _marcar(self) -> None:
        outros, indice = self._outros(), self._indice()
        self.alvo = not self._sobre_a_origem()
        self.marca.setVisible(self.alvo and bool(outros))
        if self.alvo and outros:
            y = outros[indice].y() - 8 if indice < len(outros) else outros[-1].geometry().bottom() + 5
            self.marca.setGeometry(0, max(0, y), self.rolagem.widget().width() - 8, 4)
            self.marca.raise_()
        self.update()

    def limpar_marca(self) -> None:
        self._rolagem_bordas.stop()
        self.alvo = False
        self.marca.hide()
        self.update()

    def paintEvent(self, _e):
        """Uma coluna vazia só existe durante um arraste: o contorno e o texto mostram que ela pode recebê-lo."""
        if self.recortes and not self.alvo:
            return
        p = QPainter(self)
        p.setPen(QPen(QColor(self.tema.foco if self.alvo else self.tema.na_mesa_suave), 2, Qt.DashLine))
        p.drawRect(self.rect().adjusted(1, 1, -2, -2))
        if not self.recortes:
            p.setPen(QColor(self.tema.na_mesa))
            p.setFont(estudo.fonte(estudo.INTERFACE, 12, 600))
            p.drawText(self.rect().adjusted(16, 16, -16, -16), Qt.AlignCenter | Qt.TextWordWrap, "Solte aqui para guardar")

    # ------------------------------------------------------------------ cards
    def sincronizar(self, cards: tuple[Card, ...]) -> None:
        if cards is self._cards:
            return
        self._cards = cards
        antigos = {r.property("id_card"): r for r in self.recortes}
        self.recortes = []
        for i, card in enumerate(cards):
            recorte = antigos.pop(card.id, None)
            if recorte is None:
                recorte = RecorteEditavel("", card.texto, self.tema)
                recorte.setProperty("id_card", card.id)
                recorte.ampliar_pedido.connect(lambda r=recorte: self.alternar_ampliado(r))
                recorte.arrasto_pedido.connect(lambda id_=card.id: self.ao_arrastar and self.ao_arrastar(id_))
                if self.ao_criar_campo:
                    self.ao_criar_campo(card.id, recorte.campo)
            elif recorte.definir_texto(card.texto) and recorte.campo.hasFocus():
                QTimer.singleShot(0, recorte, lambda r=recorte: self.mostrar_cursor(r))
            if self.aparencia_de:
                recorte.definir_aparencia(*self.aparencia_de(card))
            self.recortes.append(recorte)
            if self.itens.indexOf(recorte) != i:
                self.itens.removeWidget(recorte)
                self.itens.insertWidget(i, recorte)
        for recorte in antigos.values():
            self.itens.removeWidget(recorte)
            recorte.hide()
            recorte.deleteLater()

    def reaplicar_aparencia(self) -> None:
        """Depois de mudar o perfil: os cards não mudaram, mas a forma de mostrá-los sim."""
        if self.aparencia_de:
            for recorte, card in zip(self.recortes, self._cards):
                recorte.definir_aparencia(*self.aparencia_de(card))

    def mostrar_cursor(self, recorte: estudo.Recorte) -> None:
        """Enquanto se escreve, o card cresce; a lista rola para o cursor não sair da tela."""
        self.atualizar_lista()
        campo = recorte.campo
        ponto = campo.viewport().mapTo(self.rolagem.widget(), campo.cursorRect().center())
        self.rolagem.ensureVisible(ponto.x(), ponto.y(), 0, 40)

    def recorte(self, id_: str) -> estudo.Recorte | None:
        return next((r for r in self.recortes if r.property("id_card") == id_), None)


# ====================================================================== janela

class Janela(estudo.TelaEstudo):
    TIPO_LADO, TIPO_VEIO = LadoVivo, VeioEditavel
    AVISO = "Protótipo: nada é salvo. Não use com roteiros reais."

    passo_aplicado = Signal()

    # Chamada antes de fechar; devolve se pode fechar (ex.: o controle de projetos grava o roteiro).
    ao_fechar: Callable[[], bool] | None = None
    # Pergunta as cores; os testes trocam por uma resposta pronta.
    pedir_cores: Callable[..., cores_dialogo.Resposta | None] = staticmethod(cores_dialogo.perguntar)

    def __init__(self, documento: Documento, preferencias: Preferencias | None = None):
        self.documento = documento
        self.preferencias = preferencias if preferencias is not None else Preferencias()
        self.perfil = self.preferencias.perfil_atual(estudo.sistema_claro())
        super().__init__(estudo.TEMA_INICIAL)
        self.setWindowTitle("EVR (protótipo)")
        self.veio.ao_editar = self._editado
        self._ligar_editor(self.veio)
        self._arrasto: Arrasto | None = None
        self._destino: Callable[[], object] | None = None
        self.veio.ao_arrastar = self._arrastar_trecho
        self.veio.aceita_arrasto = lambda dados: self._arrasto_de(dados) is not None
        self.veio.ao_soltar = self._soltar_no_texto
        for lado in (self.esquerda, self.direita):
            lado.ao_arrastar = self._arrastar_card
            lado.arrasto_de = self._arrasto_de
            lado.ao_soltar = self._soltar_no_lado
            lado.ao_criar_campo = self._ligar_campo
            lado.aparencia_de = self._aparencia_do_card
        self.veio.carregar(documento.estado.texto)
        self._ligar_menu()
        self._montar_menu_cor()
        self._atualizar_tema()
        QApplication.instance().focusChanged.connect(self._atualizar_acoes)
        self.veio.selectionChanged.connect(self._atualizar_acoes)
        self._sincronizar_cards()
        self._atualizar_acoes()
        if self.preferencias.problema:
            self._avisar(self.preferencias.problema)

    def trocar_documento(self, documento: Documento) -> None:
        """Mostra outro roteiro na mesma janela (ex.: ao abrir outro projeto). O histórico é o do novo documento.
        O nome do roteiro é de quem chama, com `definir_titulo`."""
        self.veio.setFocus()                             # um card em foco poderia ter o mesmo ID no outro roteiro
        self.documento = documento
        self.veio.carregar(documento.estado.texto)
        for nome in LADOS:
            getattr(self, nome).sincronizar(())          # recria os cards: nada do roteiro anterior é reaproveitado
        self._sincronizar_cards()
        for nome in LADOS:
            getattr(self, nome).rolagem.verticalScrollBar().setValue(0)
        self._avisar(self.AVISO)
        self._atualizar_acoes()

    def closeEvent(self, e):
        if self.ao_fechar is not None and not self.ao_fechar():
            e.ignore()
            return
        super().closeEvent(e)

    def _ligar_editor(self, editor: EdicaoLigada) -> None:
        editor.ao_avisar = self._avisar
        editor.ao_encerrar_digitacao = self.documento.encerrar_digitacao
        editor.menu_contexto = lambda: self.menu_editar

    def _ligar_campo(self, id_: str, campo: CampoEditavel) -> None:
        campo.ao_editar = lambda inicio, fim, novo, digitacao: self._card_editado(id_, inicio, fim, novo, digitacao)
        campo.depois_de_editar = self._sincronizar_cards
        campo.ao_arrastar = lambda: self._arrastar_trecho_do_card(id_, campo)
        campo.selectionChanged.connect(self._atualizar_acoes)
        self._ligar_editor(campo)

    # ------------------------------------------------------------------ menu
    def _ligar_menu(self) -> None:
        # Os dois atalhos de refazer mais comuns funcionam nos três sistemas.
        self.acao_refazer.setShortcuts([QKeySequence("Ctrl+Shift+Z"), QKeySequence("Ctrl+Y")])
        for acao, funcao in ((self.acao_desfazer, self.desfazer), (self.acao_refazer, self.refazer),
                             (self.acao_recortar, lambda: self._no_texto("cut")),
                             (self.acao_colar, lambda: self._no_texto("paste"))):
            acao.triggered.connect(lambda _marcado=False, f=funcao: f())
        self.acao_recortar.setEnabled(True)
        self.acao_colar.setEnabled(True)

        self.menu_editar.addSeparator()
        cards = self.menu_editar.addMenu("Car&ds")
        cards.setFont(self.menu_editar.font())

        def item(texto: str, atalho: str, funcao: Callable[[], None]) -> QAction:
            acao = cards.addAction(texto)
            acao.setShortcut(QKeySequence(atalho))
            acao.triggered.connect(lambda _marcado=False: funcao())
            return acao

        self.acoes_lado = [item("Guardar ou mover para a &esquerda", "Alt+1", lambda: self._para_lado("esquerda")),
                           item("Guardar ou mover para a &direita", "Alt+2", lambda: self._para_lado("direita"))]
        self.acoes_copiar_lado = [
            item("Copiar trecho para a e&squerda", "Alt+Shift+1", lambda: self._copiar_para_lado("esquerda")),
            item("Copiar trecho para a d&ireita", "Alt+Shift+2", lambda: self._copiar_para_lado("direita"))]
        cards.addSeparator()
        self.acao_numeros = self.menu_exibir.addAction("&Números das linhas")
        self.acao_numeros.setCheckable(True)
        self.acao_numeros.setChecked(self.veio.mostrar_numeros)
        self.acao_numeros.toggled.connect(self._mostrar_numeros)
        self.acoes_card = [
            item("&Levar card ao texto", "Alt+Return", lambda: self._para_texto(copiar=False)),
            item("&Copiar card para o texto", "Alt+Shift+Return", lambda: self._para_texto(copiar=True)),
            item("Mover card para ci&ma", "Alt+Up", lambda: self._reordenar(-1)),
            item("Mover card para &baixo", "Alt+Down", lambda: self._reordenar(1)),
            item("&Apagar card", "Alt+Delete", self._apagar),
            item("C&ores do card…", "Alt+C", self._cores_do_card)]

    def _mostrar_numeros(self, mostrar: bool) -> None:
        self.veio.mostrar_numeros = mostrar
        self.veio.viewport().update()

    def _card_em_foco(self) -> str | None:
        campo = QApplication.focusWidget()
        return campo.parentWidget().property("id_card") if isinstance(campo, estudo.TextoCard) else None

    def _trecho_do_card(self) -> tuple[str, int, int] | None:
        """O card em foco e o trecho selecionado nele, se houver."""
        id_ = self._card_em_foco()
        campo = QApplication.focusWidget()
        return (id_, *campo.trecho()) if id_ is not None and campo.textCursor().hasSelection() else None

    def _atualizar_acoes(self, *_args) -> None:
        tem_card = self._card_em_foco() is not None
        tem_trecho = self._trecho_do_card() is not None if tem_card else self.veio.textCursor().hasSelection()
        self.acao_desfazer.setEnabled(self.documento.total_desfazer > 0)
        self.acao_refazer.setEnabled(self.documento.total_refazer > 0)
        for acao in self.acoes_lado:
            acao.setEnabled(tem_card or tem_trecho)
        for acao in self.acoes_copiar_lado:
            acao.setEnabled(tem_trecho)
        for acao in self.acoes_card:
            acao.setEnabled(tem_card)

    @staticmethod
    def _no_texto(metodo: str) -> None:
        campo = QApplication.focusWidget()
        if isinstance(campo, (QTextEdit, QPlainTextEdit)):
            getattr(campo, metodo)()

    # ------------------------------------------------------------------ operações
    def _editado(self, inicio: int, fim: int, novo: str, digitacao: bool) -> str:
        """A tela mudou. Devolve o texto do documento; se a mudança for recusada, a tela volta a ele."""
        try:
            self.documento.substituir(inicio, fim, novo, digitacao=digitacao)
        except ErroOperacao as exc:
            self._avisar(f"A mudança não foi aceita. {exc}.")
        self._atualizar_acoes()
        return self.documento.estado.texto

    def _card_editado(self, id_: str, inicio: int, fim: int, novo: str, digitacao: bool) -> str:
        try:
            self.documento.editar_card(id_, inicio, fim, novo, digitacao=digitacao)
        except ErroOperacao as exc:
            self._avisar(f"A mudança não foi aceita. {exc}.")
        self._atualizar_acoes()
        return self.documento.estado.localizar(id_)[2].texto

    def _editor_em_foco(self) -> EdicaoLigada:
        campo = QApplication.focusWidget()
        return campo if isinstance(campo, CampoEditavel) and self.isAncestorOf(campo) else self.veio

    def _compondo(self) -> bool:
        return self.veio.compondo or self._editor_em_foco().compondo

    def _executar(self, operacao: Callable[[], Passo]) -> Passo:
        """Muda o documento e mostra o resultado. Durante a composição de um acento, nada acontece."""
        if self._compondo():
            self._avisar("Termine o acento antes de continuar.")
            return ()
        self.veio.restaurar()
        self._editor_em_foco().restaurar()
        try:
            passo = operacao()
        except ErroOperacao as exc:
            self._avisar(f"{exc}.")
            return ()
        for mudanca in passo:
            if isinstance(mudanca, TrocaTexto):
                self.veio.aplicar(mudanca)
            elif isinstance(mudanca, TrocaCard):
                self._aplicar_no_card(mudanca)
        self.veio.restaurar()                            # não deve ser necessário; garante que a tela não engane
        self._sincronizar_cards()
        self._avisar(self.AVISO)
        self._atualizar_acoes()
        self.passo_aplicado.emit()
        return passo

    def _aplicar_no_card(self, troca: TrocaCard) -> None:
        """Desfazer ou refazer uma edição mostra o card que mudou, mesmo que ele esteja fora da parte visível."""
        for lado in (self.esquerda, self.direita):
            recorte = lado.recorte(troca.id)
            if recorte is not None:
                recorte.campo.aplicar(troca)
                QTimer.singleShot(0, recorte, lambda l=lado, r=recorte: l.mostrar_cursor(r))

    def _sincronizar_cards(self) -> None:
        foco = self._card_em_foco()
        for nome in LADOS:
            getattr(self, nome).sincronizar(self.documento.estado.lado(nome))
        self._mostrar_lados()                            # antes do foco: um card de coluna oculta não o recebe
        if foco is not None:
            self._focar(foco)

    def _focar(self, id_: str) -> None:
        """Mantém o foco no card, mesmo que ele mude de lado. Se ele não existir mais, o foco vai para o texto."""
        recorte = self.esquerda.recorte(id_) or self.direita.recorte(id_)
        if recorte is None:
            self.veio.setFocus()
        else:
            recorte.campo.setFocus()

    def desfazer(self) -> None:
        self._executar(self.documento.desfazer)

    def refazer(self) -> None:
        self._executar(self.documento.refazer)

    def _guardar(self, lado: str, copiar: bool = False) -> None:
        """O trecho vira o primeiro card do lado, para aparecer logo."""
        inicio, fim = self.veio.trecho()
        funcao = self.documento.copiar_para_card if copiar else self.documento.mover_para_card
        if self._executar(lambda: funcao(inicio, fim, lado, 0)):
            getattr(self, lado).rolagem.verticalScrollBar().setValue(0)
            self.veio.setFocus()

    def _para_lado(self, lado: str) -> None:
        """Vale para o trecho selecionado no card em foco, para esse card inteiro ou para o trecho do roteiro."""
        id_ = self._card_em_foco()
        if trecho := self._trecho_do_card():
            self._extrair(*trecho, lado, self._indice_do_novo(trecho[0], lado), copiar=False)
        elif id_ is None:
            self._guardar(lado)
        elif self.documento.estado.localizar(id_)[0] != lado:
            self._executar(lambda: self.documento.mover_card(id_, lado, 0))

    def _copiar_para_lado(self, lado: str) -> None:
        if trecho := self._trecho_do_card():
            self._extrair(*trecho, lado, self._indice_do_novo(trecho[0], lado), copiar=True)
        else:
            self._guardar(lado, copiar=True)

    def _indice_do_novo(self, id_: str, lado: str) -> int:
        """No mesmo lado, o novo card fica logo depois do original; no outro, é o primeiro."""
        origem, indice, _card = self.documento.estado.localizar(id_)
        return indice + 1 if lado == origem else 0

    def _para_texto(self, copiar: bool) -> None:
        """O card, ou só o trecho selecionado nele, entra onde está o cursor do roteiro."""
        id_, posicao = self._card_em_foco(), self.veio.posicao()
        if trecho := self._trecho_do_card():
            self._trecho_do_card_para_texto(*trecho, posicao, copiar)
            return
        funcao = self.documento.copiar_para_texto if copiar else self.documento.mover_para_texto
        if id_ is not None and self._executar(lambda: funcao(id_, posicao)):
            self.veio.setFocus()

    def _reordenar(self, passo: int) -> None:
        if (id_ := self._card_em_foco()) is None:
            return
        lado, indice, _card = self.documento.estado.localizar(id_)
        if 0 <= indice + passo < len(self.documento.estado.lado(lado)):
            self._executar(lambda: self.documento.mover_card(id_, lado, indice + passo))

    def _apagar(self) -> None:
        if (id_ := self._card_em_foco()) is not None:
            self._executar(lambda: self.documento.apagar_card(id_))

    # ------------------------------------------------------------------ arrastar e soltar
    def _arrastar_trecho(self) -> None:
        inicio, fim = self.veio.trecho()
        estado = self.documento.estado
        self._arrastar(Arrasto(estado, estado.texto[inicio:fim], inicio=inicio, fim=fim))

    def _arrastar_trecho_do_card(self, id_: str, campo: CampoEditavel) -> None:
        inicio, fim = campo.trecho()
        estado = self.documento.estado
        self._arrastar(Arrasto(estado, campo.espelho[inicio:fim], card_do_trecho=id_, inicio=inicio, fim=fim))

    def _arrastar_card(self, id_: str) -> None:
        estado = self.documento.estado
        self._arrastar(Arrasto(estado, estado.localizar(id_)[2].texto, id_card=id_))

    def _arrastar(self, arrasto: Arrasto) -> None:
        if self._arrasto is not None or self._compondo():
            return
        self._arrasto, self._destino = arrasto, None
        self.recebendo = self.veio.sem_barra = True
        self.veio._posicionar_barra()
        self._mostrar_lados()
        drag = QDrag(self)                               # a janela, e não o card, que pode deixar de existir
        drag.setMimeData(arrasto.dados())
        drag.setPixmap(imagem(arrasto.texto, self.tema, self.devicePixelRatioF()))
        drag.setHotSpot(QPoint(-DESLOCAMENTO_IMAGEM, -DESLOCAMENTO_IMAGEM))
        try:
            self._fazer_arrasto(drag)
        finally:
            QTimer.singleShot(0, self, self._concluir_arrasto)

    @staticmethod
    def _fazer_arrasto(drag: QDrag) -> None:
        """Só volta quando o arraste termina. O resultado não importa: o destino já foi anotado ao soltar."""
        drag.exec(Qt.MoveAction | Qt.CopyAction, Qt.MoveAction)

    def _arrasto_de(self, dados: QMimeData) -> Arrasto | None:
        """O arraste atual, se for ele. Conteúdo de outro programa ou de outra janela é recusado."""
        return self._arrasto if self._arrasto is not None and self._arrasto.corresponde(dados) else None

    def _concluir_arrasto(self) -> None:
        arrasto, destino = self._arrasto, self._destino
        self._arrasto = self._destino = None
        self.recebendo = self.veio.sem_barra = False
        for area in (self.veio, self.esquerda, self.direita):
            area.limpar_marca()
        if destino is not None and arrasto is not None:
            if self.documento.estado is arrasto.estado:
                destino()
            else:
                self._avisar("O roteiro mudou durante o arraste. Nada foi movido.")
        self._mostrar_lados()                            # também ao cancelar: as colunas vazias somem
        self.veio._posicionar_barra()

    def _soltar_no_texto(self, posicao: int, copiar: bool) -> None:
        arrasto = self._arrasto
        if arrasto.card_do_trecho is not None:
            self._destino = lambda: self._trecho_do_card_para_texto(arrasto.card_do_trecho, arrasto.inicio,
                                                                    arrasto.fim, posicao, copiar)
        elif arrasto.id_card is None:
            self._destino = lambda: self._mover_no_texto(arrasto.inicio, arrasto.fim, posicao, copiar)
        else:
            funcao = self.documento.copiar_para_texto if copiar else self.documento.mover_para_texto
            self._destino = lambda: (self._executar(lambda: funcao(arrasto.id_card, posicao))
                                     and self.veio.setFocus())

    def _soltar_no_lado(self, lado: str, indice: int, copiar: bool) -> None:
        arrasto = self._arrasto
        if arrasto.id_card is not None:
            self._destino = lambda: self._mostrar_card(
                self._executar(lambda: self.documento.mover_card(arrasto.id_card, lado, indice)), focar=True)
        elif arrasto.card_do_trecho is not None:
            self._destino = lambda: self._extrair(arrasto.card_do_trecho, arrasto.inicio, arrasto.fim, lado, indice,
                                                  copiar)
        else:
            funcao = self.documento.copiar_para_card if copiar else self.documento.mover_para_card
            self._destino = lambda: self._mostrar_card(
                self._executar(lambda: funcao(arrasto.inicio, arrasto.fim, lado, indice)), focar=False)

    def _extrair(self, id_: str, inicio: int, fim: int, lado: str, indice: int, copiar: bool) -> None:
        funcao = self.documento.copiar_do_card if copiar else self.documento.extrair_para_card
        self._mostrar_card(self._executar(lambda: funcao(id_, inicio, fim, lado, indice)), focar=True)

    def _trecho_do_card_para_texto(self, id_: str, inicio: int, fim: int, posicao: int, copiar: bool) -> None:
        funcao = self.documento.copiar_trecho_para_texto if copiar else self.documento.mover_trecho_para_texto
        if self._executar(lambda: funcao(id_, inicio, fim, posicao)):
            self.veio.setFocus()

    def _mostrar_card(self, passo: Passo, focar: bool) -> None:
        if not passo:
            return
        insercao = passo[-1]                             # as operações que levam a uma coluna terminam nela
        coluna = getattr(self, insercao.lado)
        coluna._mostrar(coluna.recorte(insercao.card.id))
        if focar:
            self._focar(insercao.card.id)
        else:
            self.veio.setFocus()

    def _mover_no_texto(self, inicio: int, fim: int, destino: int, copiar: bool) -> None:
        """Mover dentro do roteiro também é uma só troca: do primeiro ao último ponto que mudam."""
        texto = self.documento.estado.texto
        trecho = texto[inicio:fim]
        if copiar:
            troca, final = (destino, destino, trecho), destino + len(trecho)
        elif destino < inicio:
            troca, final = (destino, fim, trecho + texto[destino:inicio]), destino + len(trecho)
        elif destino > fim:
            troca, final = (inicio, destino, texto[fim:destino] + trecho), destino
        else:
            return                                       # soltou sobre o próprio trecho
        if self._executar(lambda: self.documento.substituir(*troca)):
            self.veio.posicionar(final)
            self.veio.setFocus()

    # ------------------------------------------------------------------ perfis de cor
    def _montar_menu_cor(self) -> None:
        """Exibir → Cor do tema: os perfis, a opção Sistema e os comandos para criar, editar e excluir."""
        menu = self.menu_cor
        menu.clear()
        grupo = QActionGroup(menu)
        self.acoes_tema = {}
        opcoes = [(ap.CLARO, "&Claro"), (ap.SISTEMA, "&Sistema"), (ap.ESCURO, "&Escuro")]
        opcoes += [(p.id, p.nome.replace("&", "&&")) for p in self.preferencias.perfis if not p.embutido]
        for escolha, texto in opcoes:
            acao = menu.addAction(texto)
            acao.setCheckable(True)
            acao.setChecked(escolha == self.preferencias.escolha)
            acao.triggered.connect(lambda _marcado=False, e=escolha: self.escolher_tema(e))
            grupo.addAction(acao)
            self.acoes_tema[escolha] = acao
        menu.addSeparator()

        def item(texto: str, funcao: Callable[[], None], atalho: str | None = None) -> QAction:
            acao = menu.addAction(texto)
            if atalho:
                acao.setShortcut(QKeySequence(atalho))
            acao.triggered.connect(lambda _marcado=False: funcao())
            return acao

        self.acao_proximo_perfil = item("&Próximo perfil", self.proximo_perfil, "F9")
        self.acao_editar_perfil = item("E&ditar cores do perfil…", self._editar_perfil)
        self.acao_novo_perfil = item("&Novo perfil…", self._novo_perfil)
        self.acao_excluir_perfil = item("E&xcluir perfil", self._excluir_perfil)
        self.acao_excluir_perfil.setEnabled(not self.perfil.embutido)

    def escolher_tema(self, escolha: str) -> None:
        try:
            self.preferencias.escolher(escolha)
        except (ErroCores, OSError) as exc:
            self._avisar(f"O perfil não foi trocado. {exc}.")
            return
        self.acoes_tema[escolha].setChecked(True)
        self._atualizar_tema()

    def proximo_perfil(self) -> None:
        """Alterna entre os perfis, para mudar rápido quando a luz do lugar muda. Pula a opção Sistema."""
        ids = [p.id for p in self.preferencias.perfis]
        self.escolher_tema(ids[(ids.index(self.perfil.id) + 1) % len(ids)])

    def _atualizar_tema(self) -> None:
        self.perfil = self.preferencias.perfil_atual(estudo.sistema_claro())
        tema = tema_do_perfil(self.perfil)
        if tema != self.tema:
            self.aplicar_tema(tema)
        peso = PESO_NEGRITO if self.perfil.cores.negrito else PESO_NORMAL
        if _peso(self.veio.font()) != peso:
            self.veio.setFont(estudo.fonte(estudo.LEITURA, TAMANHO_VEIO, peso))
        for lado in (self.esquerda, self.direita):
            lado.reaplicar_aparencia()
        self.acao_excluir_perfil.setEnabled(not self.perfil.embutido)

    def aplicar_tema(self, tema: estudo.Tema) -> None:
        self.esquerda.tema = self.direita.tema = tema    # para os próximos cards
        super().aplicar_tema(tema)

    def _aparencia_do_card(self, card: Card) -> tuple[estudo.Tema, Cores | None, bool]:
        proprias = card.cores_em(self.perfil.id)
        negrito = proprias.negrito if proprias is not None else self.perfil.cores.negrito
        return self.tema, proprias, negrito

    def _editar_perfil(self) -> None:
        perfil = self.perfil
        resposta = self.pedir_cores(self, f"Cores do perfil {perfil.nome}", perfil.cores, nome=perfil.nome,
                                    nome_editavel=not perfil.embutido,
                                    extra="Restaurar padrão" if perfil.embutido else None)
        if resposta is None:
            return
        try:
            if resposta.acao == cores_dialogo.EXTRA:
                self.preferencias.restaurar(perfil.id)
            else:
                self.preferencias.alterar(perfil.id, nome=resposta.nome, cores=resposta.cores)
        except (ErroCores, OSError) as exc:
            self._avisar(f"O perfil não foi alterado. {exc}.")
            return
        self._montar_menu_cor()
        self._atualizar_tema()

    def _novo_perfil(self) -> None:
        resposta = self.pedir_cores(self, "Novo perfil de cor", self.perfil.cores, nome="")
        if resposta is None or resposta.acao != cores_dialogo.OK:
            return
        try:
            novo = self.preferencias.criar(resposta.nome, resposta.cores)
        except (ErroCores, OSError) as exc:
            self._avisar(f"O perfil não foi criado. {exc}.")
            return
        self._montar_menu_cor()
        self.escolher_tema(novo.id)

    def confirmar(self, titulo: str, texto: str) -> bool:
        return QMessageBox.question(self, titulo, texto) == QMessageBox.StandardButton.Yes

    def _excluir_perfil(self) -> None:
        perfil = self.perfil
        if perfil.embutido or not self.confirmar(
                "Excluir perfil", f"Excluir o perfil {perfil.nome}? As cores próprias dos cards nesse perfil "
                                  "continuam guardadas no roteiro, mas deixam de aparecer."):
            return
        try:
            self.preferencias.excluir(perfil.id)
        except (ErroCores, OSError) as exc:
            self._avisar(f"O perfil não foi excluído. {exc}.")
            return
        self._montar_menu_cor()
        self._atualizar_tema()

    def _cores_do_card(self) -> None:
        """As cores do card em foco no perfil atual. "Seguir o perfil" remove as cores próprias."""
        if (id_ := self._card_em_foco()) is None:
            return
        perfil = self.perfil
        atuais = self.documento.estado.localizar(id_)[2].cores_em(perfil.id) or perfil.cores
        resposta = self.pedir_cores(self, f"Cores do card no perfil {perfil.nome}", atuais, extra="Seguir o perfil")
        if resposta is None:
            return
        cores = None if resposta.acao == cores_dialogo.EXTRA else resposta.cores
        self._executar(lambda: self.documento.definir_cores_card(id_, perfil.id, cores))
        self._focar(id_)


def estado_exemplo() -> Estado:
    texto = "\n".join(t for _tipo, t in estudo.roteiro_exemplo())
    cards = estudo.cards_exemplo()
    return Estado(texto, *(tuple(Card(f"{lado}-{i}", t) for i, (_etiqueta, t) in enumerate(cards[lado]))
                           for lado in LADOS))


def pasta_preferencias() -> Path:
    """Exige o nome do app definido no QCoreApplication."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation))


def main() -> int:
    opcoes = argparse.ArgumentParser(description="Protótipo do editor EVR, só com o exemplo (nada é salvo; para "
                                                 "usar projetos: uv run evr.py)")
    opcoes.add_argument("--vazio", action="store_true", help="começa com um roteiro vazio")
    args = opcoes.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("EVR-prototipo")
    app.setStyle("Fusion")
    estudo.carregar_fontes()
    app.setFont(estudo.fonte(estudo.INTERFACE, 11))
    janela = Janela(Documento(Estado() if args.vazio else estado_exemplo()), Preferencias(pasta_preferencias() / "perfis.json"))
    janela.showFullScreen()
    janela.veio.setFocus()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
