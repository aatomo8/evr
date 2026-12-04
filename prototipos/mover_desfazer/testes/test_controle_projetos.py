"""Projetos na janela: salvamento automático, fechar, trocar de projeto e "Salvar como"."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import arquivo  # noqa: E402
import controle_projetos as cp  # noqa: E402
import janela as j  # noqa: E402
import projetos_dialogo as pd  # noqa: E402
from aparencia import Cores, Preferencias  # noqa: E402
from documento import Estado  # noqa: E402
from projetos import ARQUIVO_ROTEIRO, Biblioteca, ProjetoEmUso  # noqa: E402


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    j.estudo.carregar_fontes()
    return app


class Respostas:
    """Troca os diálogos do controle; cada pergunta consome a próxima resposta da lista dela."""

    def __init__(self, controle):
        self.nomes, self.projetos, self.pastas, self.salvar, self.perguntas = [], [], [], [], []
        self.feitas, self.informados, self.listas = [], [], []
        controle.perguntar_nome = lambda _pai, _titulo: self.nomes.pop(0)
        controle.escolher_projeto = lambda _pai, itens, atual: self.listas.append((itens, atual)) or self.projetos.pop(0)
        controle.escolher_pasta_de_projeto = lambda _pai, _inicio: self.pastas.pop(0)
        controle.escolher_para_salvar = lambda _pai, sugestao: self.feitas.append(sugestao) or self.salvar.pop(0)
        controle.perguntar = lambda _pai, titulo, _texto, opcoes: (self.feitas.append((titulo, [o for o, _ in opcoes]))
                                                                   or self.perguntas.pop(0))
        controle.informar = lambda _pai, titulo, texto: self.informados.append((titulo, texto))


@pytest.fixture
def iniciar(app, tmp_path):
    controles = []

    def criar(base=tmp_path / "app", pausa_ms=20, maximo_ms=10_000):
        controle = cp.ControleProjetos(Biblioteca(base), Preferencias(), pausa_ms=pausa_ms, maximo_ms=maximo_ms)
        controle.respostas = Respostas(controle)
        controle.pasta_documentos = lambda: tmp_path / "documentos"
        janela = controle.iniciar()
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
    return arquivo.abrir(controle.projeto.arquivo)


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
    focado = c.projeto.pasta
    c.janela.close()
    assert c.projeto is None and arquivo.abrir(focado / ARQUIVO_ROTEIRO).texto == "fim"
    d = iniciar()
    assert d.projeto.pasta == focado and d.janela.veio.texto() == "fim"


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
    c.projeto.arquivo.write_text(arquivo.serializar(Estado("de fora")), encoding="utf-8")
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
    antigo = c.projeto.pasta
    c.janela.close()
    assert c.projeto is None and arquivo.abrir(destino / ARQUIVO_ROTEIRO).texto == "meu"
    # O que o outro programa gravou não se perdeu: o roteiro da pasta do EVR virou cópia de segurança.
    assert not antigo.exists() and arquivo.abrir(c.biblioteca.copias(antigo)[-1]).texto == "de fora"


def test_gravar_por_cima_depois_de_mudanca_externa(iniciar):
    c = iniciar()
    c.projeto.arquivo.write_text(arquivo.serializar(Estado("de fora")), encoding="utf-8")
    digitar(c, "meu")
    assert esperar(lambda: c.salvamento.parado, 3000)
    c.respostas.perguntas.append(cp.SOBRESCREVER)
    c.salvar_agora()
    assert no_disco(c).texto == "meu" and not c.salvamento.parado
    assert [arquivo.abrir(x).texto for x in c.biblioteca.copias(c.projeto.pasta)][-1] == "de fora"


def test_novo_projeto_salva_o_anterior_e_tem_historico_proprio(iniciar):
    c = iniciar(pausa_ms=60_000)
    digitar(c, "primeiro")
    anterior = c.projeto.pasta
    c.respostas.nomes.append("Outro")
    c.novo()
    assert arquivo.abrir(anterior / ARQUIVO_ROTEIRO).texto == "primeiro"
    assert c.projeto.nome == "Outro" and c.janela.veio.texto() == "" and c.janela.titulo.text() == "Outro"
    assert c.janela.windowTitle() == "Outro — EVR (protótipo)"
    assert not c.janela.acao_desfazer.isEnabled()
    digitar(c, "x")
    c.janela.desfazer()
    c.janela.desfazer()                                   # não volta ao projeto anterior
    assert c.janela.veio.texto() == ""
    c.abrir(anterior)                                     # "Abrir recente"
    assert c.janela.veio.texto() == "primeiro" and c.projeto.pasta == anterior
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
    c.respostas.projetos += [None, pd.Escolha(pd.OUTRA_PASTA)]
    c.respostas.pastas.append(None)
    c.respostas.salvar.append(None)
    c.abrir()
    c.novo()
    c.abrir()
    assert not c.salvar_como()
    assert c.projeto is projeto


def test_salvar_como_leva_o_projeto_e_continua_salvando_la(iniciar, tmp_path):
    c = iniciar()
    digitar(c, "abc")
    antigo = c.projeto.pasta
    destino = tmp_path / "documentos" / "Roteiro"
    destino.parent.mkdir()
    c.respostas.salvar.append(destino)
    assert c.salvar_como()
    assert c.respostas.feitas[-1] == tmp_path / "documentos" / "Sem título"
    assert not antigo.exists() and arquivo.abrir(destino / ARQUIVO_ROTEIRO).texto == "abc"
    assert str(destino) in c.janela.mensagem and c.janela.titulo.text() == "Roteiro"
    digitar(c, "d")
    esperar_salvo(c)
    assert arquivo.abrir(destino / ARQUIVO_ROTEIRO).texto == "abcd"


def test_projeto_em_uso_nao_e_aberto_de_novo(iniciar, tmp_path):
    c = iniciar()
    outra = Biblioteca(tmp_path / "app").criar("Ocupado")          # aberto "em outra janela"
    c.abrir(outra.pasta)
    assert c.respostas.informados and c.projeto.nome == "Sem título"
    outra.fechar()


def test_ultimo_projeto_em_uso_impede_abrir(iniciar, tmp_path):
    c = iniciar()
    with pytest.raises(ProjetoEmUso):
        cp.ControleProjetos(Biblioteca(tmp_path / "app")).iniciar()
    assert c.projeto is not None


def test_ultimo_projeto_ilegivel_abre_um_novo_sem_tocar_nele(app, tmp_path):
    bib = Biblioteca(tmp_path / "app")
    pasta = tmp_path / "ruim"
    pasta.mkdir()
    ruim = pasta / ARQUIVO_ROTEIRO
    ruim.write_text("não é do EVR", encoding="utf-8")
    bib.lembrar(pasta)
    c = cp.ControleProjetos(bib)
    informados = []
    c.informar = lambda _pai, titulo, texto: informados.append(titulo)
    c.iniciar()
    assert informados and c.projeto.nome == "Sem título"
    assert ruim.read_text(encoding="utf-8") == "não é do EVR"
    c.janela.close()
    c.janela.deleteLater()


def test_lista_de_projetos_abre_o_escolhido(iniciar):
    c = iniciar()
    primeiro = c.projeto.pasta
    c.respostas.nomes.append("Outro")
    c.novo()
    c.respostas.projetos.append(pd.Escolha(pd.ABRIR, primeiro))
    c.abrir()
    itens, atual = c.respostas.listas[-1]
    assert {i.nome for i in itens} == {"Sem título", "Outro"} and atual.name == "Outro"
    assert c.projeto.pasta == primeiro


def test_lista_pode_criar_projeto_e_abrir_de_outra_pasta(iniciar, tmp_path):
    c = iniciar()
    c.respostas.projetos.append(pd.Escolha(pd.NOVO))
    c.respostas.nomes.append("Pela lista")
    c.abrir()
    assert c.projeto.nome == "Pela lista"
    externo = tmp_path / "copiado"
    externo.mkdir()
    (externo / ARQUIVO_ROTEIRO).write_text(arquivo.serializar(Estado("de fora")), encoding="utf-8")
    c.respostas.projetos.append(pd.Escolha(pd.OUTRA_PASTA))
    c.respostas.pastas.append(externo)
    c.abrir()
    assert c.projeto.pasta == externo.resolve() and c.janela.veio.texto() == "de fora"
    assert externo.resolve() in c.biblioteca.recentes()


def test_dialogo_da_lista(app, tmp_path):
    from projetos import ItemProjeto
    a, b = tmp_path / "A", tmp_path / "B"
    itens = [ItemProjeto(a, True, 1_800_000_000), ItemProjeto(b, False, 1_700_000_000)]
    dialogo = pd.DialogoProjetos(None, itens, atual=a)
    assert dialogo.lista.topLevelItem(0).text(0) == "A (aberto)"
    assert dialogo.lista.topLevelItem(1).text(1) == str(b)
    assert dialogo.lista.currentItem() is dialogo.lista.topLevelItem(1)   # o aberto não pode ser escolhido
    dialogo.botao_abrir.click()
    assert dialogo.escolha == pd.Escolha(pd.ABRIR, b)
    vazio = pd.DialogoProjetos(None, itens[:1], atual=a)
    assert not vazio.botao_abrir.isEnabled() and not vazio.vazio.isHidden()
    vazio.botao_outra.click()
    assert vazio.escolha == pd.Escolha(pd.OUTRA_PASTA)
    dialogo.deleteLater()
    vazio.deleteLater()
