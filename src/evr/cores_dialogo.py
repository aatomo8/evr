"""Diálogo para escolher fundo, texto e negrito de um perfil ou de um card."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from evr import visual
from evr.aparencia import CONTRASTE_MINIMO, Cores, contraste, normalizar_cor

OK, EXTRA = "ok", "extra"


@dataclass(frozen=True)
class Resposta:
    acao: str                            # OK ou EXTRA (ex.: "Seguir o perfil", "Restaurar padrão")
    cores: Cores
    nome: str | None = None


class DialogoCores(QDialog):
    """`nome=None` esconde o campo do nome; `extra` acrescenta um botão com outra saída (ex.: voltar ao padrão)."""

    def __init__(self, pai: QWidget, titulo: str, cores: Cores, *, nome: str | None = None,
                 nome_editavel: bool = True, extra: str | None = None):
        super().__init__(pai)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self._fundo, self._texto = cores.fundo, cores.texto
        self.acao = None

        self.campo_nome = QLineEdit(nome or "")
        self.campo_nome.setPlaceholderText("Nome do perfil")
        self.campo_nome.setReadOnly(not nome_editavel)
        self.campo_nome.textChanged.connect(self._atualizar)
        self.botao_fundo = QPushButton()
        self.botao_fundo.clicked.connect(lambda: self._trocar("fundo"))
        self.botao_texto = QPushButton()
        self.botao_texto.clicked.connect(lambda: self._trocar("texto"))
        self.negrito = QCheckBox("Todo o texto em negrito")
        self.negrito.setChecked(cores.negrito)
        self.negrito.toggled.connect(self._atualizar)

        self.amostra = QLabel("Amostra do texto")
        self.amostra.setAlignment(Qt.AlignCenter)
        self.amostra.setMinimumSize(320, 90)
        self.contraste = QLabel()
        self.contraste.setWordWrap(True)

        formulario = QFormLayout()
        if nome is not None:
            formulario.addRow("Nome", self.campo_nome)
        formulario.addRow("Fundo", self.botao_fundo)
        formulario.addRow("Texto", self.botao_texto)
        formulario.addRow("", self.negrito)

        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Ok).setText("Aplicar")
        self.botoes.button(QDialogButtonBox.Cancel).setText("Cancelar")
        self.botoes.accepted.connect(lambda: self._fechar(OK))
        self.botoes.rejected.connect(self.reject)
        if extra:
            self.botao_extra = self.botoes.addButton(extra, QDialogButtonBox.ResetRole)
            self.botao_extra.clicked.connect(lambda: self._fechar(EXTRA))

        coluna = QVBoxLayout(self)
        coluna.addLayout(formulario)
        coluna.addWidget(self.amostra)
        coluna.addWidget(self.contraste)
        coluna.addWidget(self.botoes)
        self._nome_exigido = nome is not None
        self._atualizar()

    # ------------------------------------------------------------------ valores
    def cores(self) -> Cores:
        return Cores(self._fundo, self._texto, self.negrito.isChecked())

    def resposta(self) -> Resposta | None:
        if self.acao is None:
            return None
        return Resposta(self.acao, self.cores(), self.campo_nome.text().strip() if self._nome_exigido else None)

    def definir(self, qual: str, cor: str) -> None:
        setattr(self, f"_{qual}", normalizar_cor(cor))
        self._atualizar()

    # ------------------------------------------------------------------ interno
    def escolher_cor(self, atual: str, titulo: str) -> str | None:
        """O seletor de cores do Qt. Devolve None se a pessoa cancelar."""
        cor = QColorDialog.getColor(QColor(atual), self, titulo)
        return cor.name() if cor.isValid() else None

    def _trocar(self, qual: str) -> None:
        cor = self.escolher_cor(getattr(self, f"_{qual}"), "Cor do fundo" if qual == "fundo" else "Cor do texto")
        if cor is not None:
            self.definir(qual, cor)

    def _fechar(self, acao: str) -> None:
        self.acao = acao
        self.accept()

    def _atualizar(self) -> None:
        cores = self.cores()
        for botao, cor in ((self.botao_fundo, cores.fundo), (self.botao_texto, cores.texto)):
            botao.setText(cor)
            # Amostra no próprio botão: o texto usa preto ou branco, o que for mais legível sobre a cor.
            legivel = "#000000" if contraste(cor, "#000000") >= contraste(cor, "#ffffff") else "#ffffff"
            botao.setStyleSheet(f"QPushButton {{ background: {cor}; color: {legivel}; border: 1px solid {legivel};"
                                " padding: 5px 14px; }")
        fonte = visual.fonte(visual.LEITURA, 14, 700 if cores.negrito else 400)
        self.amostra.setFont(fonte)
        self.amostra.setStyleSheet(f"QLabel {{ background: {cores.fundo}; color: {cores.texto}; padding: 12px; }}")
        valor = f"{cores.contraste:.1f}".replace(".", ",")
        if cores.contraste < CONTRASTE_MINIMO:
            self.contraste.setText(f"Contraste {valor}:1. Pouco contraste: o texto pode ficar difícil de ler.")
        else:
            self.contraste.setText(f"Contraste {valor}:1.")
        ok = self.botoes.button(QDialogButtonBox.Ok)
        ok.setEnabled(not self._nome_exigido or bool(self.campo_nome.text().strip()))


def perguntar(pai: QWidget, titulo: str, cores: Cores, **opcoes) -> Resposta | None:
    dialogo = DialogoCores(pai, titulo, cores, **opcoes)
    try:
        dialogo.exec()
        return dialogo.resposta()
    finally:
        dialogo.deleteLater()
