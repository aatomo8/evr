"""Barra lateral: arquivos dentro do projeto (trazer, mover, apagar), a árvore e o arraste vindo de fora."""

import os
import sqlite3
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QDropEvent  # noqa: E402

from evr import controle_projetos as cp  # noqa: E402
from evr.barra_lateral import NOME, PASTA, ArvoreArquivos  # noqa: E402
from evr.pacote import ROTEIRO, ErroPacote, Pacote  # noqa: E402
from evr.projetos import Biblioteca, ErroProjeto, MudancaExterna  # noqa: E402
from test_controle_projetos import app, iniciar  # noqa: E402,F401 - fixtures


@pytest.fixture
def projeto(tmp_path):
    p = Biblioteca(tmp_path / "app").criar("Projeto")
    yield p
    p.fechar()


@pytest.fixture
def fora(tmp_path):
    """Arquivos e pastas "no gerenciador de arquivos"."""
    raiz = tmp_path / "fora"
    (raiz / "Pesquisa" / "Sub").mkdir(parents=True)
    (raiz / "notas.md").write_bytes(b"n")
    (raiz / "Pesquisa" / "a.md").write_bytes(b"a")
    (raiz / "Pesquisa" / "Sub" / "b.pdf").write_bytes(b"%PDF")
    (raiz / "Pesquisa" / ".DS_Store").write_bytes(b"lixo")
    return raiz


# ====================================================================== pacote

def test_renomear_e_remover_pastas_inteiras(tmp_path):
    p = Pacote.criar(tmp_path / "p.evr")
    p.gravar_varios([("A/x.md", b"x", None), ("A/B/y.md", b"y", None), ("A_c/z.md", b"z", None)])
    p.renomear("A", "Nova")
    assert p.nomes() == ["A_c/z.md", "Nova/B/y.md", "Nova/x.md"]           # "_" não é curinga
    with pytest.raises(ErroPacote, match="dentro dela"):
        p.renomear("Nova", "Nova/B/Nova")
    p.remover("Nova")
    assert p.nomes() == ["A_c/z.md"]
    p.fechar()


def test_nome_livre_e_colisoes_fora_do_ascii(tmp_path):
    p = Pacote.criar(tmp_path / "p.evr")
    p.gravar("Ação.md", b"1")
    assert p.nome_livre("AÇÃO.md") == "AÇÃO 2.md" and p.nome_livre("novo.md") == "novo.md"
    assert p.nome_livre("Ação.md", reservados={"Ação 2.md"}) == "Ação 3.md"
    with pytest.raises(ErroPacote, match="maiúsculas"):
        p.gravar("AÇÃO.md", b"2")
    p.gravar("Pasta/x.md", b"x")
    with pytest.raises(ErroPacote, match="é uma pasta"):
        p.gravar("Pasta", b"arquivo com nome de pasta")
    with pytest.raises(ErroPacote, match="não uma pasta"):
        p.gravar("Ação.md/dentro.md", b"x")
    p.fechar()


def test_varios_arquivos_entram_todos_ou_nenhum(tmp_path):
    p = Pacote.criar(tmp_path / "p.evr")
    with pytest.raises(ErroPacote):
        p.gravar_varios([("ok.md", b"1", None), ("con.md", b"2", None)])
    assert p.nomes() == []
    p.fechar()


# ====================================================================== projeto

def test_trazer_arquivos_e_pastas(projeto, fora):
    nomes = projeto.trazer([fora / "notas.md", fora / "Pesquisa"])
    assert nomes == ["notas.md", "Pesquisa/Sub/b.pdf", "Pesquisa/a.md"]    # sem o lixo do sistema
    assert projeto.arquivos() == ["Pesquisa/Sub/b.pdf", "Pesquisa/a.md", "notas.md", ROTEIRO]
    assert projeto.ler_arquivo("Pesquisa/Sub/b.pdf") == b"%PDF"
    assert (fora / "notas.md").exists()                    # copiados: o original fica


def test_trazer_de_novo_nunca_substitui(projeto, fora):
    projeto.trazer([fora / "notas.md", fora / "Pesquisa"])
    assert projeto.trazer([fora / "notas.md", fora / "Pesquisa"]) == [
        "notas 2.md", "Pesquisa 2/Sub/b.pdf", "Pesquisa 2/a.md"]
    (fora / ROTEIRO).write_bytes(b"outro")
    assert projeto.trazer([fora / ROTEIRO]) == ["roteiro 2.md"]          # o roteiro principal nunca é trocado
    assert projeto.ler_arquivo(ROTEIRO) != b"outro"


