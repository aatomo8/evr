"""Metadados do projeto: campos livres, chave → texto ou lista de textos (como no PMT-cross, sem usar o código dele).

Uma linha por campo: chave, tipo (Texto ou Lista), valor e ×. Na lista, os itens são separados por `;`. Confirmar
troca todos os metadados de uma vez, num passo do histórico. Uma chave repetida, ou um valor sem chave, impede
confirmar, com o motivo: nada é descartado em silêncio.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QGridLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from evr.documento import ErroOperacao, Metadados, metadados_validos

SEPARADOR = ";"
TEXTO, LISTA = "texto", "lista"


class _Linha:
    def __init__(self, dialogo: DialogoMetadados, chave: str, valor):
        self.chave = QLineEdit(chave)
        self.chave.setPlaceholderText("Chave")
        self.chave.setAccessibleName("Chave")
        self.tipo = QComboBox()
        self.tipo.addItem("Texto", TEXTO)
        self.tipo.addItem("Lista", LISTA)
        self.tipo.setAccessibleName("Tipo do valor")
        lista = isinstance(valor, tuple)
        self.tipo.setCurrentIndex(1 if lista else 0)
        self.valor = QLineEdit(f"{SEPARADOR} ".join(valor) if lista else valor)
        self.valor.setAccessibleName("Valor")
        self.remover = QPushButton("×")
        self.remover.setToolTip("Remover este campo")
        self.remover.setAccessibleName("Remover este campo")
        self.remover.setFixedWidth(32)
        self._dica()
        self.tipo.currentIndexChanged.connect(lambda _i: (self._dica(), dialogo._conferir()))
        self.chave.textChanged.connect(dialogo._conferir)
        self.valor.textChanged.connect(dialogo._conferir)
        self.remover.clicked.connect(lambda: dialogo._remover(self))

    def _dica(self) -> None:
        self.valor.setPlaceholderText(f"Itens separados por {SEPARADOR}" if self.lista else "Valor")

    @property
    def lista(self) -> bool:
        return self.tipo.currentData() == LISTA

    def par(self):
        """(chave, valor) da tela; None se a linha está toda vazia."""
        chave, texto = self.chave.text().strip(), self.valor.text()
        if self.lista:
            valor = tuple(item.strip() for item in texto.split(SEPARADOR) if item.strip())
        else:
            valor = texto.strip()
        return None if not chave and not valor else (chave, valor)

    def widgets(self):
        return self.chave, self.tipo, self.valor, self.remover


class DialogoMetadados(QDialog):
    def __init__(self, pai: QWidget | None, metadados: Metadados):
        super().__init__(pai)
        self.setWindowTitle("Metadados do projeto")
        self.setModal(True)
        self.resize(720, 420)
        self.resultado: Metadados | None = None
        self.linhas: list[_Linha] = []

        explicacao = QLabel(f"Campos livres do projeto. O valor pode ser um texto ou uma lista (itens separados por "
                            f"{SEPARADOR}).")
        explicacao.setProperty("suave", True)
        explicacao.setWordWrap(True)

        self.grade = QGridLayout()
        self.grade.setHorizontalSpacing(8)
        self.grade.setVerticalSpacing(6)
        self.grade.setColumnStretch(2, 1)
        area = QWidget()
        coluna_area = QVBoxLayout(area)
        coluna_area.setContentsMargins(0, 0, 0, 0)
        coluna_area.addLayout(self.grade)
        self.adicionar = QPushButton("+ Adicionar campo")
        self.adicionar.clicked.connect(lambda: self._nova_linha("", "", focar=True))
        coluna_area.addWidget(self.adicionar, 0, Qt.AlignLeft)
        coluna_area.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(area)

        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_metadados")
        self.aviso.setWordWrap(True)

        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Ok).setText("Salvar")
        self.botoes.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.botoes.accepted.connect(self._salvar)
        self.botoes.rejected.connect(self.reject)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(18, 16, 18, 14)
        coluna.addWidget(explicacao)
        coluna.addWidget(rolagem, 1)
        coluna.addWidget(self.aviso)
        coluna.addWidget(self.botoes)

        for chave, valor in metadados:
            self._nova_linha(chave, valor)
        if not metadados:
            self._nova_linha("", "", focar=True)
        self._conferir()

    def _nova_linha(self, chave: str, valor, focar: bool = False) -> None:
        linha = _Linha(self, chave, valor)
        n = len(self.linhas)
        for coluna, widget in enumerate(linha.widgets()):
            self.grade.addWidget(widget, n, coluna)
        self.linhas.append(linha)
        if focar:
            linha.chave.setFocus()
        self._conferir()

    def _remover(self, linha: _Linha) -> None:
        self.linhas.remove(linha)
        for widget in linha.widgets():
            self.grade.removeWidget(widget)
            widget.deleteLater()
        self._conferir()

    def metadados(self) -> tuple[Metadados | None, str]:
        """Os metadados da tela e, se não puderem ser salvos, o motivo."""
        pares = [p for p in (linha.par() for linha in self.linhas) if p is not None]
        if any(not chave for chave, _v in pares):
            return None, "Há um valor sem chave."
        chaves = [chave for chave, _v in pares]
        if repetidas := sorted({c for c in chaves if chaves.count(c) > 1}):
            return None, f"Chave repetida: {repetidas[0]}. Cada chave só pode aparecer uma vez."
        try:
            return metadados_validos(tuple(pares)), ""
        except ErroOperacao as exc:
            return None, f"{exc}."

    def _conferir(self) -> None:
        metadados, motivo = self.metadados()
        chaves = [linha.chave.text().strip() for linha in self.linhas]
        for linha in self.linhas:
            chave = linha.chave.text().strip()
            repetida = bool(chave) and chaves.count(chave) > 1
            sem_chave = not chave and bool(linha.valor.text().strip())
            linha.chave.setProperty("erro", repetida or sem_chave)
            linha.chave.style().unpolish(linha.chave)
            linha.chave.style().polish(linha.chave)
        self.aviso.setText(motivo)
        self.aviso.setVisible(bool(motivo))
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(metadados is not None)

    def _salvar(self) -> None:
        metadados, _motivo = self.metadados()
        if metadados is not None:
            self.resultado = metadados
            self.accept()


def pedir(pai: QWidget | None, metadados: Metadados) -> Metadados | None:
    dialogo = DialogoMetadados(pai, metadados)
    try:
        dialogo.exec()
        return dialogo.resultado
    finally:
        dialogo.deleteLater()
