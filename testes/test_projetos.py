"""Projetos: arquivos .evr, travas, cópias de segurança, mudanças externas, importar e exportar. Sem janela."""

import json
import os
import sqlite3
import sys

import pytest

pytest.importorskip("PySide6")

from evr import arquivo  # noqa: E402
from evr import projetos as pr  # noqa: E402
from evr.documento import Card, Estado  # noqa: E402
from evr.pacote import ROTEIRO, Pacote  # noqa: E402
from evr.projetos import Biblioteca, ErroProjeto, MudancaExterna, ProjetoEmUso, ler_roteiro  # noqa: E402

ESTADO = Estado("texto", (Card("e1", "card"),))


class Relogio:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def bib(tmp_path):
    return Biblioteca(tmp_path / "app", agora=Relogio())


def escrever_de_fora(caminho, estado):
    """Outro programa grava no pacote (por exemplo, a ferramenta sqlite3)."""
    con = sqlite3.connect(caminho)
    dados = arquivo.serializar(estado).encode("utf-8")
    con.execute("UPDATE sqlar SET data = ?, sz = ? WHERE name = ?", (dados, len(dados), ROTEIRO))
    con.commit()
    con.close()


@pytest.mark.parametrize("nome, esperado", [
    ("Projeto", "Projeto"), ("  a/b\\\\c:d*e?f\"g<h>i|j  ", "abcdefghij"), ("fim. . ", "fim"), ("", pr.NOME_PADRAO),
    ("...", pr.NOME_PADRAO), ("CON", "_CON"), ("com1.txt", "_com1.txt"), ("x\x00\x1fy", "xy"),
    ("é", "é"), ("a" * 300, "a" * 100), ("Ação e reação", "Ação e reação")])
def test_nome_valido_nos_tres_sistemas(nome, esperado):
    assert pr.nome_de_arquivo(nome) == esperado


def test_criar_um_arquivo_por_projeto_sem_substituir(bib):
    a = bib.criar("Projeto")
    a.fechar()
    b = bib.criar("Projeto")
    assert (a.caminho.name, b.caminho.name) == ("Projeto.evr", "Projeto 2.evr")
    assert a.caminho.parent == bib.pasta_projetos and b.interno and b.nome == "Projeto 2" and b.estado == Estado()
    assert ler_roteiro(a.caminho) == Estado() and a.identificador != b.identificador
    assert bib.recentes() == [b.caminho, a.caminho] and bib.ultimo() == b.caminho
    b.fechar()


def test_gravar_e_reabrir(bib):
    p = bib.criar("Projeto")
    p.gravar(ESTADO)
    p.fechar()
    assert bib.abrir(p.caminho).estado == ESTADO


def test_projeto_aberto_nao_abre_de_novo(bib):
    p = bib.criar("Projeto")
    with pytest.raises(ProjetoEmUso):
        bib.abrir(p.caminho)
    p.fechar()
    bib.abrir(p.caminho).fechar()


def test_abrir_uma_pasta_sugere_importar(bib, tmp_path):
    with pytest.raises(ErroProjeto, match="Importar pasta"):
        bib.abrir(tmp_path)


@pytest.mark.parametrize("conteudo", [None, b"# outro programa\n"])
def test_arquivo_que_nao_e_projeto_nao_abre_e_libera_a_trava(bib, tmp_path, conteudo):
    caminho = tmp_path / "qualquer.evr"
    if conteudo is not None:
        caminho.write_bytes(conteudo)
    for _ in range(2):                                    # na segunda vez, a trava já foi liberada
        with pytest.raises(ErroProjeto):
            bib.abrir(caminho)
    assert (caminho.read_bytes() if caminho.exists() else None) == conteudo


def test_pacote_sem_roteiro_ou_com_roteiro_invalido_nao_abre(bib, tmp_path):
    sem = Pacote.criar(tmp_path / "sem.evr")
    sem.fechar()
    with pytest.raises(ErroProjeto, match="não tem roteiro"):
        bib.abrir(tmp_path / "sem.evr")
    ruim = Pacote.criar(tmp_path / "ruim.evr")
    ruim.gravar(ROTEIRO, b"nao e roteiro")
    ruim.fechar()
    with pytest.raises(ErroProjeto):
        bib.abrir(tmp_path / "ruim.evr")
    with pytest.raises(ErroProjeto):                      # a trava foi liberada: de novo, o mesmo erro
        bib.abrir(tmp_path / "ruim.evr")


