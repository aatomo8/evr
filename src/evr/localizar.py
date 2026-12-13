"""Localizar no roteiro e nos cards.

A busca ignora maiúsculas e acentos ("acao" acha "Ação"), mas cada letra continua no mesmo lugar: a posição achada
é a do texto original, sem conversão. A ordem é a da tela: o roteiro, depois os cards da esquerda e os da direita,
de cima para baixo. Depois do último resultado, volta ao primeiro.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton

Alvo = str | None                                        # None: o roteiro; senão, o ID do card


@lru_cache(maxsize=4096)
def _dobrar_letra(c: str) -> str:
    base = unicodedata.normalize("NFD", c)[0].casefold()
    return base if len(base) == 1 else c                 # "ß" viraria "ss": as posições mudariam


def dobrar(texto: str) -> str:
    """Sem maiúsculas e sem acentos, com o mesmo tamanho do original."""
    return "".join(_dobrar_letra(c) for c in texto)


def ocorrencias(texto: str, termo: str) -> list[int]:
    """Onde `termo` começa em `texto`, sem sobreposição."""
    texto, termo = dobrar(texto), dobrar(termo)
    if not termo:
        return []
    resultado, pos = [], texto.find(termo)
    while pos >= 0:
        resultado.append(pos)
        pos = texto.find(termo, pos + len(termo))
    return resultado


@dataclass(frozen=True, slots=True)
class Resultado:
    alvo: Alvo
    inicio: int
    fim: int
    numero: int                                          # a partir de 1
    total: int


def procurar(textos: list[tuple[Alvo, str]], termo: str, onde: tuple[Alvo, int, int],
             para_tras: bool = False, incluir_atual: bool = False) -> Resultado | None:
    """O próximo resultado depois da seleção `onde` = (alvo, início, fim), ou o anterior a ela.

    `incluir_atual`: enquanto se digita o termo, o resultado pode começar onde a seleção começa (o termo cresceu,
    mas continua no mesmo lugar)."""
    todos = [(n, alvo, p) for n, (alvo, texto) in enumerate(textos) for p in ocorrencias(texto, termo)]
    if not todos:
        return None
    ordem = {alvo: n for n, (alvo, _t) in enumerate(textos)}
    atual = ordem.get(onde[0], 0)
    if para_tras:
        antes = [i for i, (n, _a, p) in enumerate(todos) if (n, p) < (atual, onde[1])]
        escolhido = antes[-1] if antes else len(todos) - 1
    else:
        # Sem seleção (ou enquanto se digita), serve o que começa no cursor; com um resultado selecionado, o
        # próximo começa depois dele.
        limite = (atual, onde[1] if incluir_atual or onde[1] == onde[2] else onde[2])
        depois = [i for i, (n, _a, p) in enumerate(todos) if (n, p) >= limite]
        escolhido = depois[0] if depois else 0
    _n, alvo, inicio = todos[escolhido]
    return Resultado(alvo, inicio, inicio + len(termo), escolhido + 1, len(todos))


class BarraLocalizar(QFrame):
    """Uma linha acima da barra de edição. Enter: próximo; Shift+Enter: anterior; Esc: fecha."""

    procurar = Signal(bool, bool)                        # (para trás, enquanto digita)
    fechar = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("barra_localizar")
        linha = QHBoxLayout(self)
        linha.setContentsMargins(12, 4, 12, 4)
        linha.setSpacing(6)
        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Texto a localizar")
        self.campo.setAccessibleName("Localizar")
        self.campo.setClearButtonEnabled(True)
        self.campo.textEdited.connect(lambda _t: self.procurar.emit(False, True))
        self.campo.returnPressed.connect(lambda: self.procurar.emit(False, False))
        self.campo.installEventFilter(self)
        self.situacao = QLabel()
        self.situacao.setObjectName("situacao_localizar")
        self.situacao.setProperty("suave", True)
        anterior, proximo, fechar = QPushButton("Anterior"), QPushButton("Próximo"), QPushButton("Fechar")
        anterior.setToolTip("Resultado anterior (Shift+Enter ou Shift+F3)")
        proximo.setToolTip("Próximo resultado (Enter ou F3)")
        fechar.setToolTip("Fechar a busca (Esc)")
        anterior.clicked.connect(lambda: self.procurar.emit(True, False))
        proximo.clicked.connect(lambda: self.procurar.emit(False, False))
        fechar.clicked.connect(self.fechar)
        for botao in (anterior, proximo, fechar):
            botao.setFocusPolicy(Qt.TabFocus)
        linha.addWidget(QLabel("Localizar no roteiro e nos cards:"))
        linha.addWidget(self.campo, 1)
        linha.addWidget(self.situacao)
        linha.addWidget(anterior)
        linha.addWidget(proximo)
        linha.addWidget(fechar)

    def termo(self) -> str:
        return self.campo.text()

    def mostrar_situacao(self, resultado: Resultado | None) -> None:
        if not self.termo():
            self.situacao.setText("")
        elif resultado is None:
            self.situacao.setText("Nenhum resultado")
        else:
            self.situacao.setText(f"{resultado.numero} de {resultado.total}")

    def eventFilter(self, objeto, e):
        if objeto is self.campo and e.type() == e.Type.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.fechar.emit()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ShiftModifier:
                self.procurar.emit(True, False)
                return True
        return super().eventFilter(objeto, e)