def test_trazer_para_dentro_de_uma_pasta(projeto, fora):
    projeto.trazer([fora / "Pesquisa"])
    assert projeto.trazer([fora / "notas.md"], "Pesquisa/Sub") == ["Pesquisa/Sub/notas.md"]


def test_mover_entre_pastas(projeto, fora):
    projeto.trazer([fora / "notas.md", fora / "Pesquisa"])
    assert projeto.mover("notas.md", "Pesquisa") == "Pesquisa/notas.md"
    assert projeto.mover("Pesquisa/Sub", "") == "Sub"
    assert "Sub/b.pdf" in projeto.arquivos()
    with pytest.raises(ErroProjeto, match="Já existe"):
        projeto.trazer([fora / "notas.md"]) and projeto.mover("notas.md", "Pesquisa")
    with pytest.raises(ErroProjeto, match="roteiro principal"):
        projeto.mover(ROTEIRO, "Pesquisa")


def test_apagar_vai_para_a_lixeira(projeto, fora, tmp_path):
    projeto.trazer([fora / "Pesquisa"])
    lixeira = tmp_path / "lixeira"
    lixeira.mkdir()

    def para_a_lixeira(caminho: Path) -> bool:
        caminho.rename(lixeira / caminho.name)
        return True

    projeto.apagar_arquivo("Pesquisa", para_a_lixeira)
    assert projeto.arquivos() == [ROTEIRO]
    assert (lixeira / "Pesquisa" / "Sub" / "b.pdf").read_bytes() == b"%PDF"
    with pytest.raises(ErroProjeto, match="roteiro principal"):
        projeto.apagar_arquivo(ROTEIRO, para_a_lixeira)


def test_lixeira_recusada_nao_tira_nada(projeto, fora):
    projeto.trazer([fora / "notas.md"])
    with pytest.raises(ErroProjeto, match="lixeira"):
        projeto.apagar_arquivo("notas.md", lambda _c: False)
    assert "notas.md" in projeto.arquivos()


def test_mudanca_de_fora_impede_mexer_nos_arquivos(projeto, fora):
    con = sqlite3.connect(projeto.caminho)
    con.execute("INSERT INTO sqlar VALUES ('de-fora.md', 33188, 0, 1, x'00')")
    con.commit()
    con.close()
    with pytest.raises(MudancaExterna):
        projeto.trazer([fora / "notas.md"])
    assert "notas.md" not in projeto.arquivos()


# ====================================================================== árvore

def _itens(arvore):
    return [(i.data(0, NOME), bool(i.data(0, PASTA))) for i in sorted(arvore._todos(), key=lambda i: i.data(0, NOME))]


def test_arvore_pastas_primeiro_e_onde_soltar(app):
    arvore = ArvoreArquivos()
    arvore.mostrar(["z.md", "Pesquisa/a.md", ROTEIRO, "Pesquisa/Sub/b.pdf"])
    raiz = [arvore.topLevelItem(i).text(0) for i in range(arvore.topLevelItemCount())]
    assert raiz == [ROTEIRO, "Pesquisa", "z.md"]                       # o roteiro, depois pastas, depois arquivos
    assert arvore.pasta_de(arvore.item_de("Pesquisa/a.md")) == "Pesquisa"
    assert arvore.pasta_de(arvore.item_de("Pesquisa/Sub")) == "Pesquisa/Sub"
    assert arvore.pasta_de(None) == "" and arvore.pasta_de(arvore.item_de("z.md")) == ""
    assert arvore.item_de(ROTEIRO).font(0).bold()
    arvore.item_de("Pesquisa").setExpanded(True)
    arvore.mostrar(["Pesquisa/a.md", ROTEIRO])               # refazer mantém as pastas abertas
    assert arvore.item_de("Pesquisa").isExpanded()
    arvore.item_de("Pesquisa").setSelected(True)
    arvore.item_de("Pesquisa/a.md").setSelected(True)
    assert arvore.selecionados() == ["Pesquisa"]           # o de dentro vai junto com a pasta
    arvore.deleteLater()


