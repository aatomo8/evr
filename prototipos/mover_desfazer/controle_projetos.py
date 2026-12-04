"""Liga os projetos à janela: menu Arquivo, salvamento automático e o que fazer quando gravar falha.

Nenhum caminho descarta mudanças sem perguntar: fechar, trocar de projeto e criar um novo primeiro gravam o atual.
Se não der, a pessoa escolhe entre "Salvar como", descartar (com aviso explícito) ou cancelar.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMenu, QMessageBox, QWidget

from aparencia import Preferencias
from documento import Documento
from janela import Janela
from projetos import EXTENSAO, NOME_PADRAO, Biblioteca, ErroProjeto, MudancaExterna, Projeto, ProjetoEmUso
from salvamento import MAXIMO_MS, PAUSA_MS, SalvamentoAutomatico

SALVAR_COMO, DESCARTAR, SOBRESCREVER = "salvar_como", "descartar", "sobrescrever"


# ====================================================================== diálogos (os testes trocam por respostas prontas)

def perguntar_nome(pai: QWidget, titulo: str) -> str | None:
    nome, ok = QInputDialog.getText(pai, titulo, "Nome do projeto", QLineEdit.Normal, "")
    return nome.strip() if ok and nome.strip() else None


def escolher_para_abrir(pai: QWidget, pasta: Path) -> Path | None:
    caminho, _filtro = QFileDialog.getOpenFileName(pai, "Abrir projeto", str(pasta), f"Roteiros do EVR (*{EXTENSAO})")
    return Path(caminho) if caminho else None


def escolher_para_salvar(pai: QWidget, sugestao: Path) -> Path | None:
    caminho, _filtro = QFileDialog.getSaveFileName(pai, "Salvar projeto como", str(sugestao),
                                                   f"Roteiros do EVR (*{EXTENSAO})")
    if not caminho:
        return None
    caminho = Path(caminho)
    return caminho if caminho.suffix.lower() == EXTENSAO else caminho.with_name(caminho.name + EXTENSAO)


def perguntar(pai: QWidget, titulo: str, texto: str, opcoes: list[tuple[str, str]]) -> str | None:
    """`opcoes`: pares (resposta, rótulo do botão). Fechar a caixa ou "Cancelar" devolve None."""
    caixa = QMessageBox(QMessageBox.Warning, titulo, texto, QMessageBox.Cancel, pai)
    caixa.button(QMessageBox.Cancel).setText("Cancelar")
    botoes = {caixa.addButton(rotulo, QMessageBox.AcceptRole): resposta for resposta, rotulo in opcoes}
    caixa.setDefaultButton(next(iter(botoes)))
    caixa.exec()
    return botoes.get(caixa.clickedButton())


def informar(pai: QWidget | None, titulo: str, texto: str) -> None:
    QMessageBox.warning(pai, titulo, texto)


def pasta_documentos() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))


# ====================================================================== controle

class ControleProjetos:
    perguntar_nome = staticmethod(perguntar_nome)
    escolher_para_abrir = staticmethod(escolher_para_abrir)
    escolher_para_salvar = staticmethod(escolher_para_salvar)
    perguntar = staticmethod(perguntar)
    informar = staticmethod(informar)
    pasta_documentos = staticmethod(pasta_documentos)

    def __init__(self, biblioteca: Biblioteca, preferencias: Preferencias | None = None, *,
                 pausa_ms: int = PAUSA_MS, maximo_ms: int = MAXIMO_MS):
        self.biblioteca = biblioteca
        self.preferencias = preferencias
        self._pausa_ms, self._maximo_ms = pausa_ms, maximo_ms
        self.janela: Janela | None = None
        self.projeto: Projeto | None = None
        self.salvamento: SalvamentoAutomatico | None = None

    # ------------------------------------------------------------------ início
    def iniciar(self) -> Janela:
        """Reabre o último projeto; na primeira vez, ou se ele não abrir, cria um. Um projeto aberto em outra
        janela gera `ProjetoEmUso`: abrir uma segunda cópia arriscaria perder mudanças."""
        projeto = None
        if (ultimo := self.biblioteca.ultimo()) is not None:
            try:
                projeto = self.biblioteca.abrir(ultimo)
            except ProjetoEmUso:
                raise
            except ErroProjeto as exc:
                self.informar(None, "Não foi possível abrir o último projeto",
                              f"{exc}\n\nO arquivo não foi alterado. Um projeto novo será aberto.")
        if projeto is None:
            projeto = self.biblioteca.criar(NOME_PADRAO)
        documento = Documento(projeto.estado)
        self.janela = Janela(documento, self.preferencias)
        self.janela.ao_fechar = self._ao_fechar
        self._ligar_menu()
        self._ativar(projeto, documento)
        return self.janela

    def _ligar_menu(self) -> None:
        j = self.janela
        for acao, texto, funcao in ((j.acao_novo, "&Novo projeto…", self.novo),
                                    (j.acao_abrir, "&Abrir projeto…", self.abrir),
                                    (j.acao_salvar, "&Salvar agora", self.salvar_agora),
                                    (j.acao_salvar_como, "Salvar &como…", self.salvar_como)):
            acao.setText(texto)
            acao.setEnabled(True)
            acao.triggered.connect(lambda _marcado=False, f=funcao: f())
        self.menu_recentes = QMenu("Abrir &recente", j.menu_arquivo)
        self.menu_recentes.setFont(j.menu_arquivo.font())
        self.menu_recentes.aboutToShow.connect(self._montar_recentes)
        depois = j.menu_arquivo.actions()[j.menu_arquivo.actions().index(j.acao_abrir) + 1]
        j.menu_arquivo.insertMenu(depois, self.menu_recentes)

    def _montar_recentes(self) -> None:
        self.menu_recentes.clear()
        atual = self.projeto.caminho if self.projeto else None
        recentes = [c for c in self.biblioteca.recentes() if c != atual]
        for caminho in recentes:
            acao = self.menu_recentes.addAction(caminho.stem.replace("&", "&&"))
            acao.setToolTip(str(caminho))
            acao.setStatusTip(str(caminho))
            acao.triggered.connect(lambda _marcado=False, c=caminho: self.abrir(c))
        if not recentes:
            self.menu_recentes.addAction("Nenhum outro projeto").setEnabled(False)

    def _ativar(self, projeto: Projeto, documento: Documento) -> None:
        self.projeto = projeto
        self.salvamento = SalvamentoAutomatico(projeto, lambda d=documento: d.estado,
                                               pausa_ms=self._pausa_ms, maximo_ms=self._maximo_ms)
        self.salvamento.situacao_mudou.connect(self._atualizar_situacao)
        documento.ao_mudar = self.salvamento.mudou
        if self.janela.documento is not documento:
            self.janela.trocar_documento(documento, projeto.nome)
        self._atualizar_situacao()

    def _desativar(self) -> None:
        self.janela.documento.ao_mudar = None
        self.salvamento.encerrar()
        self.projeto.fechar()
        self.projeto = self.salvamento = None

    # ------------------------------------------------------------------ situação
    def _atualizar_situacao(self) -> None:
        if self.salvamento is None:
            return
        s, projeto = self.salvamento, self.projeto
        if s.parado:
            texto = ("O arquivo foi mudado por outro programa, e o salvamento automático parou. Use Salvar como, "
                     "ou Salvar agora para gravar por cima.")
        elif s.erro is not None:
            texto = f"Não foi possível salvar ({s.erro}). Uma nova tentativa será feita na próxima mudança."
        elif s.gravando:
            texto = "Salvando…"
        else:
            onde = "na pasta do EVR" if projeto.interno else f"em {projeto.caminho}"
            texto = f"Protótipo. Salvo automaticamente {onde}."
        self.janela.titulo.setText(projeto.nome)
        self.janela.setWindowTitle(f"{projeto.nome} — EVR (protótipo)")
        self.janela.AVISO = texto
        self.janela._avisar(texto)

    # ------------------------------------------------------------------ gravar o atual antes de sair dele
    def _liberar_atual(self, motivo: str) -> bool:
        """Grava o projeto atual. Se não der, pergunta. Devolve se pode seguir (fechar ou trocar)."""
        erro = self.salvamento.finalizar()
        while erro is not None:
            opcoes = [(SALVAR_COMO, "Salvar como…")]
            if isinstance(erro, MudancaExterna):
                opcoes.append((SOBRESCREVER, "Gravar por cima"))
            opcoes.append((DESCARTAR, "Descartar as mudanças"))
            resposta = self.perguntar(self.janela, "O roteiro não foi salvo",
                                      f"{erro}.\n\nAs mudanças desde o último salvamento só existem nesta janela. "
                                      f"O que fazer antes de {motivo}?", opcoes)
            if resposta is None:
                return False
            if resposta == DESCARTAR:
                return True
            if resposta == SALVAR_COMO:
                if self.salvar_como():
                    return True
                erro = self.salvamento.erro or erro
            else:
                erro = self.salvamento.finalizar(ignorar_mudanca_externa=True)
        return True

    def _ao_fechar(self) -> bool:
        if self.projeto is None:
            return True
        if not self._liberar_atual("fechar"):
            return False
        self._desativar()
        return True

    # ------------------------------------------------------------------ comandos
    def novo(self) -> None:
        nome = self.perguntar_nome(self.janela, "Novo projeto")
        if nome is not None:
            self._trocar_para(lambda: self.biblioteca.criar(nome), "criar outro projeto")

    def abrir(self, caminho: Path | None = None) -> None:
        if caminho is None:
            caminho = self.escolher_para_abrir(self.janela, self.biblioteca.pasta_projetos)
            if caminho is None:
                return
        if Path(caminho).resolve() == self.projeto.caminho:
            return
        self._trocar_para(lambda: self.biblioteca.abrir(caminho), "abrir outro projeto")

    def _trocar_para(self, abrir: Callable[[], Projeto], motivo: str) -> None:
        if not self._liberar_atual(motivo):
            return
        try:
            novo = abrir()
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, "Não foi possível abrir o projeto", f"{exc}\n\nO projeto atual continua aberto.")
            return
        self._desativar()
        self._ativar(novo, Documento(novo.estado))

    def salvar_agora(self) -> None:
        erro = self.salvamento.finalizar()
        if isinstance(erro, MudancaExterna):
            resposta = self.perguntar(self.janela, "O arquivo foi mudado por outro programa",
                                      "Gravar por cima perde o que o outro programa mudou. Salvar como mantém os "
                                      "dois arquivos.", [(SALVAR_COMO, "Salvar como…"), (SOBRESCREVER, "Gravar por cima")])
            if resposta == SALVAR_COMO:
                self.salvar_como()
            elif resposta == SOBRESCREVER:
                erro = self.salvamento.finalizar(ignorar_mudanca_externa=True)
                if erro is not None:
                    self.informar(self.janela, "Não foi possível salvar", str(erro))
        elif erro is not None:
            self.informar(self.janela, "Não foi possível salvar", str(erro))

    def salvar_como(self) -> bool:
        """Leva o projeto para outro arquivo; o salvamento automático passa a gravar nele."""
        sugestao = self.pasta_documentos() / f"{self.projeto.nome}{EXTENSAO}"
        destino = self.escolher_para_salvar(self.janela, sugestao)
        if destino is None:
            return False
        self.salvamento.esperar()
        try:
            self.projeto.mudar_para(destino, self.janela.documento.estado)
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, "Não foi possível salvar", f"{exc}\n\nNada foi gravado em {destino}.")
            return False
        self.salvamento.recomecar()
        return True
