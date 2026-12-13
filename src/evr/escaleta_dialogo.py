"""Exibir → Escaleta e capítulos: as seções do roteiro, com início e duração estimados (veja escaleta.py).

- **Vídeo gravado:** "Copiar capítulos" leva a lista `M:SS Título` para a descrição. É uma estimativa pela
  velocidade de fala: depois da edição, os tempos reais mudam e precisam ser conferidos no vídeo.
- **Live:** com o horário de início, cada bloco mostra também a hora em que começa. "Copiar escaleta" leva a tabela
  em texto, separada por tabulações.

Escolher uma seção (duplo clique ou "Ir para a seção") fecha o diálogo e leva o cursor ao título dela. O horário
não é gravado: vale até fechar.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QTime, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTimeEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from evr import escaleta as esc
from evr.tempo_fala import formatar

COLUNAS = ("Início", "Horário", "Seção", "Duração", "Fala", "Tempo fixo")
_HORARIO = 1


class DialogoEscaleta(QDialog):
    def __init__(self, pai: QWidget | None, linhas: list[esc.Linha], ppm: int):
        super().__init__(pai)
        self.setWindowTitle("Escaleta e capítulos")
        self.resize(760, 520)
        self.secoes = esc.secoes(linhas, ppm)
        self.escolhida: int | None = None
        palavras, fixo = esc.totais(linhas)
        total = esc.tempo(palavras, fixo, ppm)

        resumo = QLabel(f"Total: ~{formatar(total)} · fala ~{formatar(total - fixo)} ({palavras} palavras a "
                        f"{ppm} por minuto) · tempo fixo {formatar(fixo)}")
        resumo.setObjectName("resumo_escaleta")
        nota = QLabel("Tempos estimados pela velocidade de fala. Num vídeo editado, confira os capítulos no vídeo "
                      "final antes de publicar.")
        nota.setProperty("suave", True)
        nota.setWordWrap(True)

        self.usar_horario = QCheckBox("Horário de início da live")
        self.horario = QTimeEdit()
        self.horario.setDisplayFormat("HH:mm")
        self.horario.setAccessibleName("Horário de início da live")
        proxima_hora = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.horario.setTime(QTime(proxima_hora.hour, 0))
        self.horario.setEnabled(False)
        self.usar_horario.toggled.connect(self._horario_mudou)
        self.horario.timeChanged.connect(lambda _t: self._preencher())
        linha_horario = QHBoxLayout()
        linha_horario.addWidget(self.usar_horario)
        linha_horario.addWidget(self.horario)
        linha_horario.addStretch(1)

        self.lista = QTreeWidget()
        self.lista.setRootIsDecorated(False)
        self.lista.setHeaderLabels(COLUNAS)
        self.lista.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.lista.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.lista.itemDoubleClicked.connect(lambda _item, _coluna: self._ir())
        self.lista.setColumnHidden(_HORARIO, True)
        self.vazio = QLabel("Ainda não há seções. Marque uma linha como título de seção (Editar → Marcações do "
                            "roteiro) para dividir o roteiro em capítulos ou blocos.")
        self.vazio.setWordWrap(True)

        self.copiar_capitulos = QPushButton("Copiar capítulos")
        self.copiar_capitulos.setToolTip("M:SS e o título de cada seção, uma por linha, para a descrição do vídeo")
        self.copiar_capitulos.clicked.connect(self._copiar_capitulos)
        self.copiar_escaleta = QPushButton("Copiar escaleta")
        self.copiar_escaleta.setToolTip("A tabela em texto, separada por tabulações")
        self.copiar_escaleta.clicked.connect(self._copiar_escaleta)
        self.ir = QPushButton("Ir para a seção")
        self.ir.clicked.connect(self._ir)
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        botoes.rejected.connect(self.reject)
        for botao in (self.copiar_capitulos, self.copiar_escaleta, self.ir):
            botoes.addButton(botao, QDialogButtonBox.ButtonRole.ActionRole)
        botoes.button(QDialogButtonBox.StandardButton.Close).setText("Fechar")
        self.situacao = QLabel()
        self.situacao.setProperty("suave", True)

        layout = QVBoxLayout(self)
        layout.addWidget(resumo)
        layout.addWidget(nota)
        layout.addLayout(linha_horario)
        layout.addWidget(self.lista, 1)
        layout.addWidget(self.vazio)
        layout.addWidget(self.situacao)
        layout.addWidget(botoes)
        self._preencher()

    def comeco(self) -> int | None:
        if not self.usar_horario.isChecked():
            return None
        t = self.horario.time()
        return t.hour() * 3600 + t.minute() * 60

    def _horario_mudou(self, ligado: bool) -> None:
        self.horario.setEnabled(ligado)
        self.lista.setColumnHidden(_HORARIO, not ligado)
        self._preencher()

    def _preencher(self) -> None:
        self.lista.clear()
        comeco = self.comeco()
        for secao in self.secoes:
            item = QTreeWidgetItem([formatar(secao.inicio),
                                    esc.relogio(comeco + secao.inicio) if comeco is not None else "",
                                    esc.nome(secao), "~" + formatar(secao.duracao),
                                    f"{secao.palavras} palavras", formatar(secao.fixo) if secao.fixo else ""])
            item.setData(0, Qt.UserRole, secao.linha)
            for coluna in (0, 1, 3, 4, 5):
                item.setTextAlignment(coluna, Qt.AlignRight | Qt.AlignVCenter)
            self.lista.addTopLevelItem(item)
        if self.lista.topLevelItemCount():
            self.lista.setCurrentItem(self.lista.topLevelItem(0))
        tem_titulos = any(s.titulo is not None for s in self.secoes)
        self.vazio.setVisible(not tem_titulos)
        self.copiar_capitulos.setEnabled(tem_titulos)
        self.copiar_escaleta.setEnabled(bool(self.secoes))
        self.ir.setEnabled(bool(self.secoes))

    def _copiar_capitulos(self) -> None:
        QGuiApplication.clipboard().setText(esc.capitulos(self.secoes))
        self.situacao.setText("Capítulos copiados.")

    def _copiar_escaleta(self) -> None:
        QGuiApplication.clipboard().setText(esc.texto_escaleta(self.secoes, self.comeco()))
        self.situacao.setText("Escaleta copiada.")

    def _ir(self) -> None:
        item = self.lista.currentItem()
        if item is not None:
            self.escolhida = item.data(0, Qt.UserRole)
            self.accept()


def mostrar(pai: QWidget | None, linhas: list[esc.Linha], ppm: int) -> int | None:
    """Mostra a escaleta; devolve a linha da seção escolhida, ou None."""
    dialogo = DialogoEscaleta(pai, linhas, ppm)
    try:
        dialogo.exec()
        return dialogo.escolhida
    finally:
        dialogo.deleteLater()
