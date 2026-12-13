"""Liga os projetos à janela: menu Arquivo, salvamento automático e o que fazer quando gravar falha.

Nenhum caminho descarta mudanças sem perguntar: fechar, trocar de projeto e criar um novo primeiro gravam o atual.
Se não der, a pessoa escolhe entre "Salvar como", descartar (com aviso explícito) ou cancelar.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

import shiboken6
from PySide6.QtCore import QFile, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QMenu, QMessageBox,
                               QSplitter, QWidget)

from evr import projetos_dialogo
from evr.aparencia import Preferencias
from evr.abas import AreaAbas, EditorTexto, PaginaOutro, como_texto
from evr.barra_lateral import BarraLateral
from evr.documento import Documento
from evr.janela import Janela
from evr.projetos import (NOME_PADRAO, Biblioteca, ErroProjeto, MudancaExterna, Projeto, ProjetoEmUso, com_extensao,
                      nome_de_arquivo)
from evr.pacote import ROTEIRO
from evr.salvamento import MAXIMO_MS, PAUSA_MS, SalvamentoAutomatico

SALVAR_COMO, DESCARTAR, SOBRESCREVER, APAGAR = "salvar_como", "descartar", "sobrescrever", "apagar"
ESQUERDA, DIREITA = "esquerda", "direita"
LARGURA_BARRA = 260
UMA_TELA, LADO_A_LADO, EMPILHADO = "uma tela", "lado a lado", "empilhado"   # divisão da tela


# ====================================================================== diálogos (os testes trocam por respostas prontas)

def perguntar_nome(pai: QWidget, titulo: str) -> str | None:
    nome, ok = QInputDialog.getText(pai, titulo, "Nome do projeto", QLineEdit.Normal, "")
    return nome.strip() if ok and nome.strip() else None


FILTRO_PROJETO = "Projeto do EVR (*.evr)"


def escolher_arquivo_de_projeto(pai: QWidget, inicio: Path) -> Path | None:
    """Um projeto que não está na lista (por exemplo, copiado de outro computador)."""
    caminho, _filtro = QFileDialog.getOpenFileName(pai, "Abrir projeto", str(inicio), FILTRO_PROJETO)
    return Path(caminho) if caminho else None


def escolher_pasta_para_importar(pai: QWidget, inicio: Path) -> Path | None:
    caminho = QFileDialog.getExistingDirectory(pai, "Importar pasta como projeto", str(inicio))
    return Path(caminho) if caminho else None


def escolher_para_salvar(pai: QWidget, sugestao: Path) -> Path | None:
    """O lugar e o nome do arquivo do projeto. Um arquivo que já existe nunca é substituído."""
    caminho, _filtro = QFileDialog.getSaveFileName(pai, "Salvar projeto como", str(com_extensao(sugestao)),
                                                   FILTRO_PROJETO, options=QFileDialog.DontConfirmOverwrite)
    if not caminho:
        return None
    caminho = Path(caminho)
    nome = caminho.stem if caminho.suffix.lower() == ".evr" else caminho.name
    return com_extensao(caminho.with_name(nome_de_arquivo(nome)))


def escolher_pasta_para_exportar(pai: QWidget, sugestao: Path) -> Path | None:
    """O lugar e o nome da pasta nova que vai receber os arquivos do projeto."""
    caminho, _filtro = QFileDialog.getSaveFileName(pai, "Exportar como pasta (o nome será o da pasta)", str(sugestao),
                                                   "Pasta (*)", options=QFileDialog.DontConfirmOverwrite)
    if not caminho:
        return None
    caminho = Path(caminho)
    return caminho.with_name(nome_de_arquivo(caminho.name))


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


def mover_para_lixeira(caminho: Path) -> bool:
    return QFile.moveToTrash(str(caminho))


def abrir_fora(caminho: Path) -> None:
    """No programa padrão do sistema para esse tipo de arquivo."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(caminho)))


def pasta_documentos() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))


# ====================================================================== controle