def test_mudanca_de_outro_programa_nunca_e_sobrescrita(bib):
    p = bib.criar("Projeto")
    escrever_de_fora(p.caminho, Estado("de outro programa"))
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    assert ler_roteiro(p.caminho) == Estado("de outro programa")
    p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert ler_roteiro(p.caminho) == ESTADO
    assert ler_roteiro(bib.copias(p.caminho)[-1]) == Estado("de outro programa")   # a versão de fora virou cópia
    p.gravar(Estado("depois"))                            # volta a gravar normalmente
    p.fechar()


# No Windows, um .evr aberto (o SQLite o mantém aberto) não pode ser apagado, trocado nem movido por outro programa.
ABERTO_NO_WINDOWS = pytest.mark.skipif(sys.platform == "win32", reason="o Windows não deixa mexer num arquivo aberto")


@ABERTO_NO_WINDOWS
def test_arquivo_apagado_e_recriado_so_com_confirmacao(bib):
    p = bib.criar("Projeto")
    identificador = p.identificador
    p.caminho.unlink()
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    assert not p.caminho.exists()
    p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert ler_roteiro(p.caminho) == ESTADO and p.identificador == identificador
    p.gravar(Estado("depois"))
    p.fechar()
    assert ler_roteiro(p.caminho) == Estado("depois")


@ABERTO_NO_WINDOWS
def test_arquivo_trocado_por_outro_que_nao_e_do_evr_nunca_e_sobrescrito(bib):
    p = bib.criar("Projeto")
    p.caminho.unlink()
    p.caminho.write_text("de alguém", encoding="utf-8")
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    with pytest.raises(ErroProjeto, match="não é do EVR"):
        p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert p.caminho.read_text(encoding="utf-8") == "de alguém"
    p.fechar()


@ABERTO_NO_WINDOWS
def test_projeto_movido_por_fora_enquanto_aberto(bib, tmp_path):
    p = bib.criar("Projeto")
    movido = tmp_path / "movido.evr"
    os.rename(p.caminho, movido)
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    assert ler_roteiro(movido) == Estado()                 # o arquivo levado para outro lugar ficou intacto
    p.fechar()


def test_copias_de_seguranca_espacadas_e_limitadas(bib):
    relogio = bib._agora
    p = bib.criar("Projeto")
    p.gravar(Estado("1"))
    p.gravar(Estado("2"))                                 # menos de 10 minutos: sem nova cópia
    assert [ler_roteiro(c) for c in bib.copias(p.caminho)] == [Estado()]
    for i in range(pr.MAX_COPIAS + 5):
        relogio.t += pr.INTERVALO_COPIAS + 1
        p.gravar(Estado(f"v{i}"))
    copias = bib.copias(p.caminho)
    assert len(copias) == pr.MAX_COPIAS
    assert ler_roteiro(copias[-1]) == Estado(f"v{pr.MAX_COPIAS + 3}")
    p.fechar()


def test_gravar_o_mesmo_conteudo_nao_cria_copia(bib):
    p = bib.criar("Projeto")
    bib._agora.t += pr.INTERVALO_COPIAS + 1
    p.gravar(Estado())
    assert bib.copias(p.caminho) == []
    p.fechar()


def test_salvar_como_move_da_pasta_do_evr_e_leva_as_copias(bib, tmp_path):
    p = bib.criar("Projeto")
    p.gravar(Estado("antes"))                             # cria uma cópia de segurança
    antigo, identificador = p.caminho, p.identificador
    destino = tmp_path / "Documentos" / "Roteiro"         # sem extensão: o EVR acrescenta
    destino.parent.mkdir()
    p.mudar_para(destino, ESTADO)
    final = destino.with_name("Roteiro.evr").resolve()
    assert p.caminho == final and not p.interno and p.nome == "Roteiro" and p.identificador == identificador
    assert ler_roteiro(final) == ESTADO and not antigo.exists()
    assert bib.copias(final) and bib.recentes() == [final]
    with pytest.raises(ProjetoEmUso):                     # a trava foi junto
        bib.abrir(final)
    p.gravar(Estado("depois"))
    assert ler_roteiro(final) == Estado("depois")
    p.fechar()