def test_soltar_arquivos_de_fora_na_arvore(app, fora):
    arvore = ArvoreArquivos()
    arvore.resize(300, 400)
    arvore.mostrar([ROTEIRO])
    recebidos = []
    arvore.soltos.connect(lambda caminhos, pasta: recebidos.append((caminhos, pasta)))
    dados = QMimeData()
    dados.setUrls([QUrl.fromLocalFile(str(fora / "notas.md")), QUrl("https://exemplo.invalido/x")])
    evento = QDropEvent(QPointF(150, 390), Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier)
    arvore.dropEvent(evento)
    assert recebidos == [([fora / "notas.md"], "")]          # só arquivos locais; solto no vazio = raiz
    arvore.deleteLater()


# ====================================================================== na janela

def test_barra_na_janela_trazer_mover_apagar(iniciar, fora, tmp_path):
    c = iniciar()
    assert c.barra.isVisibleTo(c.janela) and c._linha_barra.indexOf(c.barra) == 0
    assert c.barra.projetos.currentText() == "Sem título"
    c.trazer([fora / "notas.md", fora / "Pesquisa"])
    assert c.barra.arvore.item_de("Pesquisa/Sub/b.pdf") is not None
    assert "3 arquivo(s) trazido(s)" in c.janela.mensagem
    c.mover_arquivos(["notas.md"], "Pesquisa")
    assert c.barra.arvore.item_de("Pesquisa/notas.md") is not None
    lixeira = tmp_path / "lixeira"
    lixeira.mkdir()
    c.mover_para_lixeira = lambda caminho: caminho.rename(lixeira / caminho.name) or True
    c.respostas.perguntas.append(None)                     # cancelar: nada sai
    c.apagar_arquivos(["Pesquisa"])
    assert "Pesquisa/a.md" in c.projeto.arquivos()
    c.respostas.perguntas.append(cp.APAGAR)
    c.apagar_arquivos(["Pesquisa", ROTEIRO])               # o roteiro é ignorado
    assert c.projeto.arquivos() == [ROTEIRO] and (lixeira / "Pesquisa" / "a.md").exists()


def test_arquivo_que_nao_e_texto_abre_fora_numa_copia(iniciar, fora):
    c = iniciar()
    (fora / "imagem.png").write_bytes(b"\x89PNG\x00\x01")
    c.trazer([fora / "imagem.png"])
    abertos = []
    c.abrir_fora = abertos.append
    c.abrir_arquivo("imagem.png")
    pagina = c.area.ativa().pagina
    pagina.botao.click()
    assert abertos and abertos[0].read_bytes() == b"\x89PNG\x00\x01" and "não volta ao projeto" in c.janela.mensagem


def test_mostrar_esconder_e_trocar_de_lado(iniciar):
    c = iniciar()
    c.acao_mostrar_barra.trigger()
    assert not c.barra.isVisibleTo(c.janela)
    c.posicionar_barra(cp.DIREITA)
    assert c.barra.isVisibleTo(c.janela) and c._linha_barra.indexOf(c.barra) == 1
    assert c.acoes_lado[cp.DIREITA].isChecked() and not c.acoes_lado[cp.ESQUERDA].isChecked()
    assert c.acao_mostrar_barra.shortcut().toString() == "Ctrl+\\"
    assert c.menu_barra.menuAction() in c.janela.menu_exibir.actions()


def test_dropdown_troca_de_projeto(iniciar):
    c = iniciar()
    primeiro = c.projeto.caminho
    c.respostas.nomes.append("Outro")
    c.novo()
    assert c.barra.projetos.currentText() == "Outro"
    indice = c.barra.projetos.findData(str(primeiro))
    c.barra.projetos.activated.emit(indice)
    assert c.projeto.caminho == primeiro and c.barra.projetos.currentText() == "Sem título"
    c.respostas.projetos.append(None)                      # "Todos os projetos…" abre a lista; cancelar
    c.barra.projetos.activated.emit(c.barra.projetos.count() - 1)
    assert c.respostas.listas and c.barra.projetos.currentText() == "Sem título"


def test_roteiro_em_destaque_e_no_topo(app):
    from evr.barra_lateral import ArvoreArquivos
    arvore = ArvoreArquivos()
    arvore.mostrar(["A/x.md", "a.md", ROTEIRO, "z.md"])
    assert arvore.topLevelItem(0).data(0, NOME) == ROTEIRO           # acima das pastas
    item = arvore.topLevelItem(0)
    assert item.font(0).bold() and item.foreground(0).color() == arvore.corRoteiro
    arvore.setStyleSheet("QTreeWidget { qproperty-corRoteiro: #123456; }")
    arvore.ensurePolished()
    assert arvore.corRoteiro == QColor("#123456") and item.foreground(0).color() == QColor("#123456")
