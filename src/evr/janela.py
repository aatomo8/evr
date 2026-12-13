"""A janela do editor: o roteiro e os cards ligados ao documento, pelo teclado ou com o mouse.

Os perfis de cor ficam nas preferências deste computador (Exibir → Cor do tema). As cores próprias de um card
(Editar → Cards → Cores do card) ficam no documento, uma por perfil, e entram no histórico.

Digitar, colar e recortar mudam primeiro a tela. Em seguida, o texto completo da tela é comparado com o do
documento, e a diferença vira uma operação. Assim, nenhum caminho de edição do Qt fica fora do histórico. Mover,
desfazer e refazer seguem o sentido contrário: mudam o documento, e a tela aplica o passo devolvido.

Soltar só anota o destino. A operação, a mesma do teclado, é feita depois que o arraste do Qt termina: ele nunca
altera o texto, e nenhum card é removido enquanto ainda está sendo arrastado.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import shiboken6
from PySide6.QtCore import (QElapsedTimer, QEvent, QMimeData, QPoint, QPointF, QRectF, QStandardPaths, Qt,
                            QTimer, Signal)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDrag, QFont, QKeySequence, QPainter, QPalette, QPen,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QInputDialog, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit, QTextEdit)

from evr import visual
from evr import aparencia as ap
from evr import cores_dialogo
from evr import escaleta_dialogo
from evr import metadados_dialogo
from evr.aparar import aparar, regiao_em_volta, trocas
from evr.aparencia import Cores, ErroCores, Perfil, Preferencias, Texto, peso_final
from evr.barra_edicao import BarraEdicao
from evr.localizar import BarraLocalizar, Resultado, procurar
from evr import escaleta as esc
from evr.tempo_fala import formatar
from evr import formato as fmt
from evr.formato import Formatos
from evr.arrastar import DESLOCAMENTO_IMAGEM, TIPO as TIPO_ARRASTO, Arrasto, Lupa, RolagemNasBordas, imagem
from evr.documento import (LADOS, Card, Documento, ErroOperacao, Passo, TrocaCard, TrocaFormato, TrocaTexto,
                          normalizar)

TAMANHO_VEIO, TAMANHO_CARD = 14, 11              # os padrões; o card acompanha o roteiro nessa proporção
PESO_NORMAL, PESO_NEGRITO = 400, 700
PAUSA_MS = 1000                          # depois desta pausa, a digitação começa outro passo
ESPERA_FONTE_MS = 150                    # rolar o mouse na barra só refaz o texto quando a roda para
ESPERA_CONTAGEM_MS = 300                 # a contagem de palavras espera a digitação dar uma pausa
MARGEM_DURACAO, TAMANHO_DURACAO = 104, 12  # margem direita e fonte da duração das sequências
# Cada estilo marca o trecho com uma propriedade própria, além da aparência: ler a formatação de volta da tela é
# exato, sem adivinhar o negrito pelo peso da fonte (que já muda com o perfil e com a barra de edição).
PROPRIEDADE = {estilo: QTextFormat.Property.UserProperty + 1 + i for i, estilo in enumerate(fmt.ESTILOS)}
COR_MARCA = "#e8b923"                    # o amarelo do marca-texto, misturado ao fundo de cada tema
ESCALA_SECAO = 1.25                      # o título de seção, maior que o texto em volta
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


def _linha_em_volta(texto: str, inicio: int, fim: int) -> tuple[int, int]:
    """As linhas inteiras que `[inicio, fim)` toca. Uma seleção que termina logo depois de uma quebra de linha não
    leva a linha seguinte."""
    if fim > inicio and texto[fim - 1] == "\n":
        fim -= 1
    comeco = texto.rfind("\n", 0, inicio) + 1
    final = texto.find("\n", fim)
    return comeco, len(texto) if final < 0 else final


def gravar_texto(destino: Path, texto: str) -> None:
    """Troca o arquivo de uma vez: se falhar no meio, o anterior continua inteiro."""
    temporario = destino.with_name(f".{destino.name}.tmp")
    try:
        temporario.write_bytes(texto.encode("utf-8"))
        temporario.replace(destino)
    finally:
        temporario.unlink(missing_ok=True)


def tema_do_perfil(perfil: Perfil) -> visual.Tema:
    """Claro e Escuro com as cores padrão usam o tema desenhado à mão; os demais são calculados."""
    padrao = ap.PADRAO.get(perfil.id)
    if padrao is not None and (perfil.cores.fundo, perfil.cores.texto) == (padrao.cores.fundo, padrao.cores.texto):
        return visual.CLARO if perfil.id == ap.CLARO else visual.ESCURO
    base = visual.CLARO if ap.luminancia(perfil.cores.fundo) > 0.18 else visual.ESCURO
    return visual.Tema(**ap.cores_da_tela(perfil.cores), papeis={**base.papeis, "": ap.papel_do_card(perfil.cores)},
                       faixas=base.faixas)


def tema_do_card(tema: visual.Tema, cores: Cores) -> visual.Tema:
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


def fonte_do_texto(tamanho: float, peso: int, espaco: int) -> QFont:
    """A fonte do roteiro e dos cards. O peso vem do eixo da fonte variável; o espaço é um acréscimo em %."""
    fonte = visual.fonte(visual.LEITURA, tamanho, peso)
    fonte.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 + espaco)
    return fonte


def tamanho_do_card(texto: Texto) -> float:
    """Na mesma proporção do padrão (11 para 14), arredondado a meio ponto."""
    return round(texto.tamanho * TAMANHO_CARD / TAMANHO_VEIO * 2) / 2


def _peso(fonte) -> int:
    peso = fonte.weight()
    return int(getattr(peso, "value", peso))             # no PySide6, o peso é um enum


def copiando(evento) -> bool:
    """Com Ctrl (Command no macOS), soltar copia em vez de mover. O cursor do mouse mostra qual dos dois será feito.
    Se a origem não deixa mover (um navegador, por exemplo), é sempre cópia."""
    copiar = bool(evento.modifiers() & Qt.ControlModifier) or not (evento.possibleActions() & Qt.MoveAction)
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
    # (início, fim, novo, digitação, acabamento, formatação do novo); devolve o texto e a formatação do documento
    ao_editar: Callable[[int, int, str, bool, bool, Formatos], tuple[str, Formatos]] | None = None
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
    espelho_formatos: Formatos = ()                      # a formatação do documento que o editor já mostra
    cor_marca = COR_MARCA                                # quem tem o tema define a cor do marca-texto
    cor_nota = "#808080"                                 # e a do texto não falado (a tinta suave do tema)
    # Onde foi a última edição da pessoa (posição do documento) e em que linha, até a linha ser aparada ao sair dela.
    _editado_em: int | None = None
    _linha_editada = -1
    _acabando = False                                    # a edição atual é o acabamento ao sair da linha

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
    def carregar(self, texto: str, formatos: Formatos = ()) -> None:
        """Mostra o texto do zero. Também restaura a tela se ela ficar diferente do documento."""
        self._aplicando = True
        try:
            self.clear()
            cursor = QTextCursor(self.document())
            self._formatar(cursor)
            self._inserir(cursor, texto)
            self.espelho, self.espelho_formatos = texto, formatos
            if formatos:
                self._pintar(0, len(texto), formatos)
            self.setCurrentCharFormat(QTextCharFormat())
            self.moveCursor(QTextCursor.MoveOperation.Start)
            self._editado_em = None                      # o texto veio do documento: nada a acabar
        finally:
            self._aplicando = False

    def _formatar(self, cursor: QTextCursor) -> None:
        """Prepara o documento vazio. Os novos parágrafos herdam o formato do cursor."""

    @staticmethod
    def _inserir(cursor: QTextCursor, texto: str, formato: QTextCharFormat | None = None) -> None:
        """`formato`: o do texto inserido (sem ele, o Qt usa o do caractere antes, como ao digitar)."""
        if formato is None:
            formato = cursor.charFormat()
        if texto.startswith("\ufeff"):
            # Na conversão para o Qt, um U+FEFF no começo do trecho some. Com outro caractere antes, ele é mantido.
            inicio = cursor.position()
            cursor.insertText("x" + texto, formato)
            fim = cursor.position()
            cursor.setPosition(inicio)
            cursor.deleteChar()
            cursor.setPosition(fim - 1)
        else:
            cursor.insertText(texto, formato)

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
            self._inserir(cursor, troca.inserido, QTextCharFormat())
            fim = troca.inicio + len(troca.removido)
            self.espelho = self.espelho[:troca.inicio] + troca.inserido + self.espelho[fim:]
            self.espelho_formatos = fmt.trocar(self.espelho_formatos, troca.inicio, len(troca.removido),
                                               len(troca.inserido), troca.formato_inserido)
            if troca.formato_inserido:
                self._pintar(troca.inicio, troca.inicio + len(troca.inserido), troca.formato_inserido)
            cursor.endEditBlock()
            self._editado_em = None                      # desfazer, guardar em card etc. não são acabados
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

    def selecionar(self, inicio: int, fim: int) -> None:
        """Seleciona `[inicio, fim)`, em posições do documento, e rola até lá."""
        cursor = self.textCursor()
        cursor.setPosition(tamanho_qt(self.espelho[:inicio]))
        cursor.setPosition(tamanho_qt(self.espelho[:fim]), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _texto_mudou(self) -> None:
        if not self._aplicando and not self._no_metodo_de_entrada:
            self._registrar()

    def _registrar(self) -> None:
        atual = self.texto()
        if self.ao_editar is None:
            return
        if atual == self.espelho:
            # Nenhum texto mudou, mas o Qt pode ter trocado a formatação (colar o mesmo texto sobre um trecho em
            # itálico, por exemplo): o documento não mudou, então a tela volta a mostrá-lo.
            QTimer.singleShot(0, self, self.restaurar)   # fora do aviso de mudança do Qt
            return
        cursor = posicao_documento(atual, self.textCursor().position())
        inicio, fim, novo = diferenca(self.espelho, atual, cursor, self._selecao)
        formato_novo = self.formatos_da_tela(inicio, inicio + len(novo), atual)
        esperado = (atual, fmt.trocar(self.espelho_formatos, inicio, fim - inicio, len(novo), formato_novo))
        self.espelho, self.espelho_formatos = self.ao_editar(inicio, fim, novo, self._digitacao, self._acabando,
                                                             formato_novo)
        if not self._acabando:
            self._editado_em = posicao_documento(self.espelho, min(self.textCursor().position(),
                                                                   tamanho_qt(self.espelho)))
            self._linha_editada = self.textCursor().blockNumber()
        if self._digitacao:
            self._pausa.start()
        if (self.espelho, self.espelho_formatos) != esperado:
            QTimer.singleShot(0, self, self.restaurar)   # fora do aviso de mudança do Qt
        if self.depois_de_editar:
            self.depois_de_editar()

    def restaurar(self) -> None:
        """O documento é a referência: se a tela ficar diferente, ela volta a mostrar o documento."""
        texto = self.texto()
        if texto != self.espelho or self.formatos_da_tela(0, len(texto), texto) != self.espelho_formatos:
            posicao = self.textCursor().position()
            self.carregar(self.espelho, self.espelho_formatos)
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
            # Enter, apagar e recortar podem juntar linhas vazias ou deixar espaços no fim: o texto é aparado em
            # volta na mesma mudança. Letras e acentos não passam por aqui, para a digitação seguir leve.
            pode_desaparar = (e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Backspace, Qt.Key_Delete)
                              or e.matches(QKeySequence.StandardKey.Cut))
            with self._aparando(pode_desaparar and not self.compondo):
                if (e.key() in (Qt.Key_Return, Qt.Key_Enter)
                        and not modificadores & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
                    # O parágrafo é criado aqui, e não pelo Qt: no Qt 6.12, Enter numa linha vazia com formato de
                    # parágrafo só zera o formato dela, sem criar a linha nova. Shift+Enter, no Qt, criaria outro
                    # tipo de quebra. insertBlock também substitui a seleção, como o Enter comum.
                    cursor = self.textCursor()
                    # Enter no começo de uma linha cria uma linha vazia acima dela. No começo do texto, ou logo depois
                    # de uma linha vazia, ela seria aparada na hora (nenhuma vazia no começo, no máximo uma seguida)
                    # e não haveria como escrever ali: o cursor fica nela, e a exceção da linha do cursor a mantém.
                    anterior = cursor.block().previous()
                    fica_acima = (not cursor.hasSelection() and cursor.positionInBlock() == 0
                                  and bool(cursor.block().text())
                                  and (not anterior.isValid() or not anterior.text().strip()))
                    cursor.insertBlock()
                    if fica_acima:
                        cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock)
                    self.setTextCursor(cursor)
                    self.ensureCursorVisible()
                    if not cursor.block().text():
                        # Como no Word: depois de um título, a linha nova volta a ser texto comum. Partir um título
                        # no meio mantém as duas partes como título.
                        self._tirar_estilo_ao_digitar(fmt.SECAO)
                else:
                    super().keyPressEvent(e)
        finally:
            self._digitacao, self._selecao = False, (0, 0)
        if self.espelho is antes and self.textCursor().position() != posicao:
            self._encerrar_digitacao()                   # só o cursor se moveu
            self._acabar_linha()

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
        # Um menu aberto devolve o foco depois, e as ações dele (guardar em card) usam a seleção como está.
        if e.reason() != Qt.FocusReason.PopupFocusReason and self.isVisible():
            self._acabar_linha(saindo=True)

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
        self._acabar_linha()                             # o clique pode ter levado o cursor para outra linha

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
        with self._aparando():                           # colar, substituir a seleção e aparar: uma só mudança
            cursor = self.textCursor()
            cursor.removeSelectedText()
            self._inserir(cursor, texto)
            self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def cut(self):
        """Pelo menu Editar → Recortar (o Ctrl+X passa por `keyPressEvent`)."""
        with self._aparando():
            super().cut()

    # ------------------------------------------------------------------ texto aparado (veja aparar.py)
    @contextmanager
    def _aparando(self, ligado: bool = True):
        """Faz a edição de dentro do bloco e apara em volta dela antes de o Qt avisar a mudança: a edição e o
        acabamento chegam ao documento como uma só troca, e o Ctrl+Z desfaz os dois juntos."""
        if not ligado:
            yield
            return
        bloco = QTextCursor(self.document())
        # Em posição do documento, medida no texto de antes: depois da edição, a posição do Qt poderia cair no meio
        # de um emoji que foi apagado.
        de = posicao_documento(self.espelho, self.textCursor().selectionStart())
        bloco.beginEditBlock()
        try:
            yield
            self._aparar_em_volta(de)
        finally:
            bloco.endEditBlock()

    def _aparar_em_volta(self, de: int, ate: int | None = None, *, proteger_cursor: bool = True,
                         cursor_separa: bool = True) -> None:
        """Apara da linha anterior à de `de` até a seguinte à de `ate` (ou à do cursor). A linha do cursor só é
        protegida se estiver nesse trecho."""
        texto = self.texto()
        cursor = posicao_documento(texto, self.textCursor().position())
        de = min(de, len(texto))
        ate = cursor if ate is None else min(ate, len(texto))
        inicio, fim = regiao_em_volta(texto, min(de, ate), max(de, ate))
        regiao = texto[inicio:fim]
        dentro = proteger_cursor and inicio <= cursor <= fim
        aparada, no_cursor = aparar(regiao, cursor - inicio if dentro else None, inicio_do_texto=inicio == 0,
                                    fim_do_texto=fim == len(texto), cursor_separa=cursor_separa)
        if aparada == regiao:
            return
        self._trocar_na_tela(texto, [(inicio + i, inicio + f, novo) for i, f, novo in trocas(regiao, aparada)])
        final = texto[:inicio] + aparada + texto[fim:]
        if dentro:
            novo_cursor = inicio + no_cursor
        elif cursor > fim:
            novo_cursor = cursor + len(aparada) - len(regiao)   # o trecho aparado ficou antes: o cursor só desloca
        else:
            novo_cursor = min(cursor, len(final))
        cursor_qt = QTextCursor(self.document())
        cursor_qt.setPosition(tamanho_qt(final[:novo_cursor]))
        self.setTextCursor(cursor_qt)

    # Ao sair da linha editada: o que a exceção da linha do cursor deixou passar (um espaço antes de uma palavra
    # que não veio, as linhas vazias em volta de um parágrafo apagado) é aparado. Só onde a pessoa editou: andar
    # por um texto antigo nunca muda nada. Acontece na hora (fim da tecla, do clique ou da saída do editor), e não
    # depois, e entra no passo da última edição: um Ctrl+Z desfaz os dois.
    def esquecer_acabamento(self) -> None:
        """Outra operação vai mudar o documento (guardar em card, levar ao texto): não aparar depois dela."""
        self._editado_em = None

    def _acabar_linha(self, saindo: bool = False) -> None:
        if self._editado_em is None or self._aplicando or self._acabando or self._no_metodo_de_entrada:
            return
        # Durante um arraste ou com uma seleção, mudar o texto mudaria o que a pessoa está fazendo.
        if self._pressionado is not None or (not saindo and self.textCursor().hasSelection()):
            return                                       # fica pendente para a próxima saída
        if not saindo and self.textCursor().blockNumber() == self._linha_editada:
            return                                       # continua na linha: segue escrevendo nela
        de, self._editado_em = self._editado_em, None
        bloco = QTextCursor(self.document())
        self._acabando = True
        bloco.beginEditBlock()
        try:
            self._aparar_em_volta(de, de, proteger_cursor=not saindo, cursor_separa=False)
        finally:
            bloco.endEditBlock()
            self._acabando = False

    def _trocar_na_tela(self, texto: str, lista: list[tuple[int, int, str]]) -> None:
        """Aplica trocas (da última para a primeira) no editor, sem recarregar o texto todo. Só mexe no que muda
        de fato (aparar só apaga caracteres): o texto que fica mantém a formatação."""
        cursor = QTextCursor(self.document())
        for inicio, fim, novo in lista:
            antigo = texto[inicio:fim]
            comeco = _prefixo_comum(antigo, novo, min(len(antigo), len(novo)))
            final = _sufixo_comum(antigo[comeco:], novo[comeco:], min(len(antigo), len(novo)) - comeco)
            inicio, fim, novo = inicio + comeco, fim - final, novo[comeco:len(novo) - final]
            cursor.setPosition(tamanho_qt(texto[:inicio]))
            cursor.setPosition(tamanho_qt(texto[:fim]), QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            if novo:
                self._inserir(cursor, novo)

    # ------------------------------------------------------------------ formatação (veja formato.py)
    def _formato_qt(self, estilo: str) -> QTextCharFormat:
        formato = QTextCharFormat()
        formato.setProperty(PROPRIEDADE[estilo], True)
        if estilo == fmt.NEGRITO:
            # Mais grosso que o texto em volta, mesmo com o negrito do perfil ligado.
            formato.setFontWeight(min(_peso(self.font()) + ap.ACRESCIMO_NEGRITO, ap.PESO_MAXIMO))
        elif estilo == fmt.ITALICO:
            formato.setFontItalic(True)
        elif estilo == fmt.SUBLINHADO:
            formato.setFontUnderline(True)
        elif estilo == fmt.MARCA:
            formato.setBackground(QColor(self.cor_marca))
        elif estilo == fmt.NOTA:
            formato.setForeground(QColor(self.cor_nota))  # apagado: fica claro que não é para falar
        else:
            # O título de seção também não é falado; maior e mais grosso, para achar as seções rolando o texto.
            formato.setFontPointSize(self.font().pointSizeF() * ESCALA_SECAO)
            formato.setFontWeight(min(_peso(self.font()) + ap.ACRESCIMO_NEGRITO, ap.PESO_MAXIMO))
        return formato

    def _pintar(self, inicio: int, fim: int, formatos: Formatos) -> None:
        """Mostra `formatos` (contados a partir de `inicio`) no trecho, apagando a formatação que havia nele."""
        if inicio == fim:
            return
        texto = self.texto()
        cursor = QTextCursor(self.document())
        cursor.setPosition(tamanho_qt(texto[:inicio]))
        cursor.setPosition(tamanho_qt(texto[:fim]), QTextCursor.MoveMode.KeepAnchor)
        cursor.setCharFormat(QTextCharFormat())
        for i, f, estilo in formatos:
            cursor.setPosition(tamanho_qt(texto[:inicio + i]))
            cursor.setPosition(tamanho_qt(texto[:inicio + f]), QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(self._formato_qt(estilo))

    def formatos_da_tela(self, inicio: int, fim: int, texto: str | None = None) -> Formatos:
        """A formatação que a tela mostra em `[inicio, fim)`, contada a partir de `inicio`. `texto`: o da tela, se
        quem chama já o tem."""
        if inicio >= fim:
            return ()
        texto = self.texto() if texto is None else texto
        intervalos = []
        # O parágrafo pelo número da linha, e a posição de cada um somada a partir do anterior: converter posições
        # do Qt desde o começo do texto custaria caro num roteiro longo (a cada tecla, e quadrático aqui).
        bloco = self.document().findBlockByNumber(texto.count("\n", 0, inicio))
        base = texto.rfind("\n", 0, inicio) + 1
        while bloco.isValid() and base <= fim:
            conteudo = bloco.text()
            for faixa in bloco.textFormats():
                estilos = [e for e in fmt.ESTILOS if faixa.format.boolProperty(PROPRIEDADE[e])]
                if estilos:
                    a = base + posicao_documento(conteudo, faixa.start)
                    b = base + posicao_documento(conteudo, faixa.start + faixa.length)
                    intervalos += [(a, b, e) for e in estilos]
            base += len(conteudo) + 1
            bloco = bloco.next()
        return fmt.recortar(fmt.normal(intervalos), inicio, fim)

    def aplicar_formato(self, troca: TrocaFormato) -> None:
        """Mostra uma mudança de formatação já feita no documento. A seleção e o cursor ficam onde estão."""
        self._aplicando = True
        try:
            self.espelho_formatos = fmt.substituir_trecho(self.espelho_formatos, troca.inicio, troca.fim, troca.depois)
            self._pintar(troca.inicio, troca.fim, troca.depois)
        finally:
            self._aplicando = False

    def repintar_estilos(self) -> None:
        """Depois de mudar a fonte ou o tema: o negrito e o marca-texto dependem deles."""
        if self.espelho_formatos:
            self._aplicando = True
            try:
                self._pintar(0, len(self.espelho), self.espelho_formatos)
            finally:
                self._aplicando = False

    def alternar_estilo_ao_digitar(self, estilo: str | None) -> None:
        """Sem seleção, como no Word: o que se digitar em seguida passa a ter (ou deixa de ter) o estilo. `None`
        limpa tudo."""
        atual = self.currentCharFormat()
        if estilo is None:
            self.setCurrentCharFormat(QTextCharFormat())
        elif atual.boolProperty(PROPRIEDADE[estilo]):
            self._tirar_estilo_ao_digitar(estilo)
        else:
            self.mergeCurrentCharFormat(self._formato_qt(estilo))

    def _tirar_estilo_ao_digitar(self, estilo: str) -> None:
        """O que se digitar em seguida fica sem `estilo` (os outros continuam)."""
        atual = self.currentCharFormat()
        if atual.boolProperty(PROPRIEDADE[estilo]):
            novo = QTextCharFormat(atual)
            novo.clearProperty(PROPRIEDADE[estilo])
            for propriedade in {fmt.NEGRITO: [QTextFormat.Property.FontWeight],
                                fmt.ITALICO: [QTextFormat.Property.FontItalic],
                                fmt.SUBLINHADO: [QTextFormat.Property.FontUnderline,
                                                 QTextFormat.Property.TextUnderlineStyle],
                                fmt.MARCA: [QTextFormat.Property.BackgroundBrush],
                                fmt.NOTA: [QTextFormat.Property.ForegroundBrush],
                                fmt.SECAO: [QTextFormat.Property.FontPointSize,
                                            QTextFormat.Property.FontWeight]}[estilo]:
                novo.clearProperty(propriedade)
            for outro in fmt.ESTILOS:                    # o título e o negrito mexem no mesmo peso da fonte
                if novo.boolProperty(PROPRIEDADE[outro]):
                    novo.merge(self._formato_qt(outro))
            self.setCurrentCharFormat(novo)

    def estilos_ao_digitar(self) -> frozenset[str]:
        atual = self.currentCharFormat()
        return frozenset(e for e in fmt.ESTILOS if atual.boolProperty(PROPRIEDADE[e]))

    # ------------------------------------------------------------------ espaços visíveis
    # Desenhados aqui, e não pela opção do Qt (ShowTabsAndSpaces), que usa a cor do texto e atrapalha a leitura:
    # pontos e setas apagados, e um ¶ nas linhas em branco. Só nas linhas visíveis.
    mostrar_espacos = False
    OPACIDADE_ESPACOS = 0.35

    def _origem_do_bloco(self, bloco) -> QPointF:
        """Onde o parágrafo começa, na área visível do editor."""
        raise NotImplementedError

    def _pintar_espacos(self) -> None:
        if not self.mostrar_espacos:
            return
        cor = QColor(self.palette().color(QPalette.ColorRole.Text))
        cor.setAlphaF(self.OPACIDADE_ESPACOS)
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(cor, 1.2))
        p.setBrush(cor)
        fonte = QFont(self.font())
        fonte.setPointSizeF(fonte.pointSizeF() * 0.8)
        p.setFont(fonte)
        altura = self.viewport().height()
        bloco = self.cursorForPosition(QPoint(0, 0)).block()
        while bloco.isValid():
            origem = self._origem_do_bloco(bloco)
            if origem.y() > altura:
                break
            layout, texto = bloco.layout(), bloco.text()
            if not texto and layout.lineCount():
                linha = layout.lineAt(0)
                p.drawText(QRectF(origem.x() + linha.x(), origem.y() + linha.y(), 40, linha.height()),
                           Qt.AlignLeft | Qt.AlignVCenter, "¶")
            posicao = 0                                  # em unidades do Qt (um emoji ocupa duas)
            for caractere in texto:
                if caractere in " \t":
                    linha = layout.lineForTextPosition(posicao)
                    if linha.isValid():
                        x1, x2 = linha.cursorToX(posicao)[0], linha.cursorToX(posicao + 1)[0]
                        y = origem.y() + linha.y() + linha.ascent() * 0.62
                        if caractere == " ":
                            raio = max(1.0, linha.height() / 18)
                            p.drawEllipse(QPointF(origem.x() + (x1 + x2) / 2, y), raio, raio)
                        else:                            # seta da tabulação
                            a, b = origem.x() + x1 + 3, origem.x() + max(x1 + 9, x2 - 3)
                            p.drawLine(QPointF(a, y), QPointF(b, y))
                            p.drawLine(QPointF(b - 3, y - 3), QPointF(b, y))
                            p.drawLine(QPointF(b - 3, y + 3), QPointF(b, y))
                posicao += 2 if ord(caractere) > 0xFFFF else 1
            bloco = bloco.next()
        p.end()

    def aparar_tudo(self) -> bool:
        """Editar → Aparar texto: as regras no texto inteiro, sem a exceção da linha do cursor. Devolve se mudou."""
        texto = self.texto()
        aparado, _ = aparar(texto)
        if aparado == texto:
            return False
        posicao = posicao_documento(texto, self.textCursor().position())
        self._guardar_selecao()
        self._encerrar_digitacao()
        bloco = QTextCursor(self.document())
        bloco.beginEditBlock()                           # todas as linhas aparadas viram uma só troca
        self._trocar_na_tela(texto, trocas(texto, aparado))
        cursor = QTextCursor(self.document())
        cursor.setPosition(tamanho_qt(aparado[:min(posicao, len(aparado))]))
        self.setTextCursor(cursor)
        bloco.endEditBlock()
        self._selecao = (0, 0)
        self.ensureCursorVisible()
        return True


# ====================================================================== roteiro

class VeioEditavel(EdicaoLigada, visual.Veio):
    """O roteiro editável, que também recebe trechos e cards arrastados."""

    aceita_arrasto: Callable[[QMimeData], bool] = staticmethod(lambda _dados: False)
    ao_soltar: Callable[[int, bool], None] | None = None

    sem_barra = False                                    # durante um arraste, a barra da seleção não aparece
    buscando = False                                     # a seleção veio da busca: a barra também não aparece
    mostrar_numeros = True                               # número de cada linha escrita, na margem esquerda
    fala_ppm: int | None = None                          # com uma velocidade, a duração das sequências à direita
    _sequencias: tuple[tuple | None, list[float | None]] = (None, [])
    _numeros: tuple[int, list[int | None]] = (-1, [])    # (revisão do documento do Qt, números por bloco)
    _linhas_cache: tuple[int, list[str]] = (-1, [])       # o texto lido do Qt uma vez por mudança
    _marca: int | None = None                            # onde o arraste vai cair, em posição do Qt
    _ancora = (0, 0, -1)                                 # posição e altura da linha do topo, e valor da barra

    def __init__(self, tema: visual.Tema):
        super().__init__(tema)
        self.setAcceptRichText(False)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.lupa = Lupa(self)
        self._ponto = QPoint()
        self._rolagem = RolagemNasBordas(self.verticalScrollBar(), self._marcar)
        self._ligar_edicao()
        self.document().contentsChanged.connect(self._conferir_numeros)
        # A duração das sequências conta as palavras do roteiro inteiro: é recalculada depois de uma pausa na
        # digitação, e não a cada tecla (num roteiro longo, pesaria na escrita).
        self._espera_duracoes = QTimer(self, singleShot=True, interval=ESPERA_CONTAGEM_MS,
                                       timeout=self._atualizar_duracoes)

    def _preencher(self) -> None:
        """O conteúdo vem do documento, em `carregar`, e não do exemplo da TelaBase."""

    def aplicar_tema(self, tema: visual.Tema) -> None:
        self.tema = tema                                 # sem etiquetas no texto, o estilo da janela já basta

    def _formatar(self, cursor: QTextCursor) -> None:
        formato = QTextBlockFormat()
        formato.setLineHeight(112, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
        formato.setBottomMargin(16)
        cursor.setBlockFormat(formato)
        moldura = self.document().rootFrame().frameFormat()
        moldura.setTopMargin(44)
        moldura.setBottomMargin(80)
        moldura.setLeftMargin(visual.MARGEM_PAGINA)
        moldura.setRightMargin(self._margem_direita())
        self.document().rootFrame().setFrameFormat(moldura)

    def _margem_direita(self) -> int:
        """Mais larga quando mostra a duração das sequências, para ela caber com uma fonte legível."""
        return MARGEM_DURACAO if self.fala_ppm is not None else visual.MARGEM_PAGINA

    def definir_fala(self, ppm: int | None) -> None:
        """A velocidade para estimar a duração das sequências; None esconde a duração e estreita a margem."""
        mudou_margem = (ppm is None) != (self.fala_ppm is None)
        self.fala_ppm = ppm
        if mudou_margem:
            moldura = self.document().rootFrame().frameFormat()
            moldura.setRightMargin(self._margem_direita())
            self._aplicando = True                       # só o formato muda: nada a registrar no documento
            try:
                self.document().rootFrame().setFrameFormat(moldura)
            finally:
                self._aplicando = False
        self.viewport().update()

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
        self.ao_soltar(posicao_documento(self.espelho, posicao), copiando(e), e.mimeData())
        e.accept()

    def _posicionar_barra(self) -> None:
        if self.sem_barra or self.buscando:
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

    def _origem_do_bloco(self, bloco) -> QPointF:
        return bloco.layout().position() - QPointF(self.horizontalScrollBar().value(),
                                                   self.verticalScrollBar().value())

    def paintEvent(self, e):
        super().paintEvent(e)
        self._pintar_espacos()
        if self.mostrar_numeros:
            self._pintar_numeros()
        if self.fala_ppm is not None:
            self._pintar_duracoes()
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
            self._numeros = revisao, numerar_linhas(self._linhas())
        return self._numeros[1]

    def _linhas(self) -> list[str]:
        revisao = self.document().revision()
        if self._linhas_cache[0] != revisao:
            self._linhas_cache = revisao, self.document().toRawText().split("\u2029")
        return self._linhas_cache[1]

    def duracoes(self) -> list[float | None]:
        """Por parágrafo: os segundos da sequência que começa nele (veja escaleta.sequencias), sem o que não é
        falado e com o tempo fixo. Vêm do documento, que tem a formatação; refeitos quando ele ou a velocidade
        mudam."""
        chave = (self.espelho, self.espelho_formatos, self.fala_ppm)
        if self._sequencias[0] != chave:
            textos = self.espelho.split("\n")
            self._sequencias = chave, esc.sequencias(textos, esc.analisar(*chave[:2]), self.fala_ppm or 150)
        return self._sequencias[1]

    def _atualizar_duracoes(self) -> None:
        antes = self._sequencias[1]
        if self.fala_ppm is not None and self.duracoes() != antes:
            self.viewport().update()

    def _conferir_numeros(self) -> None:
        """O Qt só redesenha o trecho editado. Se uma linha deixou de ser vazia (ou passou a ser), os números de
        baixo mudam também; e a duração fica na primeira linha da sequência, que pode não ser a editada. Nesses
        casos, a área visível inteira é redesenhada."""
        numeros = self._numeros[1]
        if self.mostrar_numeros and self.numeros() != numeros:
            self.viewport().update()
        if self.fala_ppm is not None:
            self._espera_duracoes.start()

    def _linhas_visiveis(self):
        """(bloco, retângulo da primeira linha na tela) de cada parágrafo visível."""
        deslocamento = self.verticalScrollBar().value()
        layout = self.document().documentLayout()
        bloco = self.cursorForPosition(QPoint(0, 0)).block()
        altura = self.viewport().height()
        while bloco.isValid():
            topo = layout.blockBoundingRect(bloco).top() - deslocamento
            if topo > altura:
                break
            linha = bloco.layout().lineAt(0) if bloco.layout().lineCount() else None
            if linha is not None:
                yield bloco, topo + linha.y(), linha.height()
            bloco = bloco.next()

    def _pintar_duracoes(self) -> None:
        duracoes = self._sequencias[1] if self._espera_duracoes.isActive() else self.duracoes()
        if not any(d for d in duracoes):
            return
        p = QPainter(self.viewport())
        p.setFont(visual.fonte(visual.INTERFACE, TAMANHO_DURACAO, 500))
        p.setPen(QColor(self.tema.tinta_suave))
        x = self.viewport().width() - MARGEM_DURACAO + 16   # na margem direita: nada do texto é coberto
        for bloco, y, altura in self._linhas_visiveis():
            n = duracoes[bloco.blockNumber()] if bloco.blockNumber() < len(duracoes) else None
            if n:
                p.drawText(QRectF(x, y, MARGEM_DURACAO - 22, altura), Qt.AlignLeft | Qt.AlignVCenter,
                           f"~{formatar(n)}")
        p.end()

    def _pintar_numeros(self) -> None:
        numeros = self.numeros()
        if not any(n is not None for n in numeros):
            return
        p = QPainter(self.viewport())
        p.setFont(visual.fonte(visual.INTERFACE, 9.5))
        p.setPen(QColor(self.tema.tinta_suave))
        largura = visual.MARGEM_PAGINA - 18              # cabe na margem da página: nenhuma área do texto é usada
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

class CampoEditavel(EdicaoLigada, visual.TextoCard):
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

    def _origem_do_bloco(self, bloco) -> QPointF:
        return self.blockBoundingGeometry(bloco).translated(self.contentOffset()).topLeft() + bloco.layout().position()

    def paintEvent(self, e):
        super().paintEvent(e)
        self._pintar_espacos()


class RecorteEditavel(visual.Recorte):
    TIPO_CAMPO = CampoEditavel

    _aparencia: tuple | None = None

    def definir_aparencia(self, tema: visual.Tema, cores: Cores | None, negrito: bool,
                          texto: Texto = Texto()) -> None:
        """`cores=None`: o card segue o perfil. Só refaz o que mudou: com muitos cards, trocar de perfil é comum."""
        chave = (tema, cores, negrito, texto)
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
        self.campo.cor_marca = ap.misturar(self.tema.papeis.get("", self.tema.pagina) if cores is None
                                           else cores.fundo, COR_MARCA, 0.55)
        # O texto não falado, entre o fundo e o texto do card: apagado, mas legível com as cores próprias também.
        self.campo.cor_nota = (self.tema.tinta_suave if cores is None
                               else ap.misturar(cores.fundo, cores.texto, 0.6))
        if anterior is None or anterior[2:] != (negrito, texto):
            self.campo.setFont(fonte_do_texto(tamanho_do_card(texto), peso_final(texto.peso, negrito), texto.espaco))
            self._dispor()                               # a fonte nova ocupa outro espaço: a altura pode mudar
        self.campo.repintar_estilos()
        self.update()

    def aplicar_tema(self, tema: visual.Tema) -> None:
        """Quem decide a aparência é `definir_aparencia`, que considera as cores próprias do card."""

    def definir_texto(self, texto: str, formatos: Formatos = ()) -> bool:
        """Acompanha o documento. Devolve se o texto mudou, o que pode mudar também a altura do card."""
        if (self.campo.espelho, self.campo.espelho_formatos) != (texto, formatos):
            self.campo.carregar(texto, formatos)         # as edições e o histórico já atualizam o campo
        if texto == self.texto:
            return False
        self.texto = texto
        self._dispor()
        return True


class LadoVivo(visual.Lado):
    """Um lado que acompanha o documento e só troca os recortes que mudaram."""

    tema: visual.Tema
    ao_arrastar: Callable[[str], None] | None = None
    ao_criar_campo: Callable[[str, CampoEditavel], None] | None = None
    arrasto_de: Callable[[QMimeData], Arrasto | None] = staticmethod(lambda _dados: None)
    ao_soltar: Callable[[str, int, bool, QMimeData], None] | None = None
    # O tema, as cores próprias (ou None), o negrito e a exibição do texto com que o card deve aparecer.
    aparencia_de: Callable[[Card], tuple[visual.Tema, Cores | None, bool, Texto]] | None = None

    def __init__(self, nome: str, _exemplos: list[tuple[str, str]], tema: visual.Tema):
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
        self.ao_soltar(self.nome, indice, self._copiar(e, arrasto), e.mimeData())
        e.accept()

    @staticmethod
    def _copiar(e, arrasto: Arrasto) -> bool:
        if arrasto.id_card is None:
            return copiando(e)
        e.setDropAction(Qt.MoveAction)                   # entre colunas, um card só pode ser movido
        return False

    def _outros(self) -> list[visual.Recorte]:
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
            p.setFont(visual.fonte(visual.INTERFACE, 12, 600))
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
                recorte.campo.id_card = card.id
                if card.formatos:
                    recorte.campo.carregar(card.texto, card.formatos)
                recorte.ampliar_pedido.connect(lambda r=recorte: self.alternar_ampliado(r))
                recorte.arrasto_pedido.connect(lambda id_=card.id: self.ao_arrastar and self.ao_arrastar(id_))
                if self.ao_criar_campo:
                    self.ao_criar_campo(card.id, recorte.campo)
            elif recorte.definir_texto(card.texto, card.formatos) and recorte.campo.hasFocus():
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

    def mostrar_cursor(self, recorte: visual.Recorte) -> None:
        """Enquanto se escreve, o card cresce; a lista rola para o cursor não sair da tela."""
        self.atualizar_lista()
        campo = recorte.campo
        ponto = campo.viewport().mapTo(self.rolagem.widget(), campo.cursorRect().center())
        self.rolagem.ensureVisible(ponto.x(), ponto.y(), 0, 40)

    def recorte(self, id_: str) -> visual.Recorte | None:
        return next((r for r in self.recortes if r.property("id_card") == id_), None)


# ====================================================================== janela

class Janela(visual.TelaBase):
    TIPO_LADO, TIPO_VEIO = LadoVivo, VeioEditavel
    AVISO = ""                                          # a situação do salvamento (o controle de projetos a define)

    passo_aplicado = Signal()

    # Chamada antes de fechar; devolve se pode fechar (ex.: o controle de projetos grava o roteiro).
    ao_fechar: Callable[[], bool] | None = None
    # Pergunta as cores; os testes trocam por uma resposta pronta.
    pedir_cores: Callable[..., cores_dialogo.Resposta | None] = staticmethod(cores_dialogo.perguntar)
    pedir_metadados = staticmethod(metadados_dialogo.pedir)

    def __init__(self, documento: Documento, preferencias: Preferencias | None = None):
        self.documento = documento
        self.preferencias = preferencias if preferencias is not None else Preferencias()
        self.perfil = self.preferencias.perfil_atual(visual.sistema_claro())
        super().__init__(visual.TEMA_INICIAL, com_cards=False)   # os cards vêm do documento, em `carregar`
        self.setWindowTitle("EVR")
        self.veio.ao_editar = self._editado
        self._ligar_editor(self.veio)
        self._arrasto: Arrasto | None = None
        self._destino: Callable[[], object] | None = None
        self.veio.ao_arrastar = self._arrastar_trecho
        self.veio.aceita_arrasto = lambda dados: (self._arrasto_de(dados) or self._arrasto_de_fora(dados)) is not None
        self.veio.ao_soltar = self._soltar_no_texto
        for lado in (self.esquerda, self.direita):
            lado.ao_arrastar = self._arrastar_card
            lado.arrasto_de = lambda dados: self._arrasto_de(dados) or self._arrasto_de_fora(dados)
            lado.ao_soltar = self._soltar_no_lado
            lado.ao_criar_campo = self._ligar_campo
            lado.aparencia_de = self._aparencia_do_card
        self.veio.carregar(documento.estado.texto, documento.estado.formatos)
        self._ligar_menu()
        self._montar_menu_cor()
        self._criar_barra_edicao()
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
        self.veio.carregar(documento.estado.texto, documento.estado.formatos)
        for nome in LADOS:
            getattr(self, nome).sincronizar(())          # recria os cards: nada do roteiro anterior é reaproveitado
        self._sincronizar_cards()
        for nome in LADOS:
            getattr(self, nome).rolagem.verticalScrollBar().setValue(0)
        self._avisar(self.AVISO)
        self._atualizar_acoes()
        self._contar_palavras()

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
        campo.id_card = id_
        campo.ao_editar = lambda inicio, fim, novo, digitacao, acabamento=False, formato_novo=(): self._card_editado(
            id_, inicio, fim, novo, digitacao, acabamento, formato_novo)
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
        self.acao_metadados = QAction("&Metadados…", self.menu_arquivo)
        self.acao_metadados.setStatusTip("Campos livres do projeto: chave e texto ou lista de textos")
        self.acao_metadados.triggered.connect(lambda _marcado=False: self.editar_metadados())
        self.menu_arquivo.insertAction(self.acao_sair, self.acao_metadados)
        self.menu_arquivo.insertSeparator(self.acao_sair)

        formatacao = QMenu("&Formatação", self.menu_editar)
        formatacao.setFont(self.menu_editar.font())
        self.acoes_estilo: dict[str, QAction] = {}
        for estilo, texto, atalho in ((fmt.NEGRITO, "&Negrito", "Ctrl+B"), (fmt.ITALICO, "&Itálico", "Ctrl+I"),
                                      (fmt.SUBLINHADO, "&Sublinhado", "Ctrl+U"),
                                      (fmt.MARCA, "&Marca-texto", "Ctrl+Shift+H")):
            acao = formatacao.addAction(texto)
            acao.setShortcut(QKeySequence(atalho))
            acao.setCheckable(True)
            acao.triggered.connect(lambda _marcado=False, e=estilo: self.formatar(e))
            self.acoes_estilo[estilo] = acao
        formatacao.addSeparator()
        self.acao_limpar_formatacao = formatacao.addAction("&Limpar formatação")
        self.acao_limpar_formatacao.setShortcut(QKeySequence("Ctrl+Space"))
        self.acao_limpar_formatacao.triggered.connect(lambda _marcado=False: self.limpar_formatacao())
        formatacao.aboutToShow.connect(self._atualizar_estilos)
        self.menu_editar.insertMenu(self.acao_tudo, formatacao)
        self.veio.barra.formatar.connect(self.formatar)
        self.veio.barra.limpar.connect(self.limpar_formatacao)
        self.veio.selectionChanged.connect(self._atualizar_estilos)
        marcacoes = QMenu("Marcações do &roteiro", self.menu_editar)
        marcacoes.setFont(self.menu_editar.font())
        self.acoes_marcacao: dict[str, QAction] = {}
        for estilo, texto, atalho, dica in (
                (fmt.NOTA, "&Não falado", "Ctrl+Shift+N",
                 "Instrução de gravação ou de cena: fica fora do tempo de fala e da fala exportada"),
                (fmt.SECAO, "&Título de seção", "Ctrl+Shift+T",
                 "Começa uma seção da escaleta (capítulo do vídeo ou bloco da live); vale para a linha inteira")):
            acao = marcacoes.addAction(texto)
            acao.setShortcut(QKeySequence(atalho))
            acao.setCheckable(True)
            acao.setStatusTip(dica)
            acao.triggered.connect(lambda _marcado=False, e=estilo: self.marcar(e))
            self.acoes_marcacao[estilo] = acao
        marcacoes.addSeparator()
        self.acao_tempo_fixo = marcacoes.addAction("Inserir tempo &fixo…")
        self.acao_tempo_fixo.setShortcut(QKeySequence("Ctrl+Shift+P"))
        self.acao_tempo_fixo.setStatusTip("Tempo que não vem de palavras (intervalo, demonstração, perguntas)")
        self.acao_tempo_fixo.triggered.connect(lambda _marcado=False: self.inserir_tempo_fixo())
        marcacoes.aboutToShow.connect(self._atualizar_estilos)
        self.menu_editar.insertMenu(self.acao_tudo, marcacoes)

        self.acao_localizar.setEnabled(True)
        self.acao_localizar.triggered.connect(lambda _marcado=False: self.abrir_localizar())
        self.acao_proximo = QAction("Localizar &próximo", self.menu_editar)
        self.acao_proximo.setShortcut(QKeySequence("F3"))
        self.acao_proximo.triggered.connect(lambda _marcado=False: self.localizar(para_tras=False))
        self.acao_anterior = QAction("Localizar a&nterior", self.menu_editar)
        self.acao_anterior.setShortcut(QKeySequence("Shift+F3"))
        self.acao_anterior.triggered.connect(lambda _marcado=False: self.localizar(para_tras=True))
        self.menu_editar.addAction(self.acao_proximo)
        self.menu_editar.addAction(self.acao_anterior)

        self.acao_exportar_fala = QAction("Exportar &fala…", self.menu_arquivo)
        self.acao_exportar_fala.setShortcut(QKeySequence("Ctrl+Shift+E"))
        self.acao_exportar_fala.setStatusTip("Só o texto falado, sem cards, sem títulos e sem o que é não falado")
        self.acao_exportar_fala.triggered.connect(lambda _marcado=False: self.exportar_fala())
        self.menu_arquivo.insertAction(self.acao_metadados, self.acao_exportar_fala)
        self.acao_escaleta = self.menu_exibir.addAction("&Escaleta e capítulos…")
        self.acao_escaleta.setShortcut(QKeySequence("Ctrl+E"))
        self.acao_escaleta.triggered.connect(lambda _marcado=False: self.mostrar_escaleta())

        self.acao_aparar = QAction("&Aparar texto", self.menu_editar)
        self.acao_aparar.setStatusTip("Tira linhas vazias repetidas, no começo e no fim, e espaços no fim das linhas")
        self.acao_aparar.triggered.connect(lambda _marcado=False: self.aparar_texto())
        self.menu_editar.insertAction(self.acao_tudo, self.acao_aparar)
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

    # ------------------------------------------------------------------ formatação de trechos
    def _alvo_em_foco(self) -> tuple[EdicaoLigada, str | None, str, Formatos]:
        """O editor em foco, o ID do card (None no roteiro), o texto e a formatação no documento."""
        editor = self._editor_em_foco()
        if editor is self.veio:
            return editor, None, self.documento.estado.texto, self.documento.estado.formatos
        card = self.documento.estado.localizar(editor.id_card)[2]
        return editor, editor.id_card, card.texto, card.formatos

    def formatar(self, estilo: str) -> None:
        """Como no Word: com um trecho selecionado, liga o estilo nele inteiro (ou desliga, se ele todo já o tem);
        sem seleção, vale para o que se digitar em seguida."""
        editor, alvo, _texto, formatos = self._alvo_em_foco()
        inicio, fim = editor.trecho()
        if inicio == fim:
            editor.alternar_estilo_ao_digitar(estilo)
        else:
            ligar = estilo not in fmt.estilos_em(formatos, inicio, fim)
            self._executar(lambda: self.documento.formatar(alvo, inicio, fim, estilo, ligar))
        self._atualizar_estilos()

    def limpar_formatacao(self) -> None:
        editor, alvo, _texto, _formatos = self._alvo_em_foco()
        inicio, fim = editor.trecho()
        if inicio == fim:
            editor.alternar_estilo_ao_digitar(None)
        else:
            self._executar(lambda: self.documento.limpar_formatacao(alvo, inicio, fim))
        self._atualizar_estilos()

    def _atualizar_estilos(self, *_args) -> None:
        """Marca, na barra da seleção e no menu, os estilos do trecho selecionado (ou do que se vai digitar)."""
        try:
            editor, _alvo, texto, formatos = self._alvo_em_foco()
        except ErroOperacao:
            return
        inicio, fim = editor.trecho()
        ativos = fmt.estilos_em(formatos, inicio, fim) if inicio != fim else editor.estilos_ao_digitar()
        for estilo, acao in self.acoes_estilo.items():
            acao.setChecked(estilo in ativos)
        if inicio == fim:                                # as marcações valem para a linha do cursor
            inicio, fim = _linha_em_volta(texto, inicio, fim)
            ativos = fmt.estilos_em(formatos, inicio, fim) if inicio != fim else frozenset()
        for estilo, acao in self.acoes_marcacao.items():
            acao.setChecked(estilo in ativos)
        for estilo, botao in self.veio.barra.botoes_estilo.items():
            botao.setChecked(estilo in (fmt.estilos_em(self.documento.estado.formatos, *self.veio.trecho())
                                        if self.veio.textCursor().hasSelection() else ()))

    # ------------------------------------------------------------------ marcações do roteiro (veja escaleta.py)
    def marcar(self, estilo: str) -> None:
        """Não falado: o trecho selecionado ou, sem seleção, a linha do cursor. Título de seção: sempre as linhas
        inteiras. Liga a marcação, ou desliga se o trecho todo já a tem."""
        editor, alvo, texto, formatos = self._alvo_em_foco()
        inicio, fim = editor.trecho()
        if inicio == fim or estilo == fmt.SECAO:
            inicio, fim = _linha_em_volta(texto, inicio, fim)
        if inicio == fim:
            self._avisar("A linha está vazia: escreva antes de marcar.")
            return
        ligar = estilo not in fmt.estilos_em(formatos, inicio, fim)
        self._executar(lambda: self.documento.formatar(alvo, inicio, fim, estilo, ligar))
        self._atualizar_estilos()

    # Pergunta a duração; os testes trocam por uma resposta pronta. Devolve o texto digitado ou None.
    pedir_tempo: Callable[..., str | None] = staticmethod(
        lambda pai: (lambda r: r[0] if r[1] else None)(QInputDialog.getText(
            pai, "Tempo fixo", "Duração (M:SS ou H:MM:SS)", QLineEdit.Normal, "")))

    def inserir_tempo_fixo(self) -> None:
        """Insere `+M:SS` marcado como não falado, no cursor: soma esse tempo à seção e à sequência."""
        editor, alvo, texto, _formatos = self._alvo_em_foco()
        resposta = self.pedir_tempo(self)
        if resposta is None:
            return
        duracao = esc.ler_tempo(resposta)
        if duracao is None:
            self._avisar("Tempo inválido: use M:SS ou H:MM:SS, maior que zero.")
            return
        posicao = editor.trecho()[1]
        marca = esc.marcacao(duracao)
        antes = " " if posicao > 0 and not texto[posicao - 1].isspace() else ""
        depois = " " if posicao < len(texto) and not texto[posicao].isspace() else ""
        novo = antes + marca + depois
        formato = ((len(antes), len(antes) + len(marca), fmt.NOTA),)
        if alvo is None:
            self._executar(lambda: self.documento.substituir(posicao, posicao, novo, formato_novo=formato))
        else:
            self._executar(lambda: self.documento.editar_card(alvo, posicao, posicao, novo, formato_novo=formato))

    # ------------------------------------------------------------------ escaleta e exportação
    mostrar_dialogo_escaleta = staticmethod(escaleta_dialogo.mostrar)

    def mostrar_escaleta(self) -> None:
        """Exibir → Escaleta: as seções com início e duração; copiar os capítulos ou a escaleta. Escolher uma
        seção leva o cursor a ela."""
        estado = self.documento.estado
        linhas = esc.analisar(estado.texto, estado.formatos)
        linha = self.mostrar_dialogo_escaleta(self, linhas, self.preferencias.fala_ppm)
        if linha is not None:
            posicao = sum(len(l) + 1 for l in estado.texto.split("\n")[:linha])
            self.veio.setFocus()
            self.veio.posicionar(posicao)

    # Pergunta onde gravar a fala; os testes trocam por um caminho pronto. Devolve None se a pessoa desistir.
    pedir_destino_fala: Callable[..., str | None] = staticmethod(
        lambda pai, sugestao: QFileDialog.getSaveFileName(pai, "Exportar fala", sugestao, "Texto (*.txt)")[0] or None)

    def exportar_fala(self) -> None:
        estado = self.documento.estado
        texto = esc.fala(estado.texto, estado.formatos)
        if not texto:
            self._avisar("Não há fala para exportar.")
            return
        nome = self.titulo.text() if self.titulo.text() != "Título do roteiro" else "roteiro"
        destino = self.pedir_destino_fala(self, str(Path.home() / f"{nome} - fala.txt"))
        if destino is None:
            return
        destino = Path(destino)
        if not destino.suffix:
            destino = destino.with_suffix(".txt")
        try:
            gravar_texto(destino, texto)
        except OSError as exc:
            self._avisar(f"A fala não foi exportada. {exc}.", alerta=True)
            return
        self._avisar(f"Fala exportada em {destino}.")

    # ------------------------------------------------------------------ localizar
    def abrir_localizar(self) -> None:
        self.barra_localizar.show()
        self.barra_localizar.campo.setFocus()
        self.barra_localizar.campo.selectAll()

    def fechar_localizar(self) -> None:
        """Volta ao texto do último resultado (antes de esconder: o Qt passaria o foco a outro campo)."""
        editor = self._ultimo_editor if self._ultimo_editor is not None else self.veio
        editor.setFocus()
        self.barra_localizar.hide()
        self.veio.buscando = False
        self.veio._posicionar_barra()

    def _lembrar_editor(self, _antes, depois) -> None:
        """A busca parte do último texto em foco (o roteiro ou um card), mesmo com o foco no campo da busca."""
        if depois is self.veio or (isinstance(depois, CampoEditavel) and self.isAncestorOf(depois)):
            self._ultimo_editor = depois
            if depois is self.veio and self.veio.buscando:
                self.veio.buscando = False
                self.veio._posicionar_barra()

    def localizar(self, para_tras: bool = False, digitando: bool = False) -> Resultado | None:
        termo = self.barra_localizar.termo()
        if not termo:
            if not self.barra_localizar.isVisible():
                self.abrir_localizar()
            self.barra_localizar.mostrar_situacao(None)
            return None
        estado = self.documento.estado
        textos = [(None, estado.texto)] + [(c.id, c.texto) for lado in LADOS for c in estado.lado(lado)]
        editor = self._ultimo_editor
        if editor is None or (editor is not self.veio and self._campo_do_card(editor.id_card) is not editor):
            editor = self.veio                           # o card foi apagado
        alvo = None if editor is self.veio else editor.id_card
        resultado = procurar(textos, termo, (alvo, *editor.trecho()), para_tras, digitando)
        self.barra_localizar.mostrar_situacao(resultado)
        if resultado is None:
            return None
        if resultado.alvo is None:
            destino = self.veio
            self.veio.buscando = self.barra_localizar.campo.hasFocus()
        else:
            destino = self._campo_do_card(resultado.alvo)
            if destino is None:
                return resultado
        destino.selecionar(resultado.inicio, resultado.fim)
        self._ultimo_editor = destino
        if destino is not self.veio:
            for lado in (self.esquerda, self.direita):
                recorte = lado.recorte(resultado.alvo)
                if recorte is not None:
                    lado.mostrar_cursor(recorte)
        if not self.barra_localizar.campo.hasFocus():
            destino.setFocus()
        return resultado

    def editar_metadados(self) -> None:
        """Arquivo → Metadados…: confirmar troca todos de uma vez, num passo do histórico."""
        novos = self.pedir_metadados(self, self.documento.estado.metadados)
        if novos is not None:
            self._executar(lambda: self.documento.definir_metadados(novos))

    def aparar_texto(self) -> None:
        """Apara o texto em foco: o do card em foco ou, fora dos cards, o roteiro."""
        editor = self._editor_em_foco()
        if not editor.aparar_tudo():
            self._avisar("O texto já está aparado.")

    # ------------------------------------------------------------------ barra de edição
    def _criar_barra_edicao(self) -> None:
        self.barra_edicao = BarraEdicao(self.menu_cor)
        self.barra_edicao.texto_pedido.connect(self.pedir_texto)
        self.barra_edicao.negrito_pedido.connect(self.definir_negrito)
        self.barra_edicao.fala_pedida.connect(self.definir_fala)
        self.barra_edicao.espacos_pedido.connect(self.definir_mostrar_espacos)
        self.barra_edicao.mostrar_espacos(self.preferencias.mostrar_espacos)
        self.barra_edicao.mostrar_fala(self.preferencias.fala_ppm)
        self.veio.definir_fala(self.preferencias.fala_ppm if self.preferencias.duracao_na_margem else None)
        self.layout().addWidget(self.barra_edicao)       # a barra de localizar entra entre o texto e esta
        self._texto_pendente: Texto | None = None
        self._espera_fonte = QTimer(self, singleShot=True, interval=ESPERA_FONTE_MS, timeout=self._aplicar_texto_pendente)
        self._espera_contagem = QTimer(self, singleShot=True, interval=ESPERA_CONTAGEM_MS, timeout=self._contar_palavras)
        self.veio.textChanged.connect(self._espera_contagem.start)
        self.veio.selectionChanged.connect(self._espera_contagem.start)
        self.passo_aplicado.connect(self._espera_contagem.start)
        self.barra_localizar = BarraLocalizar()
        self.barra_localizar.procurar.connect(lambda para_tras, digitando: self.localizar(para_tras, digitando))
        self.barra_localizar.fechar.connect(self.fechar_localizar)
        self.barra_localizar.hide()
        self.layout().insertWidget(self.layout().indexOf(self.barra_edicao), self.barra_localizar)
        self._ultimo_editor: EdicaoLigada | None = None
        QApplication.instance().focusChanged.connect(self._lembrar_editor)

        self.menu_exibir.addSeparator()
        self.acao_duracao = self.menu_exibir.addAction("&Duração das sequências")
        self.acao_duracao.setStatusTip("Tempo de fala estimado de cada bloco de linhas, na margem direita")
        self.acao_duracao.setCheckable(True)
        self.acao_duracao.setChecked(self.preferencias.duracao_na_margem)
        self.acao_duracao.toggled.connect(self._mostrar_duracao)
        self.acao_espacos = self.menu_exibir.addAction("Mostrar &espaços")
        self.acao_espacos.setStatusTip("Espaços como pontos e tabulações como setas, só na tela")
        self.acao_espacos.setCheckable(True)
        self.acao_espacos.setChecked(self.preferencias.mostrar_espacos)
        self.acao_espacos.toggled.connect(self.definir_mostrar_espacos)
        self._aplicar_espacos()
        self.acao_barra = self.menu_exibir.addAction("&Barra de edição")
        self.acao_barra.setCheckable(True)
        self.acao_barra.setChecked(self.preferencias.barra_edicao)
        self.acao_barra.toggled.connect(self._mostrar_barra_edicao)
        self.barra_edicao.setVisible(self.preferencias.barra_edicao)

        def item(texto: str, atalhos: list[str], funcao: Callable[[], None]) -> QAction:
            acao = self.menu_exibir.addAction(texto)
            acao.setShortcuts([QKeySequence(a) for a in atalhos])
            acao.triggered.connect(lambda _marcado=False: funcao())
            return acao

        self.acao_aumentar = item("&Aumentar o texto", ["Ctrl+=", "Ctrl++"], lambda: self._passo_texto("tamanho", 1))
        self.acao_diminuir = item("&Diminuir o texto", ["Ctrl+-"], lambda: self._passo_texto("tamanho", -1))
        self.acao_tamanho_padrao = item("&Tamanho padrão", ["Ctrl+0"],
                                        lambda: self.pedir_texto(replace(self._texto_atual(), tamanho=Texto().tamanho)))
        self._contar_palavras()

    def _texto_atual(self) -> Texto:
        return self._texto_pendente or self.preferencias.texto

    def _passo_texto(self, campo: str, direcao: int) -> None:
        self.pedir_texto(self._texto_atual().passo(campo, direcao))

    def pedir_texto(self, texto: Texto) -> None:
        """Mostra o novo valor na barra na hora, mas só refaz o texto quando os pedidos param: com um roteiro longo,
        refazer a cada passo da roda travaria a tela."""
        self._texto_pendente = texto
        self.barra_edicao.mostrar(texto, self.perfil)
        self._espera_fonte.start()

    def _aplicar_texto_pendente(self) -> None:
        texto, self._texto_pendente = self._texto_pendente, None
        if texto is None:
            return
        try:
            self.preferencias.definir_texto(texto)
        except OSError as exc:
            self._avisar(f"A exibição mudou, mas não foi gravada nas preferências. {exc}.")
            self.preferencias.texto = texto
        self._atualizar_tema()

    def definir_negrito(self, negrito: bool) -> None:
        perfil = self.perfil
        try:
            self.preferencias.alterar(perfil.id, cores=replace(perfil.cores, negrito=negrito))
        except (ErroCores, OSError) as exc:
            self._avisar(f"O negrito não foi trocado. {exc}.")
        self._atualizar_tema()

    def definir_fala(self, ppm: int) -> None:
        """A velocidade de quem vai falar: muda todos os tempos estimados."""
        try:
            self.preferencias.definir_fala(ppm)
        except (ErroCores, OSError) as exc:
            self._avisar(f"A velocidade não foi gravada nas preferências. {exc}.")
        self.barra_edicao.mostrar_fala(self.preferencias.fala_ppm)
        if self.veio.fala_ppm is not None:
            self.veio.definir_fala(self.preferencias.fala_ppm)
        self._contar_palavras()

    def definir_mostrar_espacos(self, mostrar: bool) -> None:
        """Espaços e tabulações visíveis (como o draw_white_space do Sublime Text). Começa desligado."""
        try:
            self.preferencias.definir_mostrar_espacos(mostrar)
        except OSError as exc:
            self._avisar(f"A preferência não foi gravada. {exc}.")
            self.preferencias.mostrar_espacos = mostrar
        self.barra_edicao.mostrar_espacos(mostrar)
        self.acao_espacos.blockSignals(True)
        self.acao_espacos.setChecked(mostrar)
        self.acao_espacos.blockSignals(False)
        self._aplicar_espacos()

    def _aplicar_espacos(self) -> None:
        """No roteiro e em todos os cards (os que nascem depois recebem na sincronização)."""
        mostrar = getattr(self.preferencias, "mostrar_espacos", False)
        for editor in (self.veio, *(r.campo for nome in LADOS for r in getattr(self, nome).recortes)):
            if editor.mostrar_espacos != mostrar:
                editor.mostrar_espacos = mostrar
                editor.viewport().update()

    def _mostrar_duracao(self, mostrar: bool) -> None:
        self.veio.definir_fala(self.preferencias.fala_ppm if mostrar else None)
        try:
            self.preferencias.mostrar_duracao_na_margem(mostrar)
        except OSError as exc:
            self._avisar(f"A preferência não foi gravada. {exc}.")

    def _mostrar_barra_edicao(self, mostrar: bool) -> None:
        self.barra_edicao.setVisible(mostrar)
        try:
            self.preferencias.mostrar_barra_edicao(mostrar)
        except OSError as exc:
            self._avisar(f"A preferência não foi gravada. {exc}.")

    def _contar_palavras(self) -> None:
        """Só o que é falado, e o tempo fixo (veja escaleta.py); com uma seleção no roteiro, os dela também."""
        estado = self.documento.estado
        total, fixo = esc.totais(esc.analisar(estado.texto, estado.formatos))
        selecionadas, fixo_selecionado = None, 0.0
        if self.veio.textCursor().hasSelection():
            inicio, fim = self.veio.trecho()
            fim = min(fim, len(estado.texto))
            selecionadas, fixo_selecionado = esc.totais(esc.analisar(
                estado.texto[inicio:fim], fmt.recortar(estado.formatos, inicio, fim)))
        self.barra_edicao.mostrar_palavras(total, selecionadas, fixo, fixo_selecionado)

    def _mostrar_numeros(self, mostrar: bool) -> None:
        self.veio.mostrar_numeros = mostrar
        self.veio.viewport().update()

    def _card_em_foco(self) -> str | None:
        campo = QApplication.focusWidget()
        return campo.parentWidget().property("id_card") if isinstance(campo, visual.TextoCard) else None

    def _trecho_do_card(self) -> tuple[str, int, int] | None:
        """O card em foco e o trecho selecionado nele, se houver."""
        id_ = self._card_em_foco()
        campo = QApplication.focusWidget()
        return (id_, *campo.trecho()) if id_ is not None and campo.textCursor().hasSelection() else None

    def _atualizar_acoes(self, *_args) -> None:
        if not shiboken6.isValid(self.veio):              # saindo: `focusChanged` é do app e chega depois
            return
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
    def _editado(self, inicio: int, fim: int, novo: str, digitacao: bool, acabamento: bool = False,
                 formato_novo: Formatos = ()) -> tuple[str, Formatos]:
        """A tela mudou. Devolve o texto e a formatação do documento; se a mudança for recusada, a tela volta a
        eles."""
        try:
            self.documento.substituir(inicio, fim, novo, digitacao=digitacao, acabamento=acabamento,
                                      formato_novo=formato_novo)
        except ErroOperacao as exc:
            self._avisar(f"A mudança não foi aceita. {exc}.")
        self._atualizar_acoes()
        return self.documento.estado.texto, self.documento.estado.formatos

    def _card_editado(self, id_: str, inicio: int, fim: int, novo: str, digitacao: bool,
                      acabamento: bool = False, formato_novo: Formatos = ()) -> tuple[str, Formatos]:
        try:
            self.documento.editar_card(id_, inicio, fim, novo, digitacao=digitacao, acabamento=acabamento,
                                       formato_novo=formato_novo)
        except ErroOperacao as exc:
            self._avisar(f"A mudança não foi aceita. {exc}.")
        self._atualizar_acoes()
        card = self.documento.estado.localizar(id_)[2]
        return card.texto, card.formatos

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
        for editor in (self.veio, *(r.campo for nome in LADOS for r in getattr(self, nome).recortes)):
            editor.esquecer_acabamento()                 # o acabamento é só de edições; esta é outra operação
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
            elif isinstance(mudanca, TrocaFormato):
                editor = self.veio if mudanca.id is None else self._campo_do_card(mudanca.id)
                if editor is not None:
                    editor.aplicar_formato(mudanca)
        self.veio.restaurar()                            # não deve ser necessário; garante que a tela não engane
        self._sincronizar_cards()
        self._avisar(self.AVISO)
        self._atualizar_acoes()
        self.passo_aplicado.emit()
        return passo

    def _campo_do_card(self, id_: str) -> CampoEditavel | None:
        recorte = self.esquerda.recorte(id_) or self.direita.recorte(id_)
        return recorte.campo if recorte is not None else None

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
        if hasattr(self, "acao_espacos"):
            self._aplicar_espacos()                      # cards que acabaram de nascer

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
            # Nada de drag.target() depois daqui: o Qt guarda o alvo como ponteiro cru, e as colunas que aparecem e
            # somem durante o arraste o deixavam apontando para um widget destruído (o app caía, 13/12). Quem recebe
            # o texto fora da mesa avisa por `recebido_fora`.
            self._fazer_arrasto(drag)
        finally:
            QTimer.singleShot(0, self, self._concluir_arrasto)

    @staticmethod
    def _fazer_arrasto(drag: QDrag) -> None:
        """Só volta quando o arraste termina. O resultado não importa: o destino já foi anotado ao soltar, na mesa
        ou num arquivo de apoio (`recebido_fora`)."""
        drag.exec(Qt.MoveAction | Qt.CopyAction, Qt.MoveAction)

    def recebido_fora(self, dados: QMimeData, movendo: bool) -> None:
        """Um arquivo de apoio aberto em aba acabou de aceitar um arraste. Se for o da mesa e movendo, o que foi levado
        sai daqui quando o arraste terminar. Em outro programa nada avisa: é sempre cópia."""
        arrasto = self._arrasto_de(dados)
        if arrasto is not None and movendo and self._destino is None:
            self._destino = lambda: self._tirar_origem(arrasto)

    def largura_para_arrastar(self) -> int:
        """A largura que a mesa precisa durante um arraste, com as duas colunas abertas. Quem põe a mesa ao lado de
        outra coisa (o grupo de abas do lado) reserva essa largura: assim nada ao lado é empurrado no meio do arraste,
        e o lugar onde se mira não foge do mouse quando as colunas abrem."""
        coluna = max(visual.LARGURA_SOLTAR, visual.MINIMO_LADO)
        return visual.MINIMO_VEIO + 2 * coluna + 2 * self.divisor.handleWidth()

    def _tirar_origem(self, arrasto: Arrasto) -> None:
        """O que saiu da mesa movendo: o card, o trecho do card ou o trecho do roteiro deixa de estar aqui."""
        if arrasto.id_card is not None:
            self._executar(lambda: self.documento.apagar_card(arrasto.id_card))
        elif arrasto.card_do_trecho is not None:
            self._executar(lambda: self.documento.editar_card(arrasto.card_do_trecho, arrasto.inicio, arrasto.fim, ""))
        else:
            self._executar(lambda: self.documento.substituir(arrasto.inicio, arrasto.fim, ""))

    def _arrasto_de(self, dados: QMimeData) -> Arrasto | None:
        """O arraste atual da mesa, se for ele. O de outra janela do EVR (ou um antigo) é recusado."""
        return self._arrasto if self._arrasto is not None and self._arrasto.corresponde(dados) else None

    def _arrasto_de_fora(self, dados: QMimeData) -> Arrasto | None:
        """Texto vindo de fora da mesa (um arquivo de apoio, outro programa), tratado como um trecho novo. Durante
        um arraste da própria mesa, ou vindo de outra janela do EVR, nada de fora é aceito."""
        if self._arrasto is not None or dados.hasFormat(TIPO_ARRASTO) or not dados.hasText() or not dados.text():
            return None
        return Arrasto(self.documento.estado, dados.text())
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
        self.veio.mouse_liberado()
        self.veio._posicionar_barra()

    def _soltar_no_texto(self, posicao: int, copiar: bool, dados: QMimeData | None = None) -> None:
        arrasto = self._arrasto
        if arrasto is None:                               # de fora: entra já (não há arraste da mesa a concluir)
            self._receber_de_fora(dados, lambda texto: self.documento.substituir(posicao, posicao, texto))
            self.veio.setFocus()
            return
        if arrasto.card_do_trecho is not None:
            self._destino = lambda: self._trecho_do_card_para_texto(arrasto.card_do_trecho, arrasto.inicio,
                                                                    arrasto.fim, posicao, copiar)
        elif arrasto.id_card is None:
            self._destino = lambda: self._mover_no_texto(arrasto.inicio, arrasto.fim, posicao, copiar)
        else:
            funcao = self.documento.copiar_para_texto if copiar else self.documento.mover_para_texto
            self._destino = lambda: (self._executar(lambda: funcao(arrasto.id_card, posicao))
                                     and self.veio.setFocus())

    def _soltar_no_lado(self, lado: str, indice: int, copiar: bool, dados: QMimeData | None = None) -> None:
        arrasto = self._arrasto
        if arrasto is None:                               # de fora: vira um card novo
            self._mostrar_card(self._receber_de_fora(dados, lambda texto: self.documento.criar_card(lado, indice,
                                                                                                      texto)),
                               focar=False)
            return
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

    def _receber_de_fora(self, dados: QMimeData | None, operacao: Callable[[str], Passo]) -> Passo:
        """Texto solto de fora, com as mesmas regras de colar (quebras de linha, caracteres não aceitos)."""
        try:
            texto = normalizar(dados.text() if dados is not None else "")
        except ErroOperacao as exc:
            self._avisar(f"Nada foi solto. {exc}.")
            return ()
        return self._executar(lambda: operacao(texto))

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
        self.perfil = self.preferencias.perfil_atual(visual.sistema_claro())
        tema = tema_do_perfil(self.perfil)
        if tema != self.tema:
            self.aplicar_tema(tema)
        texto = self.preferencias.texto
        chave = (texto, self.perfil.cores.negrito)
        cor_marca = ap.misturar(self.tema.pagina, COR_MARCA, 0.55 if ap.luminancia(self.tema.pagina) > 0.18 else 0.35)
        cor_nota = self.tema.tinta_suave
        if getattr(self, "_fonte_veio", None) != chave or (self.veio.cor_marca, self.veio.cor_nota) != (cor_marca,
                                                                                                      cor_nota):
            self._fonte_veio = chave
            self.veio.cor_marca, self.veio.cor_nota = cor_marca, cor_nota
            self.veio.setFont(fonte_do_texto(texto.tamanho, peso_final(texto.peso, self.perfil.cores.negrito),
                                             texto.espaco))
            self.veio.repintar_estilos()
        for lado in (self.esquerda, self.direita):
            lado.reaplicar_aparencia()
        if self._texto_pendente is None:
            self.barra_edicao.mostrar(texto, self.perfil)
        self.acao_excluir_perfil.setEnabled(not self.perfil.embutido)

    def aplicar_tema(self, tema: visual.Tema) -> None:
        self.esquerda.tema = self.direita.tema = tema    # para os próximos cards
        super().aplicar_tema(tema)

    def _aparencia_do_card(self, card: Card) -> tuple[visual.Tema, Cores | None, bool, Texto]:
        proprias = card.cores_em(self.perfil.id)
        negrito = proprias.negrito if proprias is not None else self.perfil.cores.negrito
        return self.tema, proprias, negrito, self.preferencias.texto

    def _editar_perfil(self) -> None:
        perfil = self.perfil
        resposta = self.pedir_cores(self, f"Cores do perfil {perfil.nome}", perfil.cores, nome=perfil.nome,
                                    nome_editavel=not perfil.embutido,
                                    extra="Restaurar padrão" if perfil.embutido else None)
        if resposta is None:
            return
        if resposta.acao == cores_dialogo.EXTRA and not self.confirmar(
                "Restaurar padrão", f"Voltar o perfil {perfil.nome} às cores originais? Os seus ajustes nele serão "
                                    "perdidos."):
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
        """Para o que perde algo: Enter escolhe Não."""
        botoes = QMessageBox.StandardButton
        return QMessageBox.question(self, titulo, texto, botoes.Yes | botoes.No, botoes.No) == botoes.Yes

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


def pasta_preferencias() -> Path:
    """Exige o nome do app definido no QCoreApplication."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation))

