"""Abas, como no Sublime Text: o roteiro principal e os arquivos de apoio do projeto.

- **Aba prévia:** um clique num arquivo da barra lateral abre (ou troca) a aba prévia; clicar em outro arquivo
  reaproveita a mesma aba. O título aparece apagado.
- **Aba fixa:** dois cliques (ou Enter) fixam a aba, que não é mais trocada. Editar o arquivo numa aba prévia também
  a fixa.
- **Roteiro:** a aba do roteiro (a mesa: texto e cards) não fecha, mas muda de lugar e de grupo como as outras.
- **Dois grupos lado a lado**, como as colunas do Sublime: o principal (com o roteiro) e outro, sem roteiro, para
  ler ou editar dois arquivos ao mesmo tempo. Uma aba passa de um grupo para o outro sem ser refeita: o que se
  digitou e o desfazer vão junto. Arrastar a aba para fora da barra leva-a ao outro grupo; dentro da barra, o
  arraste só muda a ordem. Um grupo sem abas continua aberto, esperando uma.

Textos de apoio (UTF-8) são editados aqui mesmo e salvos sozinhos depois de uma pausa; as quebras de linha e o BOM
do arquivo são mantidos. O que não é texto (PDF, imagem...) mostra uma página com "Abrir no programa padrão".
Gravar, ler e abrir fora ficam com quem usa as abas (o controle de projetos), pelos sinais.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QMimeData, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QMouseEvent
from PySide6.QtWidgets import (QLabel, QMenu, QPlainTextEdit, QPushButton, QStackedWidget, QTabBar, QVBoxLayout,
                               QWidget)

from evr.pacote import ROTEIRO

PAUSA_MS = 2000
TIPO_ABA = "application/x-evr-aba"      # o arraste de uma aba: leva só o nome do arquivo


def como_texto(dados: bytes) -> tuple[str, bool, str] | None:
    """(texto com "\\n", tinha BOM, quebra de linha original), ou None se não for texto UTF-8."""
    if b"\x00" in dados:
        return None
    bom = dados.startswith(b"\xef\xbb\xbf")
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    quebra = "\r\n" if "\r\n" in texto else "\n"
    return texto.replace("\r\n", "\n"), bom, quebra


class EditorTexto(QPlainTextEdit):
    """Um arquivo de apoio aberto para editar. Avisa `pediu_salvar` depois de uma pausa na escrita."""
    pediu_salvar = Signal(str)                             # nome do arquivo
    editado = Signal(str)
    recebeu = Signal(QMimeData, bool)                      # aceitou um arraste de fora; True se movendo

    def __init__(self, nome: str, texto: str, bom: bool, quebra: str, pausa_ms: int = PAUSA_MS):
        super().__init__()
        self.setObjectName("editor_texto")
        self.nome, self.bom, self.quebra = nome, bom, quebra
        self.setPlainText(texto)
        self.document().setModified(False)
        self.document().setDocumentMargin(36)
        self._pausa = QTimer(self, singleShot=True, interval=pausa_ms)
        self._pausa.timeout.connect(lambda: self.pediu_salvar.emit(self.nome))
        self.textChanged.connect(self._mudou)

    def _mudou(self) -> None:
        if self.document().isModified():
            self.editado.emit(self.nome)
            self._pausa.start()

    # Texto vindo de outro lugar (o roteiro, outro arquivo, outro programa): mover é o padrão e Ctrl copia, como na
    # mesa. Sozinho, o Qt responde "copiar" a todo arraste de outro widget, e o texto ficaria nos dois lugares.
    # Dentro do próprio editor, o Qt cuida de tudo.
    def dragMoveEvent(self, e):
        super().dragMoveEvent(e)
        if e.isAccepted():
            self._acao(e)

    def dropEvent(self, e):
        super().dropEvent(e)
        if e.isAccepted() and e.source() is not self and e.source() is not self.viewport():
            self._acao(e)
            self.recebeu.emit(e.mimeData(), e.dropAction() == Qt.MoveAction)   # a mesa decide se tira de lá

    def _acao(self, e) -> None:
        if e.source() is self or e.source() is self.viewport():
            return
        copiar = bool(e.modifiers() & Qt.ControlModifier) or not (e.possibleActions() & Qt.MoveAction)
        e.setDropAction(Qt.CopyAction if copiar else Qt.MoveAction)

    @property
    def pendente(self) -> bool:
        return self.document().isModified()

    def conteudo(self) -> bytes:
        texto = self.toPlainText().replace("\n", self.quebra)
        return (b"\xef\xbb\xbf" if self.bom else b"") + texto.encode("utf-8")

    def salvo(self) -> None:
        self._pausa.stop()
        self.document().setModified(False)


class PaginaOutro(QWidget):
    """Um arquivo que não é texto: o EVR não edita, só oferece abrir fora."""
    abrir_fora = Signal(str)

    def __init__(self, nome: str, tamanho: int):
        super().__init__()
        self.nome = nome
        coluna = QVBoxLayout(self)
        coluna.addStretch(1)
        titulo = QLabel(nome.rpartition("/")[2])
        titulo.setObjectName("titulo_outro")
        titulo.setAlignment(Qt.AlignCenter)
        detalhe = QLabel(f"{tamanho / 1024:,.0f} KB · este arquivo não é texto e não é editado no EVR".replace(",", "."))
        detalhe.setProperty("suave", True)
        detalhe.setAlignment(Qt.AlignCenter)
        self.botao = QPushButton("Abrir no programa padrão")
        self.botao.clicked.connect(lambda: self.abrir_fora.emit(self.nome))
        coluna.addWidget(titulo)
        coluna.addWidget(detalhe)
        coluna.addSpacing(12)
        coluna.addWidget(self.botao, 0, Qt.AlignCenter)
        coluna.addStretch(2)


class BarraAbas(QTabBar):
    """A barra de abas. O Qt reordena as abas arrastando dentro dela; puxada para fora (acima ou abaixo da barra), a
    aba vira um arraste que outro grupo pode receber (`puxada`)."""
    puxada = Signal(int)
    FOLGA = 24                                             # quanto o mouse sai da barra para virar arraste

    def __init__(self):
        super().__init__()
        self._apertada: int | None = None

    def mousePressEvent(self, e):
        i = self.tabAt(e.position().toPoint())
        self._apertada = i if e.button() == Qt.LeftButton and i >= 0 else None
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        ponto = e.position().toPoint()
        if self._apertada is not None and not self.rect().adjusted(0, -self.FOLGA, 0, self.FOLGA).contains(ponto):
            i, self._apertada = self._apertada, None
            # Termina o movimento interno do Qt (a aba volta ao lugar) antes de começar o arraste entre grupos.
            super().mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, e.position(), e.globalPosition(),
                                                  Qt.LeftButton, Qt.NoButton, e.modifiers()))
            self.puxada.emit(i)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._apertada = None
        super().mouseReleaseEvent(e)


@dataclass
class Aba:
    nome: str
    pagina: QWidget
    fixa: bool = field(default=True)


class AreaAbas(QWidget):
    """A barra de abas sobre as páginas. Com `mesa`, o grupo nasce com a aba do roteiro (texto e cards)."""
    aba_mudou = Signal(str)                                 # nome do arquivo da aba ativa
    fechando = Signal(str)                                  # antes de fechar: quem usa salva o que faltar
    vazia = Signal()                                        # a última aba saiu
    mover_pedido = Signal(str)                              # "Mover para o outro painel", no menu da aba
    aba_solta = Signal(str)                                 # uma aba de outro grupo foi solta aqui

    def __init__(self, mesa: QWidget | None = None):
        super().__init__()
        self.setObjectName("area_abas")
        self.barra = BarraAbas()
        self.barra.setObjectName("abas")
        self.barra.setDocumentMode(True)
        self.barra.setExpanding(False)
        self.barra.setMovable(True)
        self.barra.setTabsClosable(True)
        self.barra.setElideMode(Qt.ElideMiddle)
        self.paginas = QStackedWidget()
        self.abas: list[Aba] = []
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self.barra)
        coluna.addWidget(self.paginas, 1)
        # Sem abas, o grupo continua aberto e mostra isto, esperando uma aba.
        self.vazio = QLabel("Arraste uma aba para cá")
        self.vazio.setObjectName("grupo_vazio")
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setFocusPolicy(Qt.ClickFocus)          # clicar aqui faz deste o grupo que recebe a próxima aba
        self.paginas.addWidget(self.vazio)
        self.setAcceptDrops(True)
        self._marcado = False
        if mesa is not None:
            self.paginas.addWidget(mesa)
            self.abas.append(Aba(ROTEIRO, mesa))
            self.barra.addTab(ROTEIRO)
            self._titulo(0)
        # A primeira aba nasce antes de os sinais estarem ligados: a página certa é escolhida aqui.
        self.paginas.setCurrentWidget(mesa if mesa is not None else self.vazio)
        self.barra.puxada.connect(self._puxada)
        self.barra.setContextMenuPolicy(Qt.CustomContextMenu)
        self.barra.customContextMenuRequested.connect(self._menu)
        self.barra.currentChanged.connect(self._mudou)
        self.barra.tabCloseRequested.connect(lambda i: self.fechar(self.abas[i].nome))
        self.barra.tabMoved.connect(self._movida)

    # ------------------------------------------------------------------ consultar
    def indice(self, nome: str) -> int:
        return next((i for i, a in enumerate(self.abas) if a.nome == nome), -1)

    def ativa(self) -> Aba | None:
        i = self.barra.currentIndex()
        return self.abas[i] if i >= 0 else None

    def previa(self) -> Aba | None:
        return next((a for a in self.abas if not a.fixa), None)

    def editores(self) -> list[EditorTexto]:
        return [a.pagina for a in self.abas if isinstance(a.pagina, EditorTexto)]

    # ------------------------------------------------------------------ abrir e fechar
    def mostrar(self, nome: str, criar, *, fixa: bool) -> None:
        """Ativa a aba de `nome` ou abre uma. `criar()` monta a página, só quando ainda não há aba para o arquivo.
        Sem `fixa`, usa a aba prévia (trocando o arquivo dela). Com `fixa`, fixa a aba."""
        if (i := self.indice(nome)) >= 0:
            if fixa:
                self._fixar(i)
            self.barra.setCurrentIndex(i)
            return
        pagina = criar()
        if isinstance(pagina, EditorTexto):
            pagina.editado.connect(self._editado)
        previa = self.previa()
        if not fixa and previa is not None:              # reaproveita a aba prévia
            i = self.indice(previa.nome)
            self.fechando.emit(previa.nome)
            self.paginas.removeWidget(previa.pagina)
            previa.pagina.deleteLater()
            self.abas[i] = Aba(nome, pagina, fixa=False)
            self.paginas.addWidget(pagina)
            self._titulo(i)
            self.barra.setCurrentIndex(i)
            self._mudou(i)
            return
        self.abas.append(Aba(nome, pagina, fixa=fixa))
        self.paginas.addWidget(pagina)
        i = self.barra.addTab("")
        self._titulo(i)
        self.barra.setCurrentIndex(i)

    def fechar(self, nome: str) -> None:
        if nome == ROTEIRO or self.indice(nome) < 0:      # o roteiro não fecha
            return
        self.fechando.emit(nome)
        self.retirar(nome).pagina.deleteLater()

    def fechar_todas(self) -> None:
        for aba in list(self.abas):
            self.fechar(aba.nome)
        if self.abas:
            self.barra.setCurrentIndex(0)

    def retirar(self, nome: str) -> Aba:
        """Tira a aba sem destruir a página (para ir ao outro grupo, em `receber`)."""
        i = self.indice(nome)
        aba = self.abas.pop(i)
        self.barra.removeTab(i)
        self.paginas.removeWidget(aba.pagina)
        if isinstance(aba.pagina, EditorTexto):
            aba.pagina.editado.disconnect(self._editado)
        if not self.abas:
            self.paginas.setCurrentWidget(self.vazio)
            self.vazia.emit()
        return aba

    def receber(self, aba: Aba) -> None:
        """Uma aba vinda do outro grupo, com a página como estava. Chega fixa e ativa."""
        if isinstance(aba.pagina, EditorTexto):
            aba.pagina.editado.connect(self._editado)
        aba.fixa = True
        self.abas.append(aba)
        self.paginas.addWidget(aba.pagina)
        i = self.barra.addTab("")
        self._titulo(i)
        self.barra.setCurrentIndex(i)
        self._mudou(i)

    def renomeado(self, antigo: str, novo: str) -> None:
        """Um arquivo, ou uma pasta, mudou de nome: as abas de dentro acompanham."""
        for i, aba in enumerate(self.abas):
            if aba.nome == antigo or aba.nome.startswith(antigo + "/"):
                aba.nome = novo + aba.nome[len(antigo):]
                if isinstance(aba.pagina, (EditorTexto, PaginaOutro)):
                    aba.pagina.nome = aba.nome
                self._titulo(i)

    def apagado(self, nome: str) -> None:
        """Um arquivo, ou uma pasta, saiu do projeto: as abas de dentro fecham sem salvar."""
        for aba in list(self.abas):
            if aba.nome != ROTEIRO and (aba.nome == nome or aba.nome.startswith(nome + "/")):
                if isinstance(aba.pagina, EditorTexto):
                    aba.pagina.salvo()                    # nada a salvar: o arquivo não existe mais
                self.fechar(aba.nome)

    # ------------------------------------------------------------------ por dentro
    def showEvent(self, evento) -> None:
        # O grupo do lado nasce escondido e sem abas: a barra ficaria com altura 0 ao aparecer, sem recalcular.
        self.barra.updateGeometry()
        self.layout().invalidate()
        super().showEvent(evento)

    def _fixar(self, i: int) -> None:
        if not self.abas[i].fixa:
            self.abas[i].fixa = True
            self._titulo(i)

    def _editado(self, nome: str) -> None:
        if (i := self.indice(nome)) >= 0:
            self._fixar(i)                               # editar uma prévia a fixa, como no Sublime

    def _titulo(self, i: int) -> None:
        aba = self.abas[i]
        if aba.nome == ROTEIRO:                           # não fecha: sem o botão, onde quer que esteja
            self.barra.setTabButton(i, QTabBar.RightSide, None)
            self.barra.setTabButton(i, QTabBar.LeftSide, None)
        self.barra.setTabText(i, aba.nome.rpartition("/")[2])
        # Sem `color` em ::tab na folha de estilo: assim a cor por aba vale. A prévia usa a cor do texto, apagada.
        apagada = QColor(self.barra.palette().color(self.barra.foregroundRole()))
        apagada.setAlpha(120)
        self.barra.setTabTextColor(i, QColor() if aba.fixa else apagada)
        dica = "Roteiro principal: texto e cards (não fecha)" if aba.nome == ROTEIRO else aba.nome
        self.barra.setTabToolTip(i, dica + ("" if aba.fixa else " (prévia: dois cliques fixam)"))

    def _mudou(self, i: int) -> None:
        if 0 <= i < len(self.abas):
            self.paginas.setCurrentWidget(self.abas[i].pagina)
            self.aba_mudou.emit(self.abas[i].nome)

    # ------------------------------------------------------------------ arrastar abas entre grupos
    def _puxada(self, i: int) -> None:
        if not 0 <= i < len(self.abas):
            return
        dados = QMimeData()
        dados.setData(TIPO_ABA, self.abas[i].nome.encode())
        drag = QDrag(self)
        drag.setMimeData(dados)
        drag.setPixmap(self.barra.grab(self.barra.tabRect(i)))
        drag.exec(Qt.MoveAction)                           # quem recebe avisa por `aba_solta`; o resultado não importa

    def _de_outro_grupo(self, e) -> str | None:
        if not e.mimeData().hasFormat(TIPO_ABA) or e.source() is self:
            return None
        return bytes(e.mimeData().data(TIPO_ABA).data()).decode()

    def dragEnterEvent(self, e):
        self.dragMoveEvent(e)

    def dragMoveEvent(self, e):
        if self._de_outro_grupo(e) is None:
            e.ignore()
            return
        e.setDropAction(Qt.MoveAction)
        e.accept()
        self._marcar(True)

    def dragLeaveEvent(self, _e):
        self._marcar(False)

    def dropEvent(self, e):
        nome = self._de_outro_grupo(e)
        self._marcar(False)
        if nome is None:
            e.ignore()
            return
        e.setDropAction(Qt.MoveAction)
        e.accept()
        # A troca de grupo mexe no layout: fica para depois do arraste, fora do laço do Qt (drag.exec).
        QTimer.singleShot(0, self, lambda: self.aba_solta.emit(nome))

    def _marcar(self, ligado: bool) -> None:
        if ligado != self._marcado:
            self._marcado = ligado
            self.setProperty("recebendo", ligado)
            self.style().unpolish(self)
            self.style().polish(self)

    def _menu(self, ponto: QPoint) -> None:
        i = self.barra.tabAt(ponto)
        if i < 0:
            return
        nome = self.abas[i].nome
        menu = QMenu(self)
        menu.addAction("Mover para o outro painel", lambda: self.mover_pedido.emit(nome))
        if nome != ROTEIRO:
            menu.addSeparator()
            menu.addAction("Fechar", lambda: self.fechar(nome))
        menu.exec(self.barra.mapToGlobal(ponto))

    def _movida(self, de: int, para: int) -> None:
        self.abas.insert(para, self.abas.pop(de))