def test_salvar_como_fora_da_pasta_do_evr_e_uma_copia(bib, tmp_path):
    p = bib.criar("Projeto")
    p.mudar_para(tmp_path / "Primeiro.evr", Estado("um"))
    primeiro, identificador = p.caminho, p.identificador
    p.mudar_para(tmp_path / "Segundo.evr", Estado("dois"))
    assert ler_roteiro(primeiro) == Estado("um") and ler_roteiro(p.caminho) == Estado("dois")
    assert p.identificador != identificador               # cópias de segurança separadas
    p.fechar()


def test_salvar_como_leva_os_outros_arquivos_do_projeto(bib, tmp_path):
    p = bib.criar("Projeto")
    p._pacote.gravar("Pesquisa/notas.md", b"n")
    p.mudar_para(tmp_path / "Novo.evr", ESTADO)
    p.fechar()
    novo = Pacote(tmp_path / "Novo.evr", somente_leitura=True)
    assert novo.ler("Pesquisa/notas.md") == b"n"
    novo.fechar()


def test_salvar_como_depois_de_mudanca_externa_nao_apaga_o_original(bib, tmp_path):
    p = bib.criar("Projeto")
    escrever_de_fora(p.caminho, Estado("de fora"))
    antigo = p.caminho
    p.mudar_para(tmp_path / "Meu.evr", Estado("meu"))
    assert ler_roteiro(antigo) == Estado("de fora") and ler_roteiro(p.caminho) == Estado("meu")
    p.fechar()


@pytest.mark.parametrize("ocupado", ["arquivo", "sem pasta acima"])
def test_salvar_como_nunca_substitui_nada(bib, tmp_path, ocupado):
    destino = tmp_path / "ocupado.evr"
    if ocupado == "arquivo":
        destino.write_text("de alguém", encoding="utf-8")
    else:
        destino = tmp_path / "nao-existe" / "projeto.evr"
    p = bib.criar("Projeto")
    antigo = p.caminho
    with pytest.raises(ErroProjeto):
        p.mudar_para(destino, ESTADO)
    if ocupado == "arquivo":
        assert destino.read_text(encoding="utf-8") == "de alguém"
    else:
        assert not destino.parent.exists()
    assert p.caminho == antigo and antigo.exists()
    p.gravar(ESTADO)                                      # continua funcionando no lugar antigo
    p.fechar()


def test_projeto_levado_para_outro_lugar_abre_e_grava_onde_esta(bib, tmp_path):
    """Como copiar para outro computador ou sistema: nada no arquivo aponta para o lugar antigo."""
    p = bib.criar("Viajante")
    p.gravar(ESTADO)
    p.fechar()
    outro_computador = tmp_path / "outro" / "Viajante.evr"
    outro_computador.parent.mkdir()
    os.replace(p.caminho, outro_computador)
    outra_bib = Biblioteca(tmp_path / "outro-app")
    q = outra_bib.abrir(outro_computador)
    assert q.estado == ESTADO and outra_bib.ultimo() == outro_computador.resolve()
    q.gravar(Estado("lá"))
    q.fechar()
    assert ler_roteiro(outro_computador) == Estado("lá")
    assert str(tmp_path / "app").encode() not in outro_computador.read_bytes()


def test_importar_pasta(bib, tmp_path):
    pasta = tmp_path / "Antigo"
    (pasta / "Pesquisa").mkdir(parents=True)
    (pasta / ROTEIRO).write_text(arquivo.serializar(ESTADO), encoding="utf-8")
    (pasta / "Pesquisa" / "notas.md").write_bytes(b"n")
    (pasta / ".DS_Store").write_bytes(b"lixo")
    p = bib.importar_pasta(pasta)
    assert p.nome == "Antigo" and p.interno and p.estado == ESTADO
    assert p._pacote.nomes() == ["Pesquisa/notas.md", ROTEIRO]
    assert (pasta / ROTEIRO).exists()                     # a pasta fica como estava
    p.fechar()