class ControleProjetos:
    perguntar_nome = staticmethod(perguntar_nome)
    escolher_projeto = staticmethod(projetos_dialogo.escolher_projeto)
    escolher_arquivo_de_projeto = staticmethod(escolher_arquivo_de_projeto)
    escolher_pasta_para_importar = staticmethod(escolher_pasta_para_importar)
    escolher_para_salvar = staticmethod(escolher_para_salvar)
    escolher_pasta_para_exportar = staticmethod(escolher_pasta_para_exportar)
    perguntar = staticmethod(perguntar)
    informar = staticmethod(informar)
    pasta_documentos = staticmethod(pasta_documentos)
    mover_para_lixeira = staticmethod(mover_para_lixeira)
    abrir_fora = staticmethod(abrir_fora)

    def __init__(self, biblioteca: Biblioteca, preferencias: Preferencias | None = None, *,
                 pausa_ms: int = PAUSA_MS, maximo_ms: int = MAXIMO_MS):
        self.biblioteca = biblioteca
        self.preferencias = preferencias
        self._pausa_ms, self._maximo_ms = pausa_ms, maximo_ms
        self.janela: Janela | None = None
        self.projeto: Projeto | None = None
        self.salvamento: SalvamentoAutomatico | None = None

    # ------------------------------------------------------------------ início
    def iniciar(self, caminho: Path | None = None) -> Janela:
        """Abre `caminho` (um arquivo `.evr` de qualquer lugar, que passa a ser lembrado ali) ou reabre o último
        projeto; na primeira vez, ou se ele não abrir, cria um. Um projeto aberto em outra janela gera
        `ProjetoEmUso`: abrir uma segunda cópia arriscaria perder mudanças."""
        projeto = None
        if caminho is not None:
            try:
                projeto = self.biblioteca.abrir(caminho)
            except ProjetoEmUso:
                raise
            except ErroProjeto as exc:
                self.informar(None, "Não foi possível abrir o projeto",
                              f"{exc}\n\nO arquivo não foi alterado. O último projeto será aberto.")
        if projeto is None and (ultimo := self.biblioteca.ultimo()) is not None:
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
        self._montar_barra()
        self._ativar(projeto, documento)
        return self.janela

    def _ligar_menu(self) -> None:
        j = self.janela
        for acao, texto, funcao in ((j.acao_novo, "&Novo projeto…", self.novo),
                                    (j.acao_abrir, "&Projetos…", self.abrir),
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
        self.acao_importar = QAction("&Importar pasta…", j.menu_arquivo)
        self.acao_importar.setStatusTip("Cria um projeto com os arquivos de uma pasta; a pasta fica como está")
        self.acao_importar.triggered.connect(lambda _marcado=False: self.importar())
        j.menu_arquivo.insertAction(depois, self.acao_importar)
        self.acao_exportar_pasta = QAction("Exportar como &pasta…", j.menu_arquivo)
        self.acao_exportar_pasta.setStatusTip("Os arquivos do projeto numa pasta nova, para abrir em outros programas")
        self.acao_exportar_pasta.triggered.connect(lambda _marcado=False: self.exportar_pasta())
        indice = j.menu_arquivo.actions().index(j.acao_salvar_como) + 1
        acoes = j.menu_arquivo.actions()
        j.menu_arquivo.insertAction(acoes[indice] if indice < len(acoes) else None, self.acao_exportar_pasta)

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
            self.janela.trocar_documento(documento)
        self._atualizar_situacao()
        self._atualizar_barra()

    def _desativar(self) -> None:
        if hasattr(self, "area"):
            for editor in self._editores():
                editor.salvo()                            # já gravados, ou descartados pela pessoa
            for grupo in self._grupos():
                grupo.fechar_todas()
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
            texto = "Salvamento parado: o arquivo foi mudado fora do EVR. Use Salvar agora ou Salvar como."
        elif s.erro is not None:
            texto = f"Não foi possível salvar; nova tentativa na próxima mudança. ({s.erro})"
        elif s.gravando:
            texto = "Salvando…"
        else:
            onde = "na pasta do EVR" if projeto.interno else f"em {projeto.caminho}"
            texto = f"Salvo automaticamente {onde}."
        titulo = f"{projeto.nome} — EVR"
        if self.janela.windowTitle() != titulo:
            self.janela.definir_titulo(projeto.nome, titulo)
        self.janela.AVISO = texto
        self.janela.AVISO_ALERTA = s.parado or s.erro is not None
        self.janela._avisar(texto)

    # ------------------------------------------------------------------ gravar o atual antes de sair dele
    def _liberar_atual(self, motivo: str) -> bool:
        """Grava o projeto atual. Se não der, pergunta. Devolve se pode seguir (fechar ou trocar)."""
        if (erro_textos := self._salvar_textos()) is not None:
            resposta = self.perguntar(self.janela, "Um arquivo do projeto não foi salvo",
                                      f"{erro_textos}.\n\nAs mudanças nos arquivos abertos em abas só existem nesta "
                                      f"janela. O que fazer antes de {motivo}?", [(DESCARTAR, "Descartar as mudanças")])
            if resposta != DESCARTAR:
                return False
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
        """Sem `caminho`, mostra a lista de projetos."""
        try:
            self._abrir(caminho)
        finally:
            self._atualizar_barra()                      # a lista pode ter renomeado ou apagado projetos

    def _abrir(self, caminho: Path | None) -> None:
        if caminho is None:
            escolha = self.escolher_projeto(self.janela, self.biblioteca, self.projeto.caminho)
            if escolha is None:
                return
            if escolha.acao == projetos_dialogo.NOVO:
                self.novo()
                return
            if escolha.acao == projetos_dialogo.IMPORTAR:
                self.importar()
                return
            if escolha.acao == projetos_dialogo.OUTRO_ARQUIVO:
                caminho = self.escolher_arquivo_de_projeto(self.janela, self.pasta_documentos())
                if caminho is None:
                    return
            else:
                caminho = escolha.caminho
        if Path(caminho).resolve() == self.projeto.caminho:
            return
        self._trocar_para(lambda: self.biblioteca.abrir(caminho), "abrir outro projeto")

    def importar(self) -> None:
        pasta = self.escolher_pasta_para_importar(self.janela, self.pasta_documentos())
        if pasta is not None:
            self._trocar_para(lambda: self.biblioteca.importar_pasta(pasta), "importar a pasta")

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

    def exportar_pasta(self) -> bool:
        """Grava as mudanças e exporta o que está no arquivo, numa pasta nova."""
        erro = self.salvamento.finalizar()
        if erro is not None:
            self.informar(self.janela, "Não foi possível exportar",
                          f"{erro}\n\nAs mudanças precisam estar salvas antes de exportar.")
            return False
        destino = self.escolher_pasta_para_exportar(self.janela, self.pasta_documentos() / self.projeto.nome)
        if destino is None:
            return False
        try:
            self.projeto.exportar_pasta(destino)
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, "Não foi possível exportar", f"{exc}\n\nNada foi criado em {destino}.")
            return False
        return True

    def salvar_como(self) -> bool:
        """Leva o projeto para outro arquivo; o salvamento automático passa a gravar nele."""
        sugestao = self.pasta_documentos() / self.projeto.nome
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

    # ------------------------------------------------------------------ barra lateral
    def _montar_barra(self) -> None:
        """A barra entra ao lado da mesa (texto e cards), dentro das margens da janela."""
        j = self.janela
        self.barra = BarraLateral()
        self.barra.setFixedWidth(LARGURA_BARRA)
        coluna = j.layout()
        indice = coluna.indexOf(j.divisor)
        coluna.removeWidget(j.divisor)
        # Dois grupos de abas lado a lado: o principal, com a mesa (texto e cards) como aba do roteiro, e o do lado,
        # que só aparece com algo aberto nele. Um clique na árvore abre no grupo usado por último (`_ativo`).
        self.area = AreaAbas(j.divisor)
        self.lado = AreaAbas()
        self.lado.setObjectName("area_lado")
        self.divisor_grupos = QSplitter(Qt.Horizontal)
        self.divisor_grupos.setObjectName("divisor_grupos")
        self.divisor_grupos.setChildrenCollapsible(False)
        self.divisor_grupos.setHandleWidth(12)
        self.divisor_grupos.addWidget(self.area)
        self.divisor_grupos.addWidget(self.lado)
        self.lado.hide()
        self._ativo = self.area
        for grupo in self._grupos():
            grupo.fechando.connect(self._ao_fechar_aba)
            grupo.aba_mudou.connect(lambda nome, g=grupo: self._aba_mudou(g, nome))
            grupo.mover_pedido.connect(self.mover_de_lado)
            grupo.aba_solta.connect(lambda nome, g=grupo: self.mover_de_lado(nome, para=g))
        QApplication.instance().focusChanged.connect(self._foco_mudou)
        self._linha_barra = QHBoxLayout()
        self._linha_barra.setContentsMargins(0, 0, 0, 0)
        self._linha_barra.setSpacing(16)
        self._linha_barra.addWidget(self.divisor_grupos, 1)
        coluna.insertLayout(indice, self._linha_barra, 1)
        self.lado_barra = ESQUERDA
        self._linha_barra.insertWidget(0, self.barra)
        self.barra.projeto_escolhido.connect(self.abrir)
        self.barra.arvore.soltos.connect(self.trazer)
        self.barra.arvore.movidos.connect(self.mover_arquivos)
        self.barra.apagar.connect(self.apagar_arquivos)
        self.barra.previa.connect(lambda nome: self.abrir_arquivo(nome, fixa=False))
        self.barra.abrir.connect(lambda nome: self.abrir_arquivo(nome, fixa=True))
        self.barra.abrir_ao_lado.connect(self.abrir_ao_lado)
        self.barra.renomear.connect(self.renomear_arquivo)
        self.barra.nova_pasta.connect(self.criar_pasta)
        self.barra.novo_arquivo.connect(self.criar_arquivo)

        menu = QMenu("&Barra lateral", j.menu_exibir)
        menu.setFont(j.menu_exibir.font())
        self.acao_mostrar_barra = menu.addAction("&Mostrar barra lateral")
        self.acao_mostrar_barra.setCheckable(True)
        self.acao_mostrar_barra.setChecked(True)
        self.acao_mostrar_barra.setShortcut(QKeySequence("Ctrl+\\"))
        self.acao_mostrar_barra.toggled.connect(self.barra.setVisible)
        j.addAction(self.acao_mostrar_barra)             # o atalho vale com o menu fechado
        menu.addSeparator()
        grupo = QActionGroup(menu)
        self.acoes_lado = {}
        for lado, texto in ((ESQUERDA, "À &esquerda"), (DIREITA, "À &direita")):
            acao = menu.addAction(texto)
            acao.setCheckable(True)
            acao.setChecked(lado == self.lado_barra)
            acao.triggered.connect(lambda _marcado=False, l=lado: self.posicionar_barra(l))
            grupo.addAction(acao)
            self.acoes_lado[lado] = acao
        primeira = j.menu_exibir.actions()[0] if j.menu_exibir.actions() else None
        j.menu_exibir.insertMenu(primeira, menu)
        self.menu_barra = menu

        # A tela dividida (dois painéis de abas): uma tela só, lado a lado ou um embaixo do outro. Dividida, o segundo
        # painel fica aberto mesmo vazio, esperando abas; "Uma tela só" traz as abas dele de volta e o fecha.
        divisao = QMenu("&Divisão da tela", j.menu_exibir)
        divisao.setFont(j.menu_exibir.font())
        grupo = QActionGroup(divisao)
        self.acoes_divisao = {}
        for orientacao, texto in ((UMA_TELA, "Uma &tela só"), (LADO_A_LADO, "&Lado a lado"),
                                  (EMPILHADO, "&Um embaixo do outro")):
            acao = divisao.addAction(texto)
            acao.setCheckable(True)
            acao.setChecked(orientacao == UMA_TELA)
            acao.triggered.connect(lambda _marcado=False, o=orientacao: self.orientar_divisao(o))
            grupo.addAction(acao)
            self.acoes_divisao[orientacao] = acao
        j.menu_exibir.insertMenu(primeira, divisao)
        j.menu_exibir.insertSeparator(primeira)
        self.menu_divisao = divisao
        self.orientacao = UMA_TELA
        self._ultima_divisao = LADO_A_LADO               # a usada ao abrir algo no outro painel com a tela inteira

    def orientar_divisao(self, orientacao: str) -> None:
        """Uma tela só, lado a lado ou um embaixo do outro. Ao dividir, cada painel fica com metade do espaço."""
        self.orientacao = orientacao
        self.acoes_divisao[orientacao].setChecked(True)
        if orientacao == UMA_TELA:
            for aba in list(self.lado.abas):             # nada se perde: as abas do outro painel voltam
                self.area.receber(self.lado.retirar(aba.nome))
            self.lado.hide()
            self._ativo = self.area
        else:
            self._ultima_divisao = orientacao
            self.divisor_grupos.setOrientation(Qt.Horizontal if orientacao == LADO_A_LADO else Qt.Vertical)
            if self.lado.isHidden():
                self.lado.show()
            self._dividir_ao_meio()
        self._reservar_largura()

    def _reservar_largura(self) -> None:
        """Lado a lado, o painel onde está a mesa reserva a largura dela com as colunas de um arraste: abri-las não
        pode empurrar o outro painel (ver Janela.largura_para_arrastar). Empilhados, ou com o outro painel fechado,
        nada é reservado: só aumentaria a largura mínima da janela."""
        reservar = self.orientacao == LADO_A_LADO and not self.lado.isHidden()
        com_mesa = self._grupo_de(ROTEIRO)
        for grupo in self._grupos():
            grupo.setMinimumWidth(self.janela.largura_para_arrastar() if reservar and grupo is com_mesa else 0)

    def _dividir_ao_meio(self) -> None:
        total = sum(self.divisor_grupos.sizes()) or (self.divisor_grupos.width() if self.orientacao == LADO_A_LADO
                                                      else self.divisor_grupos.height())
        self.divisor_grupos.setSizes([total // 2, total - total // 2])

    def posicionar_barra(self, lado: str) -> None:
        self.lado_barra = lado
        self._linha_barra.removeWidget(self.barra)
        self._linha_barra.insertWidget(0 if lado == ESQUERDA else 1, self.barra)
        self.acoes_lado[lado].setChecked(True)
        self.acao_mostrar_barra.setChecked(True)

    def _atualizar_barra(self) -> None:
        if self.projeto is None or not hasattr(self, "barra"):
            return
        self.barra.mostrar_projetos([(i.nome, i.caminho) for i in self.biblioteca.listar()], self.projeto.caminho)
        try:
            self.barra.mostrar_arquivos(self.projeto.arquivos(), self.projeto.pastas())
        except Exception:                                 # noqa: BLE001 - arquivo trocado por fora: a lista espera
            pass

    def _operar(self, titulo: str, operacao: Callable[[], object]) -> object | None:
        """Uma operação nos arquivos do projeto. Um erro é mostrado; a árvore é sempre refeita do projeto."""
        try:
            return operacao()
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, titulo, str(exc))
            return None
        finally:
            self._atualizar_barra()

    def trazer(self, caminhos: list[Path], pasta: str = "") -> None:
        nomes = self._operar("Não foi possível trazer para o projeto", lambda: self.projeto.trazer(caminhos, pasta))
        if nomes:
            self.janela._avisar(f"{len(nomes)} arquivo(s) trazido(s) para o projeto.")

    def mover_arquivos(self, nomes: list[str], pasta: str) -> None:
        for nome in nomes:
            novo = self._operar("Não foi possível mover", lambda n=nome: self.projeto.mover(n, pasta))
            if novo is None:
                return
            for grupo in self._grupos():
                grupo.renomeado(nome, novo)

    def renomear_arquivo(self, nome: str, novo: str) -> None:
        if nome == ROTEIRO:
            self.janela._avisar("O roteiro principal fica sempre com esse nome.")
            return
        final = self._operar("Não foi possível renomear", lambda: self.projeto.renomear_arquivo(nome, novo))
        if final is not None:
            for grupo in self._grupos():
                grupo.renomeado(nome, final)
            self.barra.arvore.selecionar(final)

    def criar_pasta(self, dentro: str, nome: str) -> None:
        """A pasta criada fica selecionada: o próximo "+" cria dentro dela, e ela aparece onde arrastar."""
        final = self._operar("Não foi possível criar a pasta", lambda: self.projeto.criar_pasta(dentro, nome))
        if final is not None:
            self.barra.arvore.selecionar(final)

    def criar_arquivo(self, dentro: str, nome: str) -> None:
        final = self._operar("Não foi possível criar o arquivo", lambda: self.projeto.criar_arquivo(dentro, nome))
        if final is not None:
            self.barra.arvore.selecionar(final)
            self.abrir_arquivo(final, fixa=True)

    def apagar_arquivos(self, nomes: list[str]) -> None:
        nomes = [n for n in nomes if n != ROTEIRO]
        if not nomes:
            self.janela._avisar("O roteiro principal fica sempre no projeto.")
            return
        lista = "\n".join(f"• {n}" for n in nomes[:8]) + ("\n…" if len(nomes) > 8 else "")
        resposta = self.perguntar(self.janela, "Mover para a lixeira",
                                  f"Tirar do projeto e pôr na lixeira do sistema?\n\n{lista}\n\nDá para recuperar "
                                  f"pela lixeira.", [(APAGAR, "Mover para a lixeira")])
        if resposta != APAGAR:
            return
        for nome in nomes:
            # O que estava aberto em aba sai junto (e o que se escreveu nela vai para a lixeira, não se perde).
            for editor in self._editores():
                if editor.nome == nome or editor.nome.startswith(nome + "/"):
                    self._salvar_texto(editor.nome)
            apagado = self._operar("Não foi possível apagar",
                                   lambda n=nome: self.projeto.apagar_arquivo(n, self.mover_para_lixeira) or True)
            if not apagado:
                return
            for grupo in self._grupos():
                grupo.apagado(nome)

    # ------------------------------------------------------------------ abas
    def _grupos(self) -> list[AreaAbas]:
        return [self.area, self.lado]

    def _editores(self) -> list[EditorTexto]:
        return [e for grupo in self._grupos() for e in grupo.editores()]

    def _grupo_de(self, nome: str) -> AreaAbas | None:
        return next((g for g in self._grupos() if g.indice(nome) >= 0), None)

    def abrir_arquivo(self, nome: str, *, fixa: bool = True, grupo: AreaAbas | None = None) -> None:
        """Um clique: aba prévia (trocada pelo próximo clique). Dois cliques: aba fixa, para editar. Um arquivo
        aberto num grupo é mostrado lá (nunca em dois ao mesmo tempo); um novo vai para `grupo` ou para o grupo usado
        por último."""
        if nome == ROTEIRO:                               # sempre aberto: é mostrado onde estiver
            alvo = self._grupo_de(ROTEIRO)
            alvo.barra.setCurrentIndex(alvo.indice(ROTEIRO))
            self._ativo = alvo
            return
        alvo = self._grupo_de(nome) or grupo or self._ativo
        try:
            alvo.mostrar(nome, lambda: self._pagina(nome), fixa=fixa)
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, "Não foi possível abrir", str(exc))
            return
        self._mostrar_lado(alvo)

    def abrir_ao_lado(self, nome: str) -> None:
        """Abre no outro grupo, para ler dois arquivos juntos. Já aberto (o roteiro está sempre), a aba muda de
        painel."""
        if self._grupo_de(nome) is not None:
            self.mover_de_lado(nome)
        else:
            self.abrir_arquivo(nome, fixa=True, grupo=self.lado)

    def mover_de_lado(self, nome: str, para: AreaAbas | None = None) -> None:
        """A aba passa para o outro grupo (ou para `para`) como está: texto não salvo e desfazer incluídos."""
        origem = self._grupo_de(nome)
        if origem is None:
            return
        destino = para or (self.lado if origem is self.area else self.area)
        if destino is origem:
            return
        destino.receber(origem.retirar(nome))
        self._mostrar_lado(destino)
        self._reservar_largura()                          # a mesa pode ter mudado de painel

    def _mostrar_lado(self, grupo: AreaAbas) -> None:
        self._ativo = grupo
        if grupo is self.lado and self.lado.isHidden():
            self.orientar_divisao(self._ultima_divisao)
            self._ativo = self.lado

    def _foco_mudou(self, _antes, agora) -> None:
        """O grupo onde se clicou ou digitou por último recebe o próximo arquivo aberto pela árvore."""
        if agora is None or not shiboken6.isValid(self.lado):  # saindo: o sinal é do app e chega depois
            return
        if self.lado.isVisible() and self.lado.isAncestorOf(agora):
            self._ativo = self.lado
        elif self.area.isAncestorOf(agora):
            self._ativo = self.area

    def _pagina(self, nome: str):
        dados = self.projeto.ler_arquivo(nome)
        if dados is None:
            raise ErroProjeto(f"{nome} não existe mais no projeto")
        if (texto := como_texto(dados)) is None:
            pagina = PaginaOutro(nome, len(dados))
            pagina.abrir_fora.connect(self.abrir_fora_copia)
            return pagina
        editor = EditorTexto(nome, *texto, pausa_ms=self._pausa_ms)
        editor.setFont(self.janela.veio.font())
        editor.pediu_salvar.connect(self._salvar_texto)
        editor.recebeu.connect(self.janela.recebido_fora)  # um trecho da mesa solto aqui, movendo, sai de lá
        return editor

    def _salvar_texto(self, nome: str) -> Exception | None:
        editor = next((e for e in self._editores() if e.nome == nome), None)
        if not isinstance(editor, EditorTexto) or not editor.pendente:
            return None
        try:
            self.projeto.gravar_arquivo(editor.nome, editor.conteudo())
        except (ErroProjeto, OSError) as exc:
            self.janela._avisar(f"{editor.nome} não foi salvo: {exc}", alerta=True)
            return exc
        editor.salvo()
        return None

    def _salvar_textos(self) -> Exception | None:
        erros = [e for ed in (self._editores() if hasattr(self, "area") else [])
                 if (e := self._salvar_texto(ed.nome)) is not None]
        return erros[0] if erros else None

    def _ao_fechar_aba(self, nome: str) -> None:
        self._salvar_texto(nome)

    def _aba_mudou(self, grupo: AreaAbas, nome: str) -> None:
        self._ativo = grupo
        aba = grupo.ativa()
        if aba is not None:
            (self.janela.veio if nome == ROTEIRO else aba.pagina).setFocus()

    def abrir_fora_copia(self, nome: str) -> None:
        """Um arquivo que o EVR não edita, numa cópia temporária, no programa padrão do sistema."""
        try:
            dados = self.projeto.ler_arquivo(nome)
            destino = Path(tempfile.gettempdir(), "evr-abertos", self.projeto.identificador, *nome.split("/"))
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(dados or b"")
        except (ErroProjeto, OSError) as exc:
            self.informar(self.janela, "Não foi possível abrir", str(exc))
            return
        self.abrir_fora(destino)
        self.janela._avisar(f"{nome} aberto fora do EVR, numa cópia: o que mudar lá não volta ao projeto.")
