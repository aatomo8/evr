"""Pacote do projeto: SQLite com sqlar, identificação, mudanças de fora, cópia e exportação. Sem Qt."""

import os
import shutil
import sqlite3
import subprocess
import sys

import pytest

from evr import pacote as pc
from evr.pacote import ErroPacote, Pacote


@pytest.fixture
def novo(tmp_path):
    abertos = []

    def criar(nome="Projeto.evr"):
        p = Pacote.criar(tmp_path / nome)
        abertos.append(p)
        return p

    yield criar
    for p in abertos:
        try:
            p.fechar()
        except sqlite3.ProgrammingError:
            pass


def test_criar_gravar_ler_e_reabrir(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", "olá".encode())
    p.gravar("Pesquisa/notas.md", b"# notas\n")
    p.gravar("roteiro.md", b"de novo")                    # substitui
    assert p.nomes() == ["Pesquisa/notas.md", "roteiro.md"]
    ident = p.identificador
    p.fechar()
    q = Pacote(tmp_path / "Projeto.evr")
    assert q.ler("roteiro.md") == b"de novo" and q.ler("nao-existe.md") is None and q.identificador == ident
    q.remover("Pesquisa/notas.md")
    assert q.nomes() == ["roteiro.md"]
    q.fechar()


def test_identificacao_e_ajustes_do_arquivo(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", b"x")
    caminho = p.caminho
    assert pc.eh_pacote(caminho) and caminho.read_bytes()[68:72] == b"EVR1"
    con = sqlite3.connect(caminho)
    assert con.execute("PRAGMA application_id").fetchone()[0] == pc.APPLICATION_ID
    assert con.execute("PRAGMA user_version").fetchone()[0] == pc.VERSAO
    assert con.execute("PRAGMA auto_vacuum").fetchone()[0] == 2           # incremental
    assert con.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert con.execute("SELECT mode, sz FROM sqlar").fetchone() == (0o100644, 1)
    con.close()
    assert sorted(x.name for x in tmp_path.iterdir()) == ["Projeto.evr"]   # nada de -wal, -shm ou -journal


def test_criar_nunca_substitui(tmp_path):
    existente = tmp_path / "Projeto.evr"
    existente.write_text("de alguém", encoding="utf-8")
    with pytest.raises(ErroPacote, match="Já existe"):
        Pacote.criar(existente)
    assert existente.read_text(encoding="utf-8") == "de alguém"


NO_WINDOWS = pytest.mark.skipif(sys.platform == "win32", reason="o Windows não permite (o erro é tratado)")


@pytest.mark.parametrize("nome", [pytest.param("Projeto #1?.evr", marks=NO_WINDOWS),   # ? é proibido no Windows
                                  "100% ação & reação.evr", "com espaço.evr", "Projeto #1.evr"])
def test_caminhos_com_caracteres_especiais(tmp_path, nome):
    p = Pacote.criar(tmp_path / nome)
    p.gravar("roteiro.md", b"x")
    p.fechar()
    assert Pacote(tmp_path / nome).ler("roteiro.md") == b"x"


@pytest.mark.parametrize("conteudo, motivo", [
    (b"texto qualquer", "não é um projeto"),
    (None, "não existe"),
])
def test_arquivo_que_nao_e_pacote_e_recusado(tmp_path, conteudo, motivo):
    caminho = tmp_path / "x.evr"
    if conteudo is not None:
        caminho.write_bytes(conteudo)
    with pytest.raises(ErroPacote, match=motivo):
        Pacote(caminho)


def test_sqlite_de_outro_programa_e_recusado(tmp_path):
    caminho = tmp_path / "outro.evr"
    con = sqlite3.connect(caminho)
    con.execute("CREATE TABLE t(x)")
    con.commit()
    con.close()
    assert not pc.eh_pacote(caminho)
    with pytest.raises(ErroPacote, match="não é um projeto"):
        Pacote(caminho)


def test_outra_versao_e_recusada(novo, tmp_path):
    p = novo()
    p.fechar()
    con = sqlite3.connect(tmp_path / "Projeto.evr")
    con.execute(f"PRAGMA user_version={pc.VERSAO + 1}")
    con.close()
    with pytest.raises(ErroPacote, match="outra versão"):
        Pacote(tmp_path / "Projeto.evr")


def test_pacote_danificado_e_recusado_sem_mudar(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", b"x" * 20_000)
    p.fechar()
    caminho = tmp_path / "Projeto.evr"
    dados = bytearray(caminho.read_bytes())
    dados[5000:9000] = b"\xff" * 4000                      # páginas estragadas, cabeçalho intacto
    caminho.write_bytes(bytes(dados))
    with pytest.raises(ErroPacote):
        Pacote(caminho)
    assert caminho.read_bytes() == bytes(dados)


@pytest.mark.parametrize("nome", ["", "/abs.md", "a//b.md", "../fora.md", "a/../b.md", "./a.md", "a:b.md",
                                  "con.txt", "Pasta/aux", "fim.", "fim ", "a\\b.md", "x\x00.md"])
def test_nomes_que_nao_valem_em_todos_os_sistemas(nome):
    with pytest.raises(ErroPacote):
        pc.nome_interno(nome)


def test_nomes_validos_ficam_como_sao():
    assert pc.nome_interno("Pesquisa/Ação 1.md") == "Pesquisa/Ação 1.md"
    assert pc.nome_interno("Ação.md") == "Ação.md"            # forma NFC, como no resto do EVR


def test_nomes_que_so_mudam_nas_maiusculas_colidem(novo):
    p = novo()
    p.gravar("Notas.md", b"a")
    with pytest.raises(ErroPacote, match="maiúsculas"):
        p.gravar("notas.md", b"b")
    assert p.nomes() == ["Notas.md"] and p.ler("Notas.md") == b"a"


def test_arquivo_comprimido_por_outro_programa_nao_e_lido_pela_metade(novo):
    p = novo()
    p._con.execute("INSERT INTO sqlar VALUES ('z.md', 33188, 0, 1000, x'789c')")
    with pytest.raises(ErroPacote, match="comprimido"):
        p.ler("z.md")


def test_mudanca_de_outro_programa_e_detectada(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", b"meu")
    assert not p.mudou_por_fora()
    outro = sqlite3.connect(tmp_path / "Projeto.evr")
    outro.execute("UPDATE sqlar SET data = x'00', sz = 1")
    outro.commit()
    outro.close()
    assert p.mudou_por_fora() and not p.trocado()
    p.gravar("roteiro.md", b"por cima")                    # gravar depois de confirmar volta a ser conhecido
    assert not p.mudou_por_fora()


# No Windows, um arquivo aberto (o SQLite o mantém aberto) não pode ser movido nem apagado: não há o que detectar.
@pytest.mark.parametrize("como", [pytest.param("mover", marks=NO_WINDOWS), pytest.param("apagar", marks=NO_WINDOWS),
                                  "trocar"])
def test_arquivo_movido_apagado_ou_trocado_e_detectado(novo, tmp_path, como):
    p = novo()
    caminho = p.caminho
    if como == "mover":
        caminho.rename(tmp_path / "outro lugar.evr")
    elif como == "apagar":
        caminho.unlink()
    else:
        outro = Pacote.criar(tmp_path / "novo.evr")
        outro.fechar()
        os.replace(tmp_path / "novo.evr", caminho)
    assert p.mudou_por_fora() and p.trocado()


def test_copiar_para(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", b"x")
    p.copiar_para(tmp_path / "copia.evr")
    q = Pacote(tmp_path / "copia.evr")
    assert q.ler("roteiro.md") == b"x" and q.identificador == p.identificador
    q.fechar()
    with pytest.raises(ErroPacote, match="Já existe"):
        p.copiar_para(tmp_path / "copia.evr")
    assert sorted(x.name for x in tmp_path.iterdir()) == ["Projeto.evr", "copia.evr"]


def test_exportar_pasta(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", b"r")
    p.gravar("Pesquisa/Fontes/lista.md", b"l")
    destino = tmp_path / "Exportado"
    p.exportar_pasta(destino)
    assert (destino / "roteiro.md").read_bytes() == b"r"
    assert (destino / "Pesquisa" / "Fontes" / "lista.md").read_bytes() == b"l"
    vazia = tmp_path / "vazia"
    vazia.mkdir()
    p.exportar_pasta(vazia)
    assert (vazia / "roteiro.md").exists()
    with pytest.raises(ErroPacote, match="conteúdo"):
        p.exportar_pasta(destino)
    with pytest.raises(ErroPacote, match="não existe"):
        p.exportar_pasta(tmp_path / "nao" / "existe")
    assert sorted(x.name for x in tmp_path.iterdir()) == ["Exportado", "Projeto.evr", "vazia"]


def test_recuperar_espaco(novo):
    p = novo()
    p.gravar("grande.bin", os.urandom(2_000_000))
    p.remover("grande.bin")
    assert p.espaco_livre() > 1_000_000
    tamanho = p.caminho.stat().st_size
    p.recuperar_espaco()
    assert p.espaco_livre() == 0 and p.caminho.stat().st_size < tamanho - 1_000_000
    assert p.verificar() == "ok" and not p.mudou_por_fora()


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="sem a ferramenta sqlite3")
def test_ferramenta_sqlite3_extrai_sem_o_evr(novo, tmp_path):
    p = novo()
    p.gravar("roteiro.md", "olá".encode())
    p.gravar("Pesquisa/notas.md", b"# n\n")
    p.fechar()
    saida = tmp_path / "extraido"
    saida.mkdir()
    subprocess.run(["sqlite3", str(tmp_path / "Projeto.evr"), "-Ax"], cwd=saida, check=True, capture_output=True)
    assert (saida / "roteiro.md").read_text(encoding="utf-8") == "olá"
    assert (saida / "Pesquisa" / "notas.md").read_bytes() == b"# n\n"


def test_pasta_que_fica_vazia_continua_existindo(tmp_path):
    p = Pacote.criar(tmp_path / "p.evr")
    p.gravar("A/B/x.md", b"x")
    p.gravar("A/y.md", b"y")
    p.renomear("A/B/x.md", "x.md")                    # B ficou vazia: continua
    p.remover("A/y.md")                               # A só tem B
    assert p.pastas() == ["A/B"] and p.existe("A")
    p.remover("A/B")                                  # A ficou vazia: continua
    assert p.pastas() == ["A"]
    assert p.criar_pasta("a/c") == "A/c" and p.pastas() == ["A", "A/c"]
    p.fechar()