def test_importar_pasta_sem_roteiro_comeca_vazio(bib, tmp_path):
    pasta = tmp_path / "Pesquisas"
    pasta.mkdir()
    (pasta / "a.md").write_bytes(b"a")
    p = bib.importar_pasta(pasta)
    assert p.estado == Estado() and p._pacote.ler("a.md") == b"a"
    p.fechar()


@pytest.mark.parametrize("problema", ["roteiro inválido", pytest.param("nome inválido", marks=pytest.mark.skipif(
    sys.platform == "win32", reason="o próprio Windows não cria a pasta 'fim.'"))])
def test_importar_pasta_com_problema_nao_cria_nada(bib, tmp_path, problema):
    pasta = tmp_path / "Ruim"
    pasta.mkdir()
    if problema == "roteiro inválido":
        (pasta / ROTEIRO).write_text("não é do EVR", encoding="utf-8")
    else:
        (pasta / "fim.").mkdir()                           # Linux aceita; Windows não
        (pasta / "fim." / "x.md").write_bytes(b"x")
    with pytest.raises(ErroProjeto, match="Nada foi importado|Renomeie"):
        bib.importar_pasta(pasta)
    assert list(bib.pasta_projetos.iterdir()) == []


def test_exportar_pasta(bib, tmp_path):
    p = bib.criar("Projeto")
    p.gravar(ESTADO)
    p._pacote.gravar("Pesquisa/notas.md", b"n")
    destino = tmp_path / "Exportado"
    p.exportar_pasta(destino)
    assert arquivo.abrir(destino / ROTEIRO) == ESTADO and (destino / "Pesquisa" / "notas.md").read_bytes() == b"n"
    with pytest.raises(ErroProjeto):
        p.exportar_pasta(destino)
    p.fechar()


def test_exportar_e_importar_voltam_iguais(bib, tmp_path):
    p = bib.criar("Ida")
    p.gravar(ESTADO)
    p._pacote.gravar("Pesquisa/notas.md", b"n")
    p.exportar_pasta(tmp_path / "Volta")
    p.fechar()
    q = bib.importar_pasta(tmp_path / "Volta")
    assert q.estado == ESTADO and q._pacote.ler("Pesquisa/notas.md") == b"n"
    q.fechar()


def test_fechar_recupera_espaco_grande(bib, monkeypatch):
    monkeypatch.setattr(pr, "ESPACO_A_RECUPERAR", 100_000)
    p = bib.criar("Projeto")
    p._pacote.gravar("grande.bin", os.urandom(1_000_000))
    p._pacote.remover("grande.bin")
    p.fechar()
    q = Pacote(p.caminho, somente_leitura=True)
    assert q.espaco_livre() == 0
    q.fechar()


def test_listar_projetos_do_evr_e_recentes_de_fora(bib, tmp_path):
    a = bib.criar("A")
    a.fechar()
    bib._agora.t += 1
    fora = bib.criar("Fora")
    fora.mudar_para(tmp_path / "Externo.evr", ESTADO)
    fora.fechar()
    (bib.pasta_projetos / "sem projeto.evr").write_text("x", encoding="utf-8")   # não é projeto: não aparece
    (bib.pasta_projetos / "pasta antiga").mkdir()
    itens = bib.listar()
    assert {(i.nome, i.interno) for i in itens} == {("A", True), ("Externo", False)}
    assert all(i.modificado > 0 for i in itens)


def test_recentes_ignoram_apagados_e_lista_corrompida(bib):
    a = bib.criar("A")
    b = bib.criar("B")
    b.fechar()
    b.caminho.unlink()
    assert bib.recentes() == [a.caminho]
    (bib.base / "recentes.json").write_text("{", encoding="utf-8")
    assert bib.recentes() == [] and bib.ultimo() is None
    assert [i.nome for i in bib.listar()] == ["A"]        # a lista de projetos não depende dos recentes
    a.fechar()


def test_recentes_lembram_o_lugar(bib, tmp_path):
    p = bib.criar("P")
    p.mudar_para(tmp_path / "Aqui.evr", ESTADO)
    p.fechar()
    dados = json.loads((bib.base / "recentes.json").read_text(encoding="utf-8"))
    assert dados["recentes"] == [str((tmp_path / "Aqui.evr").resolve())]


