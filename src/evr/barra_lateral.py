"""Barra lateral, como a do Sublime Text: no topo, o projeto aberto (e a troca de projeto); abaixo, os arquivos de
dentro do projeto, em árvore.

Um clique num arquivo abre a aba prévia (`previa`); dois cliques ou Enter fixam a aba (`abrir`). Um clique numa
pasta abre ou fecha a pasta. F2 renomeia, Delete manda para a lixeira; o botão direito e os botões do título criam
pastas e arquivos.

Nomes são pedidos num campo no topo da árvore, como no Sublime (não numa janela): Enter confirma, Esc cancela.
Em "Nova pasta" e "Novo arquivo", / cria pastas dentro de pastas ("A/B/C").

Só mostra e avisa: quem mexe no projeto é o controle de projetos, pelos sinais. Arrastar para a árvore:
- **do gerenciador de arquivos** (arquivos e pastas): `soltos(caminhos, pasta)`, para trazer para dentro do projeto;
- **de dentro da própria árvore:** `movidos(nomes, pasta)`, para levar para outra pasta.
A árvore nunca muda sozinha com o arraste: ela é refeita a partir do projeto depois de cada operação.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Property, QRect, Qt, Signal
from PySide6.QtGui import (QColor, QDragEnterEvent, QDragMoveEvent, QDropEvent, QFont, QFontMetrics, QKeySequence,
                           QPainter, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QStyledItemDelegate, QStyleOptionViewItem, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMenu, QStyle,
                               QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from evr.pacote import ROTEIRO

NOME = Qt.UserRole                       # o nome dentro do projeto ("Pasta/arquivo.md"), ou o caminho da pasta
PASTA = Qt.UserRole + 1                  # True nos itens que são pastas


def _locais(evento) -> list[Path]:
    dados = evento.mimeData()
    if not dados.hasUrls():
        return []
    return [Path(url.toLocalFile()) for url in dados.urls() if url.isLocalFile()]


class _Destaque(QStyledItemDelegate):
    """Desenha o selo ROTEIRO à direita do roteiro principal, para não confundi-lo com os outros .md."""
    SELO = "ROTEIRO"

    def paint(self, pintor: QPainter, opcao: QStyleOptionViewItem, indice) -> None:
        if indice.data(NOME) != ROTEIRO:
            super().paint(pintor, opcao, indice)
            return
        cor = self.parent().corRoteiro
        fonte = QFont(opcao.font)
        fonte.setPointSizeF(max(6.0, fonte.pointSizeF() * 0.7))
        fonte.setBold(True)
        fonte.setLetterSpacing(QFont.PercentageSpacing, 108)
        medidas = QFontMetrics(fonte)
        largura = medidas.horizontalAdvance(self.SELO) + 10
        altura = medidas.height() + 2
        selo = QRect(opcao.rect.right() - largura - 6, opcao.rect.center().y() - altura // 2, largura, altura)
        estreita = QStyleOptionViewItem(opcao)
        estreita.rect = opcao.rect.adjusted(0, 0, -(largura + 10), 0)   # o nome não passa por baixo do selo
        super().paint(pintor, estreita, indice)
        pintor.save()
        pintor.setRenderHint(QPainter.Antialiasing)
        pintor.setPen(QPen(cor, 1))
        fundo = QColor(cor)
        fundo.setAlpha(40)
        pintor.setBrush(fundo)
        pintor.drawRoundedRect(selo.adjusted(0, 0, -1, -1), 3, 3)
        pintor.setFont(fonte)
        pintor.drawText(selo, Qt.AlignCenter, self.SELO)
        pintor.restore()


class ArvoreArquivos(QTreeWidget):
    soltos = Signal(list, str)           # caminhos do computador, pasta do projeto ("" = raiz)
    movidos = Signal(list, str)          # nomes dentro do projeto, pasta do projeto

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setAnimated(False)
        self.setIndentation(16)
        self.setExpandsOnDoubleClick(False)               # um clique abre e fecha a pasta
        self.abertas: set[str] = set()                # pastas abertas, mantidas ao refazer a árvore
        self.itemExpanded.connect(lambda i: self.abertas.add(i.data(0, NOME)))
        self.itemCollapsed.connect(lambda i: self.abertas.discard(i.data(0, NOME)))
        self._cor_roteiro = QColor("#d9a441")
        self.setItemDelegate(_Destaque(self))

    # A cor do destaque do roteiro vem da folha de estilo (qproperty-corRoteiro), e acompanha o tema.
    def _ler_cor(self) -> QColor:
        return self._cor_roteiro

    def _mudar_cor(self, cor: QColor) -> None:
        self._cor_roteiro = QColor(cor)
        if (item := self.item_de(ROTEIRO)) is not None:
            item.setForeground(0, self._cor_roteiro)
        self.viewport().update()

    corRoteiro = Property(QColor, _ler_cor, _mudar_cor)

    # ------------------------------------------------------------------ montar
    def mostrar(self, nomes: list[str], pastas_vazias: list[str] = ()) -> None:
        selecionados = {i.data(0, NOME) for i in self.selectedItems()}
        self.clear()
        pastas: dict[str, QTreeWidgetItem] = {}
        icone_pasta = self.style().standardIcon(QStyle.SP_DirIcon)
        icone_arquivo = self.style().standardIcon(QStyle.SP_FileIcon)

        def pasta(caminho: str) -> QTreeWidgetItem | None:
            if not caminho:
                return None
            if caminho not in pastas:
                acima, _, nome = caminho.rpartition("/")
                item = QTreeWidgetItem([nome])
                item.setData(0, NOME, caminho)
                item.setData(0, PASTA, True)
                item.setIcon(0, icone_pasta)
                pai = pasta(acima)
                (pai.addChild(item) if pai else self.addTopLevelItem(item))
                pastas[caminho] = item
            return pastas[caminho]

        for caminho in sorted(pastas_vazias, key=str.casefold):
            pasta(caminho)
        # Em cada nível, pastas primeiro, depois arquivos, sem diferenciar maiúsculas.
        for nome in sorted(nomes, key=lambda n: [(0 if i < n.count("/") else 1, p.casefold())
                                                 for i, p in enumerate(n.split("/"))]):
            acima, _, arquivo = nome.rpartition("/")
            item = QTreeWidgetItem([arquivo])
            item.setData(0, NOME, nome)
            item.setData(0, PASTA, False)
            item.setIcon(0, icone_arquivo)
            item.setFlags(item.flags() & ~Qt.ItemIsDropEnabled)
            if nome == ROTEIRO:                           # em destaque e sempre no topo, acima das pastas
                fonte = QFont(item.font(0))
                fonte.setBold(True)
                item.setFont(0, fonte)
                item.setForeground(0, self._cor_roteiro)
                item.setToolTip(0, "Roteiro principal: abre na mesa, com texto e cards")
                self.insertTopLevelItem(0, item)
                continue
            pai = pasta(acima)
            (pai.addChild(item) if pai else self.addTopLevelItem(item))
        for caminho, item in pastas.items():
            item.setExpanded(caminho in self.abertas)
        for item in self._todos():
            if item.data(0, NOME) in selecionados:
                item.setSelected(True)

    def _todos(self) -> list[QTreeWidgetItem]:
        itens, pilha = [], [self.topLevelItem(i) for i in range(self.topLevelItemCount())]
        while pilha:
            item = pilha.pop()
            itens.append(item)
            pilha.extend(item.child(i) for i in range(item.childCount()))
        return itens

    def item_de(self, nome: str) -> QTreeWidgetItem | None:
        return next((i for i in self._todos() if i.data(0, NOME) == nome), None)

    @staticmethod
    def pasta_de(item: QTreeWidgetItem | None) -> str:
        """Onde soltar: na própria pasta, na pasta do arquivo, ou na raiz."""
        if item is None:
            return ""
        nome = item.data(0, NOME)
        return nome if item.data(0, PASTA) else nome.rpartition("/")[0]

    def selecionar(self, nome: str) -> None:
        """Seleciona `nome`, abrindo as pastas de cima e rolando até ele, com o foco na árvore."""
        item = self.item_de(nome)
        if item is None:
            return
        pai = item.parent()
        while pai is not None:
            pai.setExpanded(True)
            pai = pai.parent()
        self.setCurrentItem(item)
        self.scrollToItem(item)
        self.setFocus()

    def selecionados(self) -> list[str]:
        """Os nomes selecionados, sem os que já estão dentro de uma pasta selecionada."""
        nomes = sorted(i.data(0, NOME) for i in self.selectedItems())
        return [n for n in nomes if not any(n.startswith(o + "/") for o in nomes if o != n)]

    # ------------------------------------------------------------------ arrastar e soltar
    def dragEnterEvent(self, evento: QDragEnterEvent) -> None:
        if evento.source() is self or _locais(evento):
            evento.setDropAction(Qt.CopyAction)
            evento.accept()
        else:
            evento.ignore()

    def dragMoveEvent(self, evento: QDragMoveEvent) -> None:
        super().dragMoveEvent(evento)                    # desenha a marca de destino
        if evento.source() is self or _locais(evento):
            evento.setDropAction(Qt.CopyAction)
            evento.accept()
        else:
            evento.ignore()

    def dropEvent(self, evento: QDropEvent) -> None:
        pasta = self.pasta_de(self.itemAt(evento.position().toPoint()))
        # A árvore não muda sozinha (nada de MoveAction): o controle faz a operação e manda refazer.
        evento.setDropAction(Qt.CopyAction)
        evento.accept()
        if evento.source() is self:
            self.movidos.emit(self.selecionados(), pasta)
        elif caminhos := _locais(evento):
            self.soltos.emit(caminhos, pasta)


class BarraLateral(QWidget):
    projeto_escolhido = Signal(object)   # Path do projeto, ou None para "Todos os projetos…"
    previa = Signal(str)                 # um clique num arquivo
    abrir = Signal(str)                  # dois cliques ou Enter num arquivo
    abrir_ao_lado = Signal(str)          # no grupo de abas do lado, para ler dois arquivos juntos
    apagar = Signal(list)                # Delete
    renomear = Signal(str, str)          # nome atual, nome novo
    nova_pasta = Signal(str, str)        # dentro de qual pasta ("" = raiz), nome digitado (pode ter /)
    novo_arquivo = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.setObjectName("barra_lateral")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumWidth(200)
        self.resize(260, self.height())
        self.projetos = QComboBox()
        self.projetos.setObjectName("projetos")
        self.projetos.setToolTip("Trocar de projeto")
        self.projetos.activated.connect(self._escolhido)
        titulo = QLabel("ARQUIVOS")
        titulo.setObjectName("titulo_arquivos")
        self.botao_arquivo = QToolButton(text="+")
        self.botao_arquivo.setToolTip("Novo arquivo")
        self.botao_arquivo.clicked.connect(lambda: self.pedir_novo_arquivo(self._pasta_atual()))
        self.botao_pasta = QToolButton()
        self.botao_pasta.setIcon(self.style().standardIcon(QStyle.SP_FileDialogNewFolder))
        self.botao_pasta.setToolTip("Nova pasta")
        self.botao_pasta.clicked.connect(lambda: self.pedir_nova_pasta(self._pasta_atual()))
        linha_titulo = QHBoxLayout()
        linha_titulo.setContentsMargins(0, 0, 0, 0)
        linha_titulo.addWidget(titulo, 1)
        linha_titulo.addWidget(self.botao_arquivo)
        linha_titulo.addWidget(self.botao_pasta)
        # O campo do nome, no topo da árvore; escondido até ser pedido.
        self.rotulo_campo = QLabel()
        self.rotulo_campo.setObjectName("rotulo_campo")
        self.rotulo_campo.setWordWrap(True)
        self.campo = QLineEdit()
        self.campo.setObjectName("campo_nome")
        self.campo.returnPressed.connect(self._confirmar)
        QShortcut(QKeySequence("Escape"), self.campo, context=Qt.WidgetShortcut).activated.connect(self.cancelar)
        self._pedido: tuple[str, str] | None = None        # (o que fazer, onde ou qual)
        self.rotulo_campo.hide()
        self.campo.hide()
        self.arvore = ArvoreArquivos()
        self.dica = QLabel("Arraste arquivos e pastas para cá")
        self.dica.setObjectName("dica")
        self.dica.setWordWrap(True)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(10, 10, 10, 10)
        coluna.setSpacing(8)
        coluna.addWidget(self.projetos)
        coluna.addLayout(linha_titulo)
        coluna.addWidget(self.rotulo_campo)
        coluna.addWidget(self.campo)
        coluna.addWidget(self.arvore, 1)
        coluna.addWidget(self.dica)
        self.arvore.itemClicked.connect(self._clicado)
        self.arvore.itemDoubleClicked.connect(self._fixado)
        for tecla in ("Return", "Enter"):
            QShortcut(QKeySequence(tecla), self.arvore, context=Qt.WidgetShortcut).activated.connect(
                lambda: self._fixado(self.arvore.currentItem()))
        QShortcut(QKeySequence("F2"), self.arvore, context=Qt.WidgetShortcut).activated.connect(
            lambda: self.pedir_renomear(self.arvore.currentItem().data(0, NOME)) if self.arvore.currentItem() else None)
        self.arvore.setContextMenuPolicy(Qt.CustomContextMenu)
        self.arvore.customContextMenuRequested.connect(self._menu)
        QShortcut(QKeySequence.Delete, self.arvore, context=Qt.WidgetShortcut).activated.connect(
            lambda: self.apagar.emit(self.arvore.selecionados()) if self.arvore.selecionados() else None)

    def mostrar_projetos(self, itens: list[tuple[str, Path]], atual: Path | None) -> None:
        self.projetos.blockSignals(True)
        self.projetos.clear()
        for nome, caminho in itens:
            self.projetos.addItem(nome, str(caminho))
            self.projetos.setItemData(self.projetos.count() - 1, str(caminho), Qt.ToolTipRole)
        self.projetos.insertSeparator(self.projetos.count())
        self.projetos.addItem("Todos os projetos…", None)
        indice = self.projetos.findData(str(atual)) if atual is not None else -1
        self.projetos.setCurrentIndex(max(indice, 0))
        self.projetos.blockSignals(False)

    def mostrar_arquivos(self, nomes: list[str], pastas: list[str] = ()) -> None:
        self.arvore.mostrar(nomes, pastas)
        self.dica.setVisible(len(nomes) <= 1)

    def _escolhido(self, indice: int) -> None:
        dado = self.projetos.itemData(indice)
        self.projeto_escolhido.emit(Path(dado) if dado else None)

    # ------------------------------------------------------------------ o campo do nome
    def pedir_nova_pasta(self, dentro: str = "") -> None:
        self._pedir("pasta", dentro, f"Nova pasta em {_onde(dentro)}\nUse / para criar subpastas", "Nome da pasta", "")

    def pedir_novo_arquivo(self, dentro: str = "") -> None:
        self._pedir("arquivo", dentro, f"Novo arquivo em {_onde(dentro)}\nUse / para criar pastas", "Nome do arquivo", "")

    def pedir_renomear(self, nome: str) -> None:
        if nome == ROTEIRO:
            return                                         # o roteiro principal não muda de nome
        atual = nome.rpartition("/")[2]
        self._pedir("renomear", nome, f"Renomear {atual}", "Novo nome", atual)

    def _pedir(self, acao: str, alvo: str, rotulo: str, dica: str, atual: str) -> None:
        self._pedido = (acao, alvo)
        self.rotulo_campo.setText(rotulo)
        self.campo.setPlaceholderText(dica)
        self.campo.setText(atual)
        self.rotulo_campo.show()
        self.campo.show()
        self.campo.setFocus()
        base = atual.rfind(".")
        self.campo.setSelection(0, base if base > 0 else len(atual))   # o nome, sem a extensão

    def cancelar(self) -> None:
        self._pedido = None
        self.rotulo_campo.hide()
        self.campo.hide()
        self.arvore.setFocus()

    def _confirmar(self) -> None:
        if self._pedido is None:
            return
        texto = self.campo.text().strip()
        if not texto.strip("/ "):
            return                                         # vazio: o campo continua esperando
        acao, alvo = self._pedido
        self.cancelar()
        {"pasta": self.nova_pasta, "arquivo": self.novo_arquivo, "renomear": self.renomear}[acao].emit(alvo, texto)

    def _pasta_atual(self) -> str:
        return self.arvore.pasta_de(self.arvore.currentItem())

    def _clicado(self, item: QTreeWidgetItem, _coluna: int = 0) -> None:
        if item.data(0, PASTA):
            item.setExpanded(not item.isExpanded())
        else:
            self.previa.emit(item.data(0, NOME))

    def _fixado(self, item: QTreeWidgetItem | None, _coluna: int = 0) -> None:
        if item is not None and not item.data(0, PASTA):
            self.abrir.emit(item.data(0, NOME))

    def _menu(self, ponto) -> None:
        item = self.arvore.itemAt(ponto)
        pasta = self.arvore.pasta_de(item)
        menu = QMenu(self)
        if item is not None and not item.data(0, PASTA):
            menu.addAction("Abrir", lambda: self.abrir.emit(item.data(0, NOME)))
            if item.data(0, NOME) != ROTEIRO:
                menu.addAction("Abrir no outro painel", lambda: self.abrir_ao_lado.emit(item.data(0, NOME)))
            menu.addSeparator()
        menu.addAction("Novo arquivo", lambda: self.pedir_novo_arquivo(pasta))
        menu.addAction("Nova pasta", lambda: self.pedir_nova_pasta(pasta))
        if item is not None:
            menu.addSeparator()
            menu.addAction("Renomear", lambda: self.pedir_renomear(item.data(0, NOME)))
            menu.addAction("Mover para a lixeira", lambda: self.apagar.emit(self.arvore.selecionados()))
        menu.exec(self.arvore.viewport().mapToGlobal(ponto))


def _onde(pasta: str) -> str:
    return pasta if pasta else "raiz do projeto"
