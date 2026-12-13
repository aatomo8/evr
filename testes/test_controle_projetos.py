"""Projetos na janela: salvamento automático, fechar, trocar de projeto e "Salvar como"."""

import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from evr import arquivo  # noqa: E402
from evr import controle_projetos as cp  # noqa: E402
from evr import janela as j  # noqa: E402
from evr import projetos_dialogo as pd  # noqa: E402
from evr.aparencia import Cores, Preferencias  # noqa: E402
from evr.documento import Card, Estado  # noqa: E402
from evr.pacote import ROTEIRO, Pacote  # noqa: E402
from evr.projetos import Biblioteca, ProjetoEmUso, ler_roteiro  # noqa: E402
from test_projetos import escrever_de_fora  # noqa: E402


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    j.visual.carregar_fontes()
    return app


class Respostas:
    """Troca os diálogos do controle; cada pergunta consome a próxima resposta da lista dela."""

    def __init__(self, controle):
        self.nomes, self.projetos, self.pastas, self.salvar, self.perguntas = [], [], [], [], []
        self.importar, self.exportar = [], []
        self.feitas, self.informados, self.listas = [], [], []
        controle.perguntar_nome = lambda _pai, _titulo: self.nomes.pop(0)
        controle.escolher_projeto = lambda _pai, bib, atual: (self.listas.append((bib.listar(), atual))
                                                                or self.projetos.pop(0))
        controle.escolher_arquivo_de_projeto = lambda _pai, _inicio: self.pastas.pop(0)
        controle.escolher_pasta_para_importar = lambda _pai, _inicio: self.importar.pop(0)
        controle.escolher_pasta_para_exportar = lambda _pai, _sugestao: self.exportar.pop(0)
        controle.escolher_para_salvar = lambda _pai, sugestao: self.feitas.append(sugestao) or self.salvar.pop(0)
        controle.perguntar = lambda _pai, titulo, _texto, opcoes: (self.feitas.append((titulo, [o for o, _ in opcoes]))
                                                                   or self.perguntas.pop(0))
        controle.informar = lambda _pai, titulo, texto: self.informados.append((titulo, texto))


@pytest.fixture
def iniciar(app, tmp_path):
    controles = []

    def criar(base=tmp_path / "app", pausa_ms=20, maximo_ms=10_000, caminho=None):
        controle = cp.ControleProjetos(Biblioteca(base), Preferencias(), pausa_ms=pausa_ms, maximo_ms=maximo_ms)
        controle.respostas = Respostas(controle)
        controle.pasta_documentos = lambda: tmp_path / "documentos"
        janela = controle.iniciar(caminho)
        controles.append(controle)
        janela.show()
        janela.veio.setFocus()
        app.processEvents()
        return controle

    yield criar
    for controle in controles:
        if controle.projeto is not None:
            controle.respostas.perguntas[:] = [cp.DESCARTAR] * 3
            controle.janela.close()
        controle.janela.deleteLater()
    app.processEvents()


def digitar(controle, texto):
    controle.janela.veio.setFocus()
    QTest.keyClicks(controle.janela.veio, texto)


def no_disco(controle) -> Estado:
    return ler_roteiro(controle.projeto.caminho)


