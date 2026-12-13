"""Lista de projetos: os arquivos da pasta do EVR e os recentes de outros lugares.

À esquerda, a lista (busca, colunas ordenáveis); à direita, os detalhes do projeto selecionado e o que dá para fazer
com ele. Apagar e renomear acontecem aqui mesmo, e a lista se atualiza sem fechar o diálogo. O projeto aberto aparece
na lista, mas não pode ser apagado nem renomeado: o salvamento automático está gravando nele.

Atalhos na lista: Enter abre, F2 renomeia, Delete manda para a lixeira, Shift+Delete apaga de vez.
"""

from __future__ import annotations

import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from evr.projetos import Biblioteca, ErroProjeto, ItemProjeto, resumir

ABRIR, NOVO, OUTRO_ARQUIVO, IMPORTAR = "abrir", "novo", "outro_arquivo", "importar"
COL_NOME, COL_CRIADO, COL_MODIFICADO = range(3)
_ORDEM = Qt.UserRole + 1                 # valor usado para ordenar cada coluna


@dataclass(frozen=True)
class Escolha:
    acao: str                            # ABRIR, NOVO, OUTRO_ARQUIVO ou IMPORTAR
    caminho: Path | None = None          # só em ABRIR


def quando(momento: float | None, agora: float | None = None) -> str:
    if momento is None:
        return "—"
    agora = time.time() if agora is None else agora
    dia = lambda t: time.strftime("%Y%m%d", time.localtime(t))   # noqa: E731
    if dia(momento) == dia(agora):
        return time.strftime("hoje, %H:%M", time.localtime(momento))
    if dia(momento) == dia(agora - 86_400):
        return time.strftime("ontem, %H:%M", time.localtime(momento))
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(momento))


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n:,} {um if n == 1 else varios}".replace(",", ".")


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).casefold()


# ====================================================================== perguntas (os testes trocam por respostas)

def confirmar(pai: QWidget, titulo: str, texto: str, botao: str, *, perigo: bool = False) -> bool:
    caixa = QMessageBox(QMessageBox.Warning if perigo else QMessageBox.Question, titulo, texto, QMessageBox.Cancel, pai)
    caixa.button(QMessageBox.Cancel).setText("Cancelar")
    sim = caixa.addButton(botao, QMessageBox.DestructiveRole if perigo else QMessageBox.AcceptRole)
    # No que não tem volta, Enter cancela: apagar exige escolher o botão.
    caixa.setDefaultButton(QMessageBox.Cancel if perigo else sim)
    caixa.exec()
    return caixa.clickedButton() is sim


def pedir_nome(pai: QWidget, atual: str) -> str | None:
    nome, ok = QInputDialog.getText(pai, "Renomear projeto", "Novo nome do projeto", QLineEdit.Normal, atual)
    return nome.strip() if ok and nome.strip() else None


def informar(pai: QWidget, titulo: str, texto: str) -> None:
    QMessageBox.warning(pai, titulo, texto)


