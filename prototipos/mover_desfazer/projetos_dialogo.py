"""Lista de projetos: as pastas da pasta do EVR e os recentes de outros lugares."""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QLabel, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from projetos import ItemProjeto

ABRIR, NOVO, OUTRA_PASTA = "abrir", "novo", "outra_pasta"


@dataclass(frozen=True)
class Escolha:
    acao: str                            # ABRIR, NOVO ou OUTRA_PASTA
    pasta: Path | None = None            # só em ABRIR


def quando(momento: float, agora: float | None = None) -> str:
    agora = time.time() if agora is None else agora
    if time.strftime("%Y%m%d", time.localtime(momento)) == time.strftime("%Y%m%d", time.localtime(agora)):
        return time.strftime("hoje, %H:%M", time.localtime(momento))
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(momento))


class DialogoProjetos(QDialog):
    def __init__(self, pai: QWidget | None, itens: list[ItemProjeto], atual: Path | None):
        super().__init__(pai)
        self.setWindowTitle("Projetos")
        self.setModal(True)
        self.resize(760, 440)
        self.escolha: Escolha | None = None

        self.lista = QTreeWidget()
        self.lista.setHeaderLabels(["Projeto", "Onde está", "Modificado"])
        self.lista.setRootIsDecorated(False)
        self.lista.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lista.setAccessibleName("Lista de projetos")
        cabecalho = self.lista.header()
        cabecalho.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        cabecalho.setSectionResizeMode(1, QHeaderView.Stretch)
        cabecalho.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        for item in itens:
            aberto = atual is not None and item.pasta == atual
            linha = QTreeWidgetItem([item.nome + (" (aberto)" if aberto else ""),
                                     "Pasta do EVR" if item.interno else str(item.pasta), quando(item.modificado)])
            linha.setData(0, Qt.UserRole, str(item.pasta))
            linha.setToolTip(1, str(item.pasta))
            if aberto:
                linha.setFlags(linha.flags() & ~Qt.ItemIsEnabled)
            self.lista.addTopLevelItem(linha)
        self.lista.itemDoubleClicked.connect(lambda *_: self._abrir())
        self.lista.currentItemChanged.connect(lambda *_: self._atualizar())

        self.vazio = QLabel("Nenhum outro projeto. Crie um novo ou abra uma pasta de projeto.")
        self.vazio.setVisible(not any(self._abriveis()))

        self.botoes = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.botao_abrir = self.botoes.addButton("Abrir", QDialogButtonBox.AcceptRole)
        self.botao_novo = self.botoes.addButton("Novo projeto…", QDialogButtonBox.ActionRole)
        self.botao_outra = self.botoes.addButton("Abrir de outra pasta…", QDialogButtonBox.ActionRole)
        self.botao_abrir.clicked.connect(self._abrir)
        self.botao_novo.clicked.connect(lambda: self._fechar(Escolha(NOVO)))
        self.botao_outra.clicked.connect(lambda: self._fechar(Escolha(OUTRA_PASTA)))
        self.botoes.rejected.connect(self.reject)

        coluna = QVBoxLayout(self)
        coluna.addWidget(self.lista)
        coluna.addWidget(self.vazio)
        coluna.addWidget(self.botoes)
        primeiro = next(self._abriveis(), None)
        if primeiro is not None:
            self.lista.setCurrentItem(primeiro)
        self._atualizar()

    def _abriveis(self):
        for i in range(self.lista.topLevelItemCount()):
            linha = self.lista.topLevelItem(i)
            if linha.flags() & Qt.ItemIsEnabled:
                yield linha

    def _selecionado(self) -> QTreeWidgetItem | None:
        linha = self.lista.currentItem()
        return linha if linha is not None and linha.flags() & Qt.ItemIsEnabled else None

    def _atualizar(self) -> None:
        self.botao_abrir.setEnabled(self._selecionado() is not None)

    def _abrir(self) -> None:
        if (linha := self._selecionado()) is not None:
            self._fechar(Escolha(ABRIR, Path(linha.data(0, Qt.UserRole))))

    def _fechar(self, escolha: Escolha) -> None:
        self.escolha = escolha
        self.accept()


def escolher_projeto(pai: QWidget | None, itens: list[ItemProjeto], atual: Path | None) -> Escolha | None:
    dialogo = DialogoProjetos(pai, itens, atual)
    try:
        dialogo.exec()
        return dialogo.escolha
    finally:
        dialogo.deleteLater()
