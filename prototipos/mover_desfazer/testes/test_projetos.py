"""Projetos: pasta oculta, travas, cópias de segurança e mudanças externas. Sem janela."""

import pytest

pytest.importorskip("PySide6")

import arquivo  # noqa: E402
import projetos as pr  # noqa: E402
from documento import Card, Estado  # noqa: E402
from projetos import Biblioteca, ErroProjeto, MudancaExterna, ProjetoEmUso  # noqa: E402

ESTADO = Estado("texto", (Card("e1", "card"),))


class Relogio:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def bib(tmp_path):
    return Biblioteca(tmp_path / "app", agora=Relogio())


@pytest.mark.parametrize("nome, esperado", [
    ("Projeto", "Projeto"), ("  a/b\\\\c:d*e?f\"g<h>i|j  ", "abcdefghij"), ("fim. . ", "fim"), ("", pr.NOME_PADRAO),
    ("...", pr.NOME_PADRAO), ("CON", "_CON"), ("com1.txt", "_com1.txt"), ("x\x00\x1fy", "xy"),
    ("é", "é"), ("a" * 300, "a" * 100), ("Ação e reação", "Ação e reação")])
def test_nome_de_arquivo_valido_nos_tres_sistemas(nome, esperado):
    assert pr.nome_de_arquivo(nome) == esperado


def test_criar_na_pasta_oculta_sem_substituir(bib):
    a = bib.criar("Projeto")
    a.fechar()
    b = bib.criar("Projeto")
    assert (a.caminho.name, b.caminho.name) == ("Projeto.md", "Projeto 2.md")
    assert b.interno and b.nome == "Projeto 2" and b.estado == Estado()
    assert arquivo.abrir(a.caminho) == Estado()
    assert bib.recentes() == [b.caminho, a.caminho] and bib.ultimo() == b.caminho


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


def test_arquivo_invalido_nao_abre_e_libera_a_trava(bib, tmp_path):
    ruim = tmp_path / "ruim.md"
    ruim.write_text("# outro programa\n", encoding="utf-8")
    for _ in range(2):                                    # na segunda vez, a trava já foi liberada
        with pytest.raises(ErroProjeto):
            bib.abrir(ruim)
    assert ruim.read_text(encoding="utf-8") == "# outro programa\n"
    with pytest.raises(ErroProjeto):
        bib.abrir(tmp_path / "nao-existe.md")


@pytest.mark.parametrize("mudar", ["editar", "apagar"])
def test_mudanca_externa_nunca_e_sobrescrita(bib, mudar):
    p = bib.criar("Projeto")
    if mudar == "editar":
        p.caminho.write_text(arquivo.serializar(Estado("de outro programa")), encoding="utf-8")
    else:
        p.caminho.unlink()
    antes = p.caminho.read_bytes() if p.caminho.exists() else None
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    assert (p.caminho.read_bytes() if p.caminho.exists() else None) == antes
    p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert arquivo.abrir(p.caminho) == ESTADO
    p.gravar(Estado("depois"))                            # volta a gravar normalmente


def test_copias_de_seguranca_espacadas_e_limitadas(bib):
    relogio = bib._agora
    p = bib.criar("Projeto")
    p.gravar(Estado("1"))
    p.gravar(Estado("2"))                                 # menos de 10 minutos: sem nova cópia
    assert [arquivo.abrir(c) for c in bib.copias(p.caminho)] == [Estado()]
    for i in range(pr.MAX_COPIAS + 5):
        relogio.t += pr.INTERVALO_COPIAS + 1
        p.gravar(Estado(f"v{i}"))
    copias = bib.copias(p.caminho)
    assert len(copias) == pr.MAX_COPIAS
    assert arquivo.abrir(copias[-1]) == Estado(f"v{pr.MAX_COPIAS + 3}")


def test_gravar_o_mesmo_conteudo_nao_cria_copia(bib):
    p = bib.criar("Projeto")
    bib._agora.t += pr.INTERVALO_COPIAS + 1
    p.gravar(Estado())
    assert bib.copias(p.caminho) == []


def test_salvar_como_tira_da_pasta_oculta_sem_apagar(bib, tmp_path):
    p = bib.criar("Projeto")
    antigo = p.caminho
    destino = tmp_path / "Documentos" / "Roteiro.md"
    destino.parent.mkdir()
    p.mudar_para(destino, ESTADO)
    assert p.caminho == destino.resolve() and not p.interno and p.nome == "Roteiro"
    assert arquivo.abrir(destino) == ESTADO and not antigo.exists()
    assert [arquivo.abrir(c) for c in bib.copias(antigo)] == [Estado()]     # o antigo virou cópia
    assert bib.recentes() == [destino.resolve()]
    with pytest.raises(ProjetoEmUso):                     # a trava foi junto
        bib.abrir(destino)
    p.gravar(Estado("depois"))
    assert arquivo.abrir(destino) == Estado("depois")


def test_salvar_como_por_cima_guarda_copia_do_destino(bib, tmp_path):
    destino = tmp_path / "existente.md"
    arquivo.salvar(destino, Estado("anterior"))
    p = bib.criar("Projeto")
    p.mudar_para(destino, ESTADO)
    assert [arquivo.abrir(c) for c in bib.copias(destino)] == [Estado("anterior")]


def test_salvar_como_recusado_mantem_tudo(bib, tmp_path):
    estranho = tmp_path / "estranho.md"
    estranho.write_text("não é do EVR", encoding="utf-8")
    p = bib.criar("Projeto")
    antigo = p.caminho
    with pytest.raises(ErroProjeto):
        p.mudar_para(estranho, ESTADO)
    assert estranho.read_text(encoding="utf-8") == "não é do EVR"
    assert p.caminho == antigo and antigo.exists()
    p.gravar(ESTADO)                                      # continua funcionando no arquivo antigo
    with pytest.raises(ErroProjeto):                      # a trava do destino recusado foi liberada
        bib.abrir(estranho)


def test_recentes_ignoram_apagados_e_lista_corrompida(bib):
    a = bib.criar("A")
    b = bib.criar("B")
    b.fechar()
    b.caminho.unlink()
    assert bib.recentes() == [a.caminho]
    (bib.base / "recentes.json").write_text("{", encoding="utf-8")
    assert bib.recentes() == [] and bib.ultimo() is None


def test_recentes_limitados(bib):
    for i in range(pr.MAX_RECENTES + 3):
        bib.criar(f"P{i}").fechar()
    assert len(bib.recentes()) == pr.MAX_RECENTES and bib.ultimo().stem == f"P{pr.MAX_RECENTES + 2}"