def mostrar_na_pasta(caminho: Path) -> None:
    """Abre a pasta onde está o arquivo do projeto."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(caminho).parent)))


# ====================================================================== diálogo

class _Linha(QTreeWidgetItem):
    """Ordena pelas datas de verdade, e não pelo texto exibido."""

    def __lt__(self, outra: QTreeWidgetItem) -> bool:
        coluna = self.treeWidget().sortColumn() if self.treeWidget() else COL_NOME
        return (self.data(coluna, _ORDEM), self.text(COL_NOME)) < (outra.data(coluna, _ORDEM), outra.text(COL_NOME))


class DialogoProjetos(QDialog):
    confirmar = staticmethod(confirmar)
    pedir_nome = staticmethod(pedir_nome)
    informar = staticmethod(informar)
    mostrar_na_pasta = staticmethod(mostrar_na_pasta)

    def __init__(self, pai: QWidget | None, biblioteca: Biblioteca, atual: Path | None):
        super().__init__(pai)
        self.biblioteca = biblioteca
        self.atual = Path(atual).resolve() if atual is not None else None
        self.setWindowTitle("Projetos")
        self.setModal(True)
        self.resize(980, 560)
        self.escolha: Escolha | None = None
        self._itens: dict[str, ItemProjeto] = {}

        # ------------------------------------------------------------ lista
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Buscar pelo nome")
        self.busca.setClearButtonEnabled(True)
        self.busca.setAccessibleName("Buscar projeto pelo nome")
        self.busca.textChanged.connect(self._filtrar)
        self.contagem = QLabel()
        self.contagem.setProperty("suave", True)

        self.lista = QTreeWidget()
        self.lista.setHeaderLabels(["Projeto", "Criado", "Modificado"])
        self.lista.setRootIsDecorated(False)
        self.lista.setUniformRowHeights(True)
        self.lista.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lista.setAccessibleName("Lista de projetos")
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_de_contexto)
        cabecalho = self.lista.header()
        cabecalho.setSectionResizeMode(COL_NOME, QHeaderView.Stretch)
        cabecalho.setSectionResizeMode(COL_CRIADO, QHeaderView.ResizeToContents)
        cabecalho.setSectionResizeMode(COL_MODIFICADO, QHeaderView.ResizeToContents)
        self.lista.setSortingEnabled(True)
        self.lista.sortByColumn(COL_MODIFICADO, Qt.DescendingOrder)
        self.lista.itemActivated.connect(lambda *_: self._abrir())
        self.lista.currentItemChanged.connect(lambda *_: self._atualizar())

        self.vazio = QLabel()
        self.vazio.setProperty("suave", True)
        self.vazio.setWordWrap(True)

        esquerda = QVBoxLayout()
        topo = QHBoxLayout()
        topo.addWidget(self.busca, 1)
        topo.addWidget(self.contagem)
        esquerda.addLayout(topo)
        esquerda.addWidget(self.lista, 1)
        esquerda.addWidget(self.vazio)

        # ------------------------------------------------------------ detalhes
        self.detalhes = QFrame()
        self.detalhes.setObjectName("detalhes")
        self.detalhes.setMinimumWidth(320)
        self.nome = QLabel()
        self.nome.setObjectName("nome_projeto")
        self.nome.setWordWrap(True)
        self.selo = QLabel()
        self.selo.setObjectName("selo")
        self.local = QLabel()
        self.local.setProperty("suave", True)
        self.local.setWordWrap(True)
        self.local.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info = {chave: QLabel() for chave in ("criado", "modificado", "palavras", "cards", "copias")}
        formulario = QFormLayout()
        formulario.setHorizontalSpacing(16)
        formulario.setVerticalSpacing(6)
        for chave, rotulo in (("criado", "Criado"), ("modificado", "Modificado"), ("palavras", "Roteiro"),
                              ("cards", "Cards"), ("copias", "Cópias de segurança")):
            titulo = QLabel(rotulo)
            titulo.setProperty("suave", True)
            formulario.addRow(titulo, self.info[chave])

        self.botao_abrir = self._botao("Abrir", self._abrir, principal=True)
        self.botao_renomear = self._botao("Renomear…", self._renomear)
        self.botao_mostrar = self._botao("Mostrar na pasta", self._mostrar)
        self.botao_esquecer = self._botao("Remover da lista", self._esquecer)
        self.botao_lixeira = self._botao("Mover para a lixeira", lambda: self._apagar(permanente=False))
        self.botao_apagar = self._botao("Apagar permanentemente…", lambda: self._apagar(permanente=True), perigo=True)
        self.botao_esquecer.setToolTip("Tira o projeto da lista sem apagar o arquivo")
        self.motivo = QLabel()
        self.motivo.setProperty("suave", True)
        self.motivo.setWordWrap(True)

        lado = QVBoxLayout(self.detalhes)
        lado.setContentsMargins(20, 18, 20, 18)
        cima = QHBoxLayout()
        cima.addWidget(self.nome, 1)
        cima.addWidget(self.selo, 0, Qt.AlignTop)
        lado.addLayout(cima)
        lado.addWidget(self.local)
        lado.addSpacing(10)
        lado.addLayout(formulario)
        lado.addSpacing(14)
        lado.addWidget(self.botao_abrir)
        for botao in (self.botao_renomear, self.botao_mostrar, self.botao_esquecer):
            lado.addWidget(botao)
        lado.addStretch(1)
        lado.addWidget(self.motivo)
        separador = QFrame()
        separador.setObjectName("separador")
        separador.setFixedHeight(1)
        lado.addWidget(separador)
        lado.addWidget(self.botao_lixeira)
        lado.addWidget(self.botao_apagar)

        # ------------------------------------------------------------ rodapé
        self.botoes = QDialogButtonBox(QDialogButtonBox.Close)
        self.botoes.button(QDialogButtonBox.Close).setText("Fechar")
        self.botao_novo = self.botoes.addButton("Novo projeto…", QDialogButtonBox.ActionRole)
        self.botao_outra = self.botoes.addButton("Abrir arquivo…", QDialogButtonBox.ActionRole)
        self.botao_importar = self.botoes.addButton("Importar pasta…", QDialogButtonBox.ActionRole)
        self.botao_importar.setToolTip("Cria um projeto com os arquivos de uma pasta; a pasta fica como está")
        self.botao_novo.clicked.connect(lambda: self._fechar(Escolha(NOVO)))
        self.botao_outra.clicked.connect(lambda: self._fechar(Escolha(OUTRO_ARQUIVO)))
        self.botao_importar.clicked.connect(lambda: self._fechar(Escolha(IMPORTAR)))
        self.botoes.rejected.connect(self.reject)

        meio = QHBoxLayout()
        meio.setSpacing(16)
        meio.addLayout(esquerda, 3)
        meio.addWidget(self.detalhes, 2)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(18, 18, 18, 14)
        coluna.addLayout(meio, 1)
        coluna.addWidget(self.botoes)

        for tecla, funcao in ((QKeySequence.Delete, lambda: self._apagar(permanente=False)),
                              ("Shift+Delete", lambda: self._apagar(permanente=True)),
                              ("F2", self._renomear)):
            atalho = QShortcut(QKeySequence(tecla), self.lista, context=Qt.WidgetShortcut)
            atalho.activated.connect(funcao)
        QShortcut(QKeySequence.Find, self, context=Qt.WindowShortcut).activated.connect(self.busca.setFocus)

        self._recarregar()
        self.lista.setFocus()

    def _botao(self, texto: str, funcao, *, principal: bool = False, perigo: bool = False) -> QPushButton:
        botao = QPushButton(texto)
        botao.setProperty("principal", principal)
        botao.setProperty("perigo", perigo)
        botao.setAutoDefault(False)
        botao.clicked.connect(funcao)
        return botao

    # ------------------------------------------------------------------ montar a lista
    def _recarregar(self, selecionar: Path | None = None) -> None:
        """Lê a lista de novo do disco. Seleciona `selecionar` ou, se ele sumiu, o primeiro projeto que pode ser
        aberto."""
        self.lista.setSortingEnabled(False)
        self.lista.clear()
        self._itens.clear()
        for item in self.biblioteca.listar():
            aberto = item.caminho == self.atual
            linha = _Linha([item.nome, quando(item.criado), quando(item.modificado)])
            linha.setData(COL_NOME, Qt.UserRole, str(item.caminho))
            linha.setData(COL_NOME, _ORDEM, item.nome.casefold())
            linha.setData(COL_CRIADO, _ORDEM, item.criado or 0.0)
            linha.setData(COL_MODIFICADO, _ORDEM, item.modificado)
            linha.setToolTip(COL_NOME, str(item.caminho))
            if aberto:
                linha.setText(COL_NOME, f"{item.nome}  ·  aberto")
                fonte = linha.font(COL_NOME)
                fonte.setItalic(True)
                for c in range(3):
                    linha.setFont(c, fonte)
            self._itens[str(item.caminho)] = item
            self.lista.addTopLevelItem(linha)
        self.lista.setSortingEnabled(True)
        alvo = self._linha_de(selecionar) if selecionar is not None else None
        self.lista.setCurrentItem(alvo or next(self._visiveis(abriveis=True), None))
        self._filtrar()

    def _linha_de(self, pasta: Path) -> QTreeWidgetItem | None:
        for i in range(self.lista.topLevelItemCount()):
            if self.lista.topLevelItem(i).data(COL_NOME, Qt.UserRole) == str(pasta):
                return self.lista.topLevelItem(i)
        return None

    def _visiveis(self, *, abriveis: bool = False):
        for i in range(self.lista.topLevelItemCount()):
            linha = self.lista.topLevelItem(i)
            if not linha.isHidden() and not (abriveis and self._pasta(linha) == self.atual):
                yield linha

    def _filtrar(self) -> None:
        busca = _sem_acentos(self.busca.text().strip())
        for i in range(self.lista.topLevelItemCount()):
            linha = self.lista.topLevelItem(i)
            linha.setHidden(bool(busca) and busca not in _sem_acentos(self._item(linha).nome))
        atual = self.lista.currentItem()
        if atual is None or atual.isHidden():
            self.lista.setCurrentItem(next(self._visiveis(abriveis=True), None) or next(self._visiveis(), None))
        total, visiveis = self.lista.topLevelItemCount(), sum(1 for _ in self._visiveis())
        self.contagem.setText(_plural(total, "projeto", "projetos") if visiveis == total
                              else f"{visiveis} de {total}")
        if visiveis == 0:
            self.vazio.setText("Nenhum projeto com esse nome." if total else
                               "Nenhum projeto ainda. Crie um novo, abra um arquivo ou importe uma pasta.")
        elif not any(self._visiveis(abriveis=True)) and not busca:
            self.vazio.setText("Nenhum outro projeto. Crie um novo, abra um arquivo ou importe uma pasta.")
        else:
            self.vazio.setText("")
        self.vazio.setVisible(bool(self.vazio.text()))
        self._atualizar()

    # ------------------------------------------------------------------ detalhes
    @staticmethod
    def _pasta(linha: QTreeWidgetItem) -> Path:
        return Path(linha.data(COL_NOME, Qt.UserRole))

    def _item(self, linha: QTreeWidgetItem) -> ItemProjeto:
        return self._itens[linha.data(COL_NOME, Qt.UserRole)]

    def _selecionado(self) -> ItemProjeto | None:
        linha = self.lista.currentItem()
        return self._item(linha) if linha is not None and not linha.isHidden() else None

    def _atualizar(self) -> None:
        item = self._selecionado()
        self.detalhes.setVisible(item is not None)
        if item is None:
            return
        aberto = item.caminho == self.atual
        self.nome.setText(item.nome)
        self.selo.setText("Aberto agora" if aberto else ("Pasta do EVR" if item.interno else "Outro lugar"))
        self.local.setText(str(item.caminho))
        self.local.setToolTip(str(item.caminho))
        self.info["criado"].setText(quando(item.criado) if item.criado is not None else "o sistema não informa")
        self.info["modificado"].setText(quando(item.modificado))
        resumo = resumir(item.caminho)
        if resumo is None:
            self.info["palavras"].setText("não foi possível ler")
            self.info["cards"].setText("—")
        else:
            self.info["palavras"].setText(_plural(resumo.palavras, "palavra", "palavras"))
            self.info["cards"].setText(f"{resumo.esquerda} à esquerda, {resumo.direita} à direita")
        self.info["copias"].setText(str(len(self.biblioteca.copias(item.caminho))))

        self.botao_abrir.setEnabled(not aberto)
        self.botao_renomear.setEnabled(not aberto)
        self.botao_esquecer.setVisible(not item.interno)
        self.botao_esquecer.setEnabled(not aberto)
        self.botao_lixeira.setEnabled(not aberto)
        self.botao_apagar.setEnabled(not aberto)
        self.motivo.setText("Este projeto está aberto. Para apagá-lo ou renomeá-lo, abra outro antes." if aberto else "")
        self.motivo.setVisible(aberto)

    def _menu_de_contexto(self, ponto) -> None:
        linha = self.lista.itemAt(ponto)
        if linha is None:
            return
        self.lista.setCurrentItem(linha)
        menu = QMenu(self)
        for botao in (self.botao_abrir, self.botao_renomear, self.botao_mostrar, self.botao_esquecer, None,
                      self.botao_lixeira, self.botao_apagar):
            if botao is None:
                menu.addSeparator()
            elif botao.isVisibleTo(self.detalhes):
                acao = menu.addAction(botao.text(), botao.click)
                acao.setEnabled(botao.isEnabled())
        menu.exec(self.lista.viewport().mapToGlobal(ponto))

    # ------------------------------------------------------------------ ações
    def _pode_mexer(self) -> ItemProjeto | None:
        item = self._selecionado()
        return item if item is not None and item.caminho != self.atual else None

    def _abrir(self) -> None:
        if (item := self._pode_mexer()) is not None:
            self._fechar(Escolha(ABRIR, item.caminho))

    def _renomear(self) -> None:
        if (item := self._pode_mexer()) is None:
            return
        nome = self.pedir_nome(self, item.nome)
        if nome is None or nome == item.nome:
            return
        try:
            nova = self.biblioteca.renomear(item.caminho, nome)
        except (ErroProjeto, OSError) as exc:
            self.informar(self, "Não foi possível renomear", str(exc))
            return
        self._recarregar(selecionar=nova)

    def _mostrar(self) -> None:
        if (item := self._selecionado()) is not None:
            self.mostrar_na_pasta(item.caminho)

    def _esquecer(self) -> None:
        if (item := self._pode_mexer()) is not None and not item.interno:
            self.biblioteca.esquecer(item.caminho)
            self._recarregar()

    def _apagar(self, *, permanente: bool) -> None:
        if (item := self._pode_mexer()) is None:
            return
        if permanente:
            resumo = resumir(item.caminho)
            conteudo = (f"O roteiro tem {_plural(resumo.palavras, 'palavra', 'palavras')} e "
                        f"{_plural(resumo.esquerda + resumo.direita, 'card', 'cards')}. " if resumo else "")
            ok = self.confirmar(self, "Apagar permanentemente",
                                f"Apagar “{item.nome}” de vez?\n\n{conteudo}O projeto e as cópias de segurança dele "
                                f"serão apagados e não vão para a lixeira. Não dá para desfazer.",
                                "Apagar permanentemente", perigo=True)
        else:
            ok = self.confirmar(self, "Mover para a lixeira",
                                f"Mover “{item.nome}” para a lixeira?\n\nDá para recuperá-lo pela lixeira do sistema.",
                                "Mover para a lixeira")
        if not ok:
            return
        vizinha = self._vizinha()
        try:
            self.biblioteca.apagar(item.caminho, permanente=permanente)
        except (ErroProjeto, OSError) as exc:
            self.informar(self, "Não foi possível apagar", str(exc))
            self._recarregar(selecionar=item.caminho)
            return
        self._recarregar(selecionar=vizinha)

    def _vizinha(self) -> Path | None:
        """A linha que ocupa o lugar da selecionada depois de apagá-la: a de baixo ou, na última, a de cima. Pula o
        projeto aberto, que não pode ser apagado."""
        atual = self.lista.currentItem()
        visiveis = [linha for linha in self._visiveis() if linha is atual or self._pasta(linha) != self.atual]
        if atual not in visiveis or len(visiveis) < 2:
            return None
        i = visiveis.index(atual)
        return self._pasta(visiveis[i + 1] if i + 1 < len(visiveis) else visiveis[i - 1])

    def _fechar(self, escolha: Escolha) -> None:
        self.escolha = escolha
        self.accept()


def escolher_projeto(pai: QWidget | None, biblioteca: Biblioteca, atual: Path | None) -> Escolha | None:
    dialogo = DialogoProjetos(pai, biblioteca, atual)
    try:
        dialogo.exec()
        return dialogo.escolha
    finally:
        dialogo.deleteLater()