def test_recentes_limitados(bib):
    for i in range(pr.MAX_RECENTES + 3):
        bib.criar(f"P{i}").fechar()
    assert len(bib.recentes()) == pr.MAX_RECENTES and bib.ultimo().stem == f"P{pr.MAX_RECENTES + 2}"


@pytest.fixture
def lixeira(monkeypatch, tmp_path):
    """A lixeira do sistema trocada por uma pasta do teste: os testes nunca mexem na lixeira de verdade."""
    destino = tmp_path / "lixeira"
    destino.mkdir()

    class QFileFalso:
        recusar = False

        @classmethod
        def moveToTrash(cls, caminho):
            if cls.recusar:
                return False
            pr.Path(caminho).rename(destino / pr.Path(caminho).name)
            return True

    monkeypatch.setattr(pr, "QFile", QFileFalso)
    return destino


def test_lixeira_leva_o_arquivo_e_guarda_as_copias(bib, lixeira):
    p = bib.criar("Ir")
    p.gravar(ESTADO)                                      # cria uma cópia de segurança do roteiro vazio
    p.fechar()
    copias = bib.copias(p.caminho)
    bib.apagar(p.caminho)
    assert not p.caminho.exists() and (lixeira / "Ir.evr").exists()
    assert p.caminho not in bib.recentes() and bib.listar() == []
    assert copias and all(c.exists() for c in copias)      # se voltar da lixeira, as cópias continuam valendo
    assert bib.copias(lixeira / "Ir.evr") == copias


def test_lixeira_recusada_nao_apaga_nada(bib, lixeira):
    p = bib.criar("Fica")
    p.fechar()
    pr.QFile.recusar = True
    with pytest.raises(ErroProjeto, match="lixeira"):
        bib.apagar(p.caminho)
    assert p.caminho.exists() and p.caminho in bib.recentes()


def test_apagar_de_vez_leva_as_copias(bib):
    p = bib.criar("Sai")
    p.gravar(ESTADO)
    p.fechar()
    copias = bib.copias(p.caminho)
    assert copias
    bib.apagar(p.caminho, permanente=True)
    assert not p.caminho.exists() and not any(c.exists() for c in copias) and bib.listar() == []


def test_projeto_aberto_ou_arquivo_qualquer_nao_sao_apagados(bib, tmp_path, lixeira):
    p = bib.criar("Aberto")
    with pytest.raises(ProjetoEmUso):
        bib.apagar(p.caminho, permanente=True)
    with pytest.raises(ProjetoEmUso):
        bib.renomear(p.caminho, "Outro")
    assert p.caminho.exists()
    qualquer = tmp_path / "qualquer.evr"
    qualquer.write_text("x", encoding="utf-8")
    with pytest.raises(ErroProjeto, match="não é um projeto"):
        bib.apagar(qualquer)
    assert qualquer.exists()
    p.fechar()


def test_renomear_mantem_copias_e_posicao_nos_recentes(bib):
    a = bib.criar("A")
    a.gravar(ESTADO)
    a.fechar()
    b = bib.criar("B")
    b.fechar()
    assert bib.recentes() == [b.caminho, a.caminho]
    nova = bib.renomear(a.caminho, "A: nova/versão")
    assert nova.name == "A novaversão.evr" and pr.eh_projeto(nova) and not a.caminho.exists()
    assert bib.recentes() == [b.caminho, nova] and bib.copias(nova)
    with pytest.raises(ErroProjeto, match="Já existe"):
        bib.renomear(nova, "B")
    assert bib.renomear(nova, "A novaversão") == nova


def test_resumo_e_criacao(bib):
    p = bib.criar("R")
    p.gravar(Estado("um  dois\ntrês", (Card("e1", "x"),)))
    p.fechar()
    assert pr.resumir(p.caminho) == pr.Resumo(3, 1, 0)
    escrever_de_fora(p.caminho, Estado())
    con = sqlite3.connect(p.caminho)
    con.execute("UPDATE sqlar SET data = x'ff', sz = 1")
    con.commit()
    con.close()
    assert pr.resumir(p.caminho) is None
    item = bib.listar()[0]
    assert item.criado is None or item.criado > 0
