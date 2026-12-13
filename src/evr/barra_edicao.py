"""Barra de edição no rodapé: ajustes rápidos da exibição e a contagem de palavras.

Pensada como uma barra de situação, e não como uma barra de ferramentas: uma linha baixa, só com texto, que mostra
o valor atual de cada ajuste. Clicar num valor abre as opções; rolar o mouse sobre ele troca para o vizinho sem abrir
nada, que é o jeito mais rápido de testar tamanhos e pesos enquanto se escreve.

A barra não muda nada por conta própria: emite o pedido, e a janela decide (e grava nas preferências).
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QWidget

from evr import visual
from evr.aparencia import ESPACOS, PESOS, TAMANHOS, Perfil, Texto
from evr.tempo_fala import VELOCIDADES, formatar, segundos

PASSO_DA_RODA = 120                      # um "clique" da roda; touchpads mandam pedaços menores


def palavras(n: int) -> str:
    return f"{n:,}".replace(",", ".") + (" palavra" if n == 1 else " palavras")


def rotulo_tamanho(tamanho: int) -> str:
    return f"{tamanho} pt"


def rotulo_espaco(espaco: int) -> str:
    return "Letras normais" if espaco == 0 else f"Letras {espaco:+d}%"


class Valor(QToolButton):
    """Um valor clicável: o clique abre as opções, a roda passa para o vizinho."""

    passo = Signal(int)                  # +1 ou -1

    def __init__(self, nome_acessivel: str):
        super().__init__()
        self.setPopupMode(QToolButton.InstantPopup)
        self.setFocusPolicy(Qt.NoFocus)  # não tira o foco do texto: escrever continua de onde estava
        self.setAccessibleName(nome_acessivel)
        self._acumulado = 0

    def wheelEvent(self, e):
        self._acumulado += e.angleDelta().y()
        while abs(self._acumulado) >= PASSO_DA_RODA:
            direcao = 1 if self._acumulado > 0 else -1
            self._acumulado -= direcao * PASSO_DA_RODA
            self.passo.emit(direcao)
        e.accept()


class BarraEdicao(QWidget):
    texto_pedido = Signal(object)        # Texto
    negrito_pedido = Signal(bool)
    fala_pedida = Signal(int)            # palavras por minuto
    espacos_pedido = Signal(bool)        # mostrar espaços e tabulações

    def __init__(self, menu_perfis: QMenu):
        super().__init__()
        self.setObjectName("barra_edicao")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._texto = Texto()
        fonte = visual.fonte(visual.INTERFACE, 10)

        self.palavras = QLabel()
        self.palavras.setObjectName("contagem")
        self.palavras.setToolTip("Palavras faladas do roteiro, sem os cards e sem o que é não falado, e o tempo "
                                 "estimado, com o tempo fixo. Com um trecho selecionado, os dele.")
        self._ppm = VELOCIDADES[0]

        self.fala = Valor("Velocidade de fala")
        self.fala.setToolTip("Velocidade de quem vai falar, em palavras por minuto: dela vêm os tempos estimados. "
                             "Role o mouse aqui para mudar")
        menu_fala = QMenu(self.fala)
        menu_fala.setFont(visual.fonte(visual.INTERFACE, 11))
        grupo_fala = QActionGroup(menu_fala)
        self.fala.acoes = {}
        for ppm in VELOCIDADES:
            acao = menu_fala.addAction(f"{ppm} palavras por minuto")
            acao.setCheckable(True)
            acao.triggered.connect(lambda _marcado=False, v=ppm: self.fala_pedida.emit(v))
            grupo_fala.addAction(acao)
            self.fala.acoes[ppm] = acao
        self.fala.setMenu(menu_fala)
        self.fala.passo.connect(self._passo_fala)

        self.perfil = QToolButton()
        self.perfil.setPopupMode(QToolButton.InstantPopup)
        self.perfil.setFocusPolicy(Qt.NoFocus)
        self.perfil.setMenu(menu_perfis)
        self.perfil.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.perfil.setAccessibleName("Perfil de cores")
        self.perfil.setToolTip("Perfil de cores (F9 passa para o próximo)")

        self.tamanho = self._valor("Tamanho do texto", "tamanho", [(t, rotulo_tamanho(t)) for t in TAMANHOS],
                                   "Tamanho do texto. Role o mouse aqui para mudar; Ctrl+= e Ctrl+- também")
        self.peso = self._valor("Peso da fonte", "peso", list(PESOS.items()),
                                "Peso da fonte, de fina a grossa. Role o mouse aqui para mudar")
        self.espaco = self._valor("Espaço entre letras", "espaco", [(e, rotulo_espaco(e)) for e in ESPACOS],
                                  "Espaço entre as letras. Role o mouse aqui para mudar")

        self.negrito = QToolButton()
        self.negrito.setObjectName("negrito")
        self.negrito.setText("N")
        self.negrito.setCheckable(True)
        self.negrito.setFocusPolicy(Qt.NoFocus)
        self.negrito.setAccessibleName("Negrito em todo o texto")
        self.negrito.toggled.connect(self.negrito_pedido)

        self.espacos = QToolButton()
        self.espacos.setObjectName("espacos")
        self.espacos.setText("· Espaços")
        self.espacos.setCheckable(True)
        self.espacos.setFocusPolicy(Qt.NoFocus)
        self.espacos.setAccessibleName("Mostrar espaços e tabulações")
        self.espacos.setToolTip("Mostra os espaços como pontos e as tabulações como setas, no roteiro e nos cards. "
                                "Só na tela: nada muda no texto")
        self.espacos.toggled.connect(self.espacos_pedido)

        linha = QHBoxLayout(self)
        linha.setContentsMargins(4, 2, 0, 0)
        linha.setSpacing(2)
        linha.addWidget(self.palavras)
        linha.addWidget(self.fala)
        linha.addStretch(1)
        for i, w in enumerate((self.perfil, self.tamanho, self.peso, self.espaco, self.negrito, self.espacos)):
            if i:
                divisa = QFrame()
                divisa.setObjectName("divisa")
                divisa.setFixedSize(1, 14)
                linha.addWidget(divisa)
            linha.addWidget(w)
        for w in (self.palavras, self.fala, self.perfil, self.tamanho, self.peso, self.espaco, self.espacos):
            w.setFont(fonte)
        negrito = visual.fonte(visual.LEITURA, 11, 800)
        self.negrito.setFont(negrito)

    def _valor(self, nome: str, campo: str, opcoes: list[tuple[int, str]], dica: str) -> Valor:
        botao = Valor(nome)
        botao.setToolTip(dica)
        menu = QMenu(botao)
        menu.setFont(visual.fonte(visual.INTERFACE, 11))
        grupo = QActionGroup(menu)
        acoes: dict[int, QAction] = {}
        for valor, rotulo in opcoes:
            acao = menu.addAction(rotulo)
            acao.setCheckable(True)
            acao.triggered.connect(lambda _marcado=False, v=valor: self._pedir(**{campo: v}))
            grupo.addAction(acao)
            acoes[valor] = acao
        botao.setMenu(menu)
        botao.acoes = acoes
        botao.passo.connect(lambda direcao: self.texto_pedido.emit(self._texto.passo(campo, direcao)))
        return botao

    def _pedir(self, **mudanca) -> None:
        self.texto_pedido.emit(replace(self._texto, **mudanca))

    # ------------------------------------------------------------------ mostrar o estado atual
    def mostrar(self, texto: Texto, perfil: Perfil) -> None:
        self._texto = texto
        for botao, valor, rotulo in ((self.tamanho, texto.tamanho, rotulo_tamanho(texto.tamanho)),
                                     (self.peso, texto.peso, PESOS[texto.peso]),
                                     (self.espaco, texto.espaco, rotulo_espaco(texto.espaco))):
            botao.setText(rotulo)
            botao.acoes[valor].setChecked(True)
        self.perfil.setText(perfil.nome)
        self.perfil.setIcon(_amostra(perfil))
        self.negrito.blockSignals(True)
        self.negrito.setChecked(perfil.cores.negrito)
        self.negrito.blockSignals(False)
        self.negrito.setToolTip(f"Negrito em todo o texto, no perfil {perfil.nome}. Só muda a exibição: não "
                                f"acrescenta marcas ao roteiro")

    def _passo_fala(self, direcao: int) -> None:
        i = VELOCIDADES.index(self._ppm) + direcao
        self.fala_pedida.emit(VELOCIDADES[max(0, min(i, len(VELOCIDADES) - 1))])

    def mostrar_fala(self, ppm: int) -> None:
        self._ppm = ppm
        self.fala.setText(f"{ppm} ppm")
        self.fala.acoes[ppm].setChecked(True)

    def mostrar_espacos(self, mostrar: bool) -> None:
        self.espacos.blockSignals(True)
        self.espacos.setChecked(mostrar)
        self.espacos.blockSignals(False)

    def mostrar_palavras(self, total: int, selecionadas: int | None, fixo: float = 0, fixo_selecionado: float = 0
                         ) -> None:
        """Palavras faladas (sem o que é não falado) e o tempo, que soma o tempo fixo (veja escaleta.py)."""
        if selecionadas is None:
            texto = f"{palavras(total)} · ~{formatar(segundos(total, self._ppm) + fixo)} de fala"
        else:
            texto = (f"{palavras(selecionadas)} selecionadas de {total:,}".replace(",", ".")
                     + f" · ~{formatar(segundos(selecionadas, self._ppm) + fixo_selecionado)}")
        self.palavras.setText(texto)


def _amostra(perfil: Perfil) -> QIcon:
    """Um quadrado com o fundo do perfil e um traço na cor do texto."""
    lado = 14
    imagem = QPixmap(lado, lado)
    imagem.fill(Qt.transparent)
    p = QPainter(imagem)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor(perfil.cores.texto))
    p.setBrush(QColor(perfil.cores.fundo))
    p.drawRoundedRect(0.5, 0.5, lado - 1, lado - 1, 3, 3)
    p.fillRect(4, 6, lado - 8, 2, QColor(perfil.cores.texto))
    p.end()
    return QIcon(imagem)