def esperar(condicao, ms: int) -> bool:
    """Processa eventos até a condição valer (o PySide6 não tem QTest.qWaitFor)."""
    for _ in range(ms // 10):
        if condicao():
            return True
        QTest.qWait(10)
    return condicao()


def esperar_salvo(controle):
    assert esperar(lambda: not controle.salvamento.pendente and not controle.salvamento.gravando, 3000)


def test_primeira_vez_cria_um_projeto_na_pasta_oculta(iniciar, tmp_path):
    c = iniciar()
    assert c.projeto.interno and c.projeto.nome == "Sem título"
    assert c.janela.titulo.text() == "Sem título" and "Sem título" in c.janela.windowTitle()
    assert "Salvo automaticamente na pasta do EVR" in c.janela.mensagem
    assert c.janela.acao_salvar.isEnabled() and c.janela.acao_novo.text() == "&Novo projeto…"
    assert c.janela.acao_abrir.text() == "&Projetos…"


def test_digitar_salva_sozinho_depois_da_pausa(iniciar):
    c = iniciar()
    digitar(c, "abc")
    assert c.salvamento.pendente
    esperar_salvo(c)
    assert no_disco(c).texto == "abc"
    assert "Salvo automaticamente" in c.janela.mensagem


def test_escrever_sem_parar_tambem_salva(iniciar):
    c = iniciar(pausa_ms=10_000, maximo_ms=50)
    digitar(c, "a")
    assert esperar(lambda: no_disco(c).texto == "a", 3000)


def test_fechar_salva_o_que_falta_e_reabre_o_ultimo(iniciar, app):
    c = iniciar(pausa_ms=60_000)
    digitar(c, "fim")
    focado = c.projeto.caminho
    c.janela.close()
    assert c.projeto is None and ler_roteiro(focado).texto == "fim"
    d = iniciar()
    assert d.projeto.caminho == focado and d.janela.veio.texto() == "fim"


def test_cores_e_desfazer_tambem_sao_salvos(iniciar):
    c = iniciar()
    digitar(c, "abc")
    j_ = c.janela
    j_.veio.selectAll()
    j_._guardar("esquerda")
    id_ = c.janela.documento.estado.esquerda[0].id
    j_._executar(lambda: j_.documento.definir_cores_card(id_, "escuro", Cores("#000000", "#ff8800", True)))
    esperar_salvo(c)
    assert no_disco(c).esquerda[0].cores_em("escuro") == Cores("#000000", "#ff8800", True)
    j_.desfazer()
    esperar_salvo(c)
    assert no_disco(c).esquerda[0].cores == ()


def test_mudanca_externa_para_o_salvamento_e_fechar_pergunta(iniciar, tmp_path):
    c = iniciar()
    escrever_de_fora(c.projeto.caminho, Estado("de fora"))
    digitar(c, "meu")
    assert esperar(lambda: c.salvamento.parado, 3000)
    assert "mudado fora do EVR" in c.janela.mensagem
    assert c.janela.aviso.text() == c.janela.mensagem        # o alerta cabe inteiro no canto
    assert c.janela.aviso.property("alerta")                 # em destaque no canto do menu
    assert no_disco(c).texto == "de fora"
    c.respostas.perguntas.append(None)                    # cancelar: a janela continua
    c.janela.close()
    assert c.projeto is not None and c.respostas.feitas[-1][1] == [cp.SALVAR_COMO, cp.SOBRESCREVER, cp.DESCARTAR]
    destino = tmp_path / "documentos" / "Meu"
    destino.parent.mkdir()
    c.respostas.perguntas.append(cp.SALVAR_COMO)
    c.respostas.salvar.append(destino)
    antigo = c.projeto.caminho
    c.janela.close()
    assert c.projeto is None and ler_roteiro(destino.with_name("Meu.evr")).texto == "meu"
    # O que o outro programa gravou não se perdeu: o arquivo da pasta do EVR ficou como ele deixou.
    assert ler_roteiro(antigo).texto == "de fora"


def test_gravar_por_cima_depois_de_mudanca_externa(iniciar):
    c = iniciar()
    escrever_de_fora(c.projeto.caminho, Estado("de fora"))
    digitar(c, "meu")
    assert esperar(lambda: c.salvamento.parado, 3000)
    c.respostas.perguntas.append(cp.SOBRESCREVER)
    c.salvar_agora()
    assert no_disco(c).texto == "meu" and not c.salvamento.parado
    assert [ler_roteiro(x).texto for x in c.biblioteca.copias(c.projeto.caminho)][-1] == "de fora"


def test_novo_projeto_salva_o_anterior_e_tem_historico_proprio(iniciar):
    c = iniciar(pausa_ms=60_000)
    digitar(c, "primeiro")
    anterior = c.projeto.caminho
    c.respostas.nomes.append("Outro")
    c.novo()
    assert ler_roteiro(anterior).texto == "primeiro"
    assert c.projeto.nome == "Outro" and c.janela.veio.texto() == "" and c.janela.titulo.text() == "Outro"
    assert c.janela.windowTitle() == "Outro — EVR"
    assert not c.janela.acao_desfazer.isEnabled()
    digitar(c, "x")
    c.janela.desfazer()
    c.janela.desfazer()                                   # não volta ao projeto anterior
    assert c.janela.veio.texto() == ""
    c.abrir(anterior)                                     # "Abrir recente"
    assert c.janela.veio.texto() == "primeiro" and c.projeto.caminho == anterior
    assert c.janela.titulo.text() == "Sem título" and c.janela.windowTitle().startswith("Sem título — ")


def test_menu_de_recentes(iniciar):
    c = iniciar()
    c.respostas.nomes.append("Outro")
    c.novo()
    c._montar_recentes()
    assert [a.text() for a in c.menu_recentes.actions()] == ["Sem título"]
    c.menu_recentes.actions()[0].trigger()
    assert c.projeto.nome == "Sem título"


def test_cancelar_dialogos_nao_muda_nada(iniciar):
    c = iniciar()
    projeto = c.projeto
    c.respostas.nomes.append(None)
    c.respostas.projetos += [None, pd.Escolha(pd.OUTRO_ARQUIVO), pd.Escolha(pd.IMPORTAR)]
    c.respostas.pastas.append(None)
    c.respostas.importar.append(None)
    c.respostas.salvar.append(None)
    c.respostas.exportar.append(None)
    c.abrir()
    c.novo()
    c.abrir()
    c.abrir()
    assert not c.salvar_como() and not c.exportar_pasta()
    assert c.projeto is projeto


def test_salvar_como_leva_o_projeto_e_continua_salvando_la(iniciar, tmp_path):
    c = iniciar()
    digitar(c, "abc")
    antigo = c.projeto.caminho
    destino = tmp_path / "documentos" / "Roteiro.evr"
    destino.parent.mkdir()
    c.respostas.salvar.append(destino)
    assert c.salvar_como()
    assert c.respostas.feitas[-1] == tmp_path / "documentos" / "Sem título"
    assert not antigo.exists() and ler_roteiro(destino).texto == "abc"
    assert str(destino) in c.janela.mensagem and c.janela.titulo.text() == "Roteiro"
    digitar(c, "d")
    esperar_salvo(c)
    assert ler_roteiro(destino).texto == "abcd"


def test_projeto_em_uso_nao_e_aberto_de_novo(iniciar, tmp_path):
    c = iniciar()
    outra = Biblioteca(tmp_path / "app").criar("Ocupado")          # aberto "em outra janela"
    c.abrir(outra.caminho)
    assert c.respostas.informados and c.projeto.nome == "Sem título"
    outra.fechar()


def test_ultimo_projeto_em_uso_impede_abrir(iniciar, tmp_path):
    c = iniciar()
    with pytest.raises(ProjetoEmUso):
        cp.ControleProjetos(Biblioteca(tmp_path / "app")).iniciar()
    assert c.projeto is not None


def test_ultimo_projeto_ilegivel_abre_um_novo_sem_tocar_nele(app, tmp_path):
    bib = Biblioteca(tmp_path / "app")
    ruim = tmp_path / "ruim.evr"
    pacote = Pacote.criar(ruim)
    pacote.gravar(ROTEIRO, "não é do EVR".encode())
    pacote.fechar()
    antes = ruim.read_bytes()
    bib.lembrar(ruim)
    c = cp.ControleProjetos(bib)
    informados = []
    c.informar = lambda _pai, titulo, texto: informados.append(titulo)
    c.iniciar()
    assert informados and c.projeto.nome == "Sem título"
    assert ruim.read_bytes() == antes
    c.janela.close()
    c.janela.deleteLater()


def test_lista_de_projetos_abre_o_escolhido(iniciar):
    c = iniciar()
    primeiro = c.projeto.caminho
    c.respostas.nomes.append("Outro")
    c.novo()
    c.respostas.projetos.append(pd.Escolha(pd.ABRIR, primeiro))
    c.abrir()
    itens, atual = c.respostas.listas[-1]
    assert {i.nome for i in itens} == {"Sem título", "Outro"} and atual.stem == "Outro"
    assert c.projeto.caminho == primeiro


def test_lista_pode_criar_projeto_e_abrir_outro_arquivo(iniciar, tmp_path):
    c = iniciar()
    c.respostas.projetos.append(pd.Escolha(pd.NOVO))
    c.respostas.nomes.append("Pela lista")
    c.abrir()
    assert c.projeto.nome == "Pela lista"
    externo = tmp_path / "copiado.evr"
    pacote = Pacote.criar(externo)
    pacote.gravar(ROTEIRO, arquivo.serializar(Estado("de fora")).encode())
    pacote.fechar()
    c.respostas.projetos.append(pd.Escolha(pd.OUTRO_ARQUIVO))
    c.respostas.pastas.append(externo)
    c.abrir()
    assert c.projeto.caminho == externo.resolve() and c.janela.veio.texto() == "de fora"
    assert externo.resolve() in c.biblioteca.recentes()


def _dialogo(bib, atual):
    dialogo = pd.DialogoProjetos(None, bib, atual)
    dialogo.perguntas = []
    dialogo.confirmar = lambda _pai, titulo, _texto, _botao, perigo=False: dialogo.perguntas.append(titulo) or True
    dialogo.informar = lambda _pai, titulo, texto: dialogo.perguntas.append((titulo, texto))
    return dialogo


def _nomes(dialogo):
    return [dialogo._item(dialogo.lista.topLevelItem(i)).nome for i in range(dialogo.lista.topLevelItemCount())]


@pytest.fixture
def lixeira(monkeypatch, tmp_path):
    """A lixeira do sistema trocada por uma pasta do teste: os testes nunca mexem na lixeira de verdade."""
    destino = tmp_path / "lixeira"
    destino.mkdir()

    class QFileFalso:
        @staticmethod
        def moveToTrash(caminho):
            Path(caminho).rename(destino / Path(caminho).name)
            return True

    from evr import projetos
    monkeypatch.setattr(projetos, "QFile", QFileFalso)
    return destino


def test_dialogo_da_lista(app, tmp_path):
    bib = Biblioteca(tmp_path / "app")
    a = bib.criar("A")
    b = bib.criar("B")
    b.gravar(Estado("um dois três", (Card("e1", "x"),), (Card("d1", "y"), Card("d2", "z"))))
    b.fechar()
    os.utime(b.caminho, (1_700_000_000, 1_700_000_000))
    dialogo = _dialogo(bib, a.caminho)
    assert _nomes(dialogo) == ["A", "B"]                                    # do mais recente para o mais antigo
    assert dialogo.lista.topLevelItem(0).text(0) == "A  ·  aberto"
    assert dialogo.lista.currentItem() is dialogo.lista.topLevelItem(1)   # o aberto não é o escolhido de início
    assert dialogo.info["palavras"].text() == "3 palavras"
    assert dialogo.info["cards"].text() == "1 à esquerda, 2 à direita"
    assert dialogo.lista.topLevelItem(1).text(pd.COL_CRIADO) != "—"     # ext4, APFS e NTFS informam a criação
    dialogo.lista.sortByColumn(pd.COL_MODIFICADO, Qt.AscendingOrder)      # ordena pela data, não pelo texto
    assert _nomes(dialogo) == ["B", "A"]
    dialogo.lista.setCurrentItem(dialogo.lista.topLevelItem(1))
    assert not dialogo.botao_abrir.isEnabled() and not dialogo.botao_lixeira.isEnabled()
    assert not dialogo.motivo.isHidden()
    dialogo.lista.setCurrentItem(dialogo.lista.topLevelItem(0))
    dialogo.botao_abrir.click()
    assert dialogo.escolha == pd.Escolha(pd.ABRIR, b.caminho)
    vazio = _dialogo(bib, a.caminho)
    vazio.busca.setText("nada")
    assert vazio.lista.currentItem() is None or vazio.lista.currentItem().isHidden()
    assert not vazio.vazio.isHidden() and vazio.contagem.text() == "0 de 2"
    vazio.botao_outra.click()
    assert vazio.escolha == pd.Escolha(pd.OUTRO_ARQUIVO)
    a.fechar()
    dialogo.deleteLater()
    vazio.deleteLater()


def test_dialogo_busca_sem_acentos(app, tmp_path):
    bib = Biblioteca(tmp_path / "app")
    for nome in ("Ação", "Outro"):
        bib.criar(nome).fechar()
    dialogo = _dialogo(bib, None)
    dialogo.busca.setText("acao")
    visiveis = [dialogo._item(linha).nome for linha in dialogo._visiveis()]
    assert visiveis == ["Ação"] and dialogo._selecionado().nome == "Ação"
    dialogo.deleteLater()


def test_dialogo_apaga_para_a_lixeira_e_de_vez(app, tmp_path, lixeira):
    bib = Biblioteca(tmp_path / "app")
    aberto = bib.criar("Aberto")
    for nome in ("X", "Y"):
        bib.criar(nome).fechar()
    dialogo = _dialogo(bib, aberto.caminho)
    dialogo.lista.setCurrentItem(dialogo._linha_de(bib.pasta_projetos / "X.evr"))
    dialogo.botao_lixeira.click()
    assert (lixeira / "X.evr").exists() and "X" not in _nomes(dialogo)
    assert dialogo._selecionado() is not None and dialogo._selecionado().nome != "Aberto"
    dialogo.lista.setCurrentItem(dialogo._linha_de(bib.pasta_projetos / "Y.evr"))
    dialogo._apagar(permanente=True)
    assert not (bib.pasta_projetos / "Y.evr").exists() and not (lixeira / "Y.evr").exists()
    assert _nomes(dialogo) == ["Aberto"]
    dialogo._apagar(permanente=True)                      # o aberto nunca é apagado, nem pelo atalho
    assert aberto.caminho.exists()
    assert dialogo.perguntas == ["Mover para a lixeira", "Apagar permanentemente"]
    aberto.fechar()
    dialogo.deleteLater()


def test_dialogo_cancelar_nao_apaga_e_renomear(app, tmp_path, lixeira):
    bib = Biblioteca(tmp_path / "app")
    bib.criar("X").fechar()
    dialogo = _dialogo(bib, None)
    dialogo.confirmar = lambda *_a, **_k: False
    dialogo.botao_apagar.click()
    dialogo.botao_lixeira.click()
    assert (bib.pasta_projetos / "X.evr").exists()
    dialogo.pedir_nome = lambda _pai, atual: "Novo nome"
    dialogo.botao_renomear.click()
    assert _nomes(dialogo) == ["Novo nome"] and dialogo._selecionado().nome == "Novo nome"
    dialogo.deleteLater()


def test_importar_pasta_pela_lista(iniciar, tmp_path):
    c = iniciar(pausa_ms=60_000)
    digitar(c, "atual")
    anterior = c.projeto.caminho
    pasta = tmp_path / "Pesquisas"
    pasta.mkdir()
    (pasta / "fontes.md").write_bytes(b"f")
    c.respostas.projetos.append(pd.Escolha(pd.IMPORTAR))
    c.respostas.importar.append(pasta)
    c.abrir()
    assert ler_roteiro(anterior).texto == "atual"         # o anterior foi gravado antes da troca
    assert c.projeto.nome == "Pesquisas" and c.projeto.interno and c.janela.veio.texto() == ""
    assert c.projeto._pacote.ler("fontes.md") == b"f"


def test_exportar_pasta_grava_antes(iniciar, tmp_path):
    c = iniciar(pausa_ms=60_000)
    digitar(c, "ainda sem salvar")
    destino = tmp_path / "documentos" / "Exportado"
    destino.parent.mkdir()
    c.respostas.exportar.append(destino)
    assert c.exportar_pasta()
    assert arquivo.abrir(destino / ROTEIRO).texto == "ainda sem salvar"
    assert c.acao_exportar_pasta in c.janela.menu_arquivo.actions()
    assert c.acao_importar in c.janela.menu_arquivo.actions()


def test_iniciar_com_um_arquivo_abre_e_lembra_o_lugar(iniciar, tmp_path):
    externo = tmp_path / "levado" / "Projeto.evr"
    externo.parent.mkdir()
    pacote = Pacote.criar(externo)
    pacote.gravar(ROTEIRO, arquivo.serializar(Estado("de outro computador")).encode())
    pacote.fechar()
    c = iniciar(caminho=externo)
    assert c.projeto.caminho == externo.resolve() and c.janela.veio.texto() == "de outro computador"
    assert c.biblioteca.ultimo() == externo.resolve()
    digitar(c, "!")
    esperar_salvo(c)
    assert ler_roteiro(externo).texto == "!de outro computador"
