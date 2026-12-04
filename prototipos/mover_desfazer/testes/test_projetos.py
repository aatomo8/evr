"""Projetos: pastas, travas, cópias de segurança, mudanças externas e migração. Sem janela."""

import json

import pytest

pytest.importorskip("PySide6")

import arquivo  # noqa: E402
import projetos as pr  # noqa: E402
from documento import Card, Estado  # noqa: E402
from projetos import ARQUIVO_ROTEIRO, Biblioteca, ErroProjeto, MudancaExterna, ProjetoEmUso  # noqa: E402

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
def test_nome_valido_nos_tres_sistemas(nome, esperado):
    assert pr.nome_de_arquivo(nome) == esperado


def test_criar_uma_pasta_por_projeto_sem_substituir(bib):
    a = bib.criar("Projeto")
    a.fechar()
    b = bib.criar("Projeto")
    assert (a.pasta.name, b.pasta.name) == ("Projeto", "Projeto 2")
    assert a.arquivo == a.pasta / ARQUIVO_ROTEIRO and a.pasta.parent == bib.pasta_projetos
    assert b.interno and b.nome == "Projeto 2" and b.estado == Estado()
    assert arquivo.abrir(a.arquivo) == Estado()
    assert bib.recentes() == [b.pasta, a.pasta] and bib.ultimo() == b.pasta


def test_gravar_e_reabrir(bib):
    p = bib.criar("Projeto")
    p.gravar(ESTADO)
    p.fechar()
    assert bib.abrir(p.pasta).estado == ESTADO


def test_abrir_pelo_roteiro_abre_a_pasta(bib):
    p = bib.criar("Projeto")
    p.fechar()
    assert bib.abrir(p.arquivo).pasta == p.pasta


def test_projeto_aberto_nao_abre_de_novo(bib):
    p = bib.criar("Projeto")
    with pytest.raises(ProjetoEmUso):
        bib.abrir(p.pasta)
    p.fechar()
    bib.abrir(p.pasta).fechar()


@pytest.mark.parametrize("conteudo", [None, "# outro programa\n"])
def test_pasta_que_nao_e_projeto_nao_abre_e_libera_a_trava(bib, tmp_path, conteudo):
    pasta = tmp_path / "qualquer"
    pasta.mkdir()
    if conteudo is not None:
        (pasta / ARQUIVO_ROTEIRO).write_text(conteudo, encoding="utf-8")
    for _ in range(2):                                    # na segunda vez, a trava já foi liberada
        with pytest.raises(ErroProjeto):
            bib.abrir(pasta)
    assert sorted(p.name for p in pasta.iterdir()) == ([] if conteudo is None else [ARQUIVO_ROTEIRO])
    with pytest.raises(ErroProjeto):
        bib.abrir(tmp_path / "nao-existe")


@pytest.mark.parametrize("mudar", ["editar", "apagar"])
def test_mudanca_externa_nunca_e_sobrescrita(bib, mudar):
    p = bib.criar("Projeto")
    if mudar == "editar":
        p.arquivo.write_text(arquivo.serializar(Estado("de outro programa")), encoding="utf-8")
    else:
        p.arquivo.unlink()
    antes = p.arquivo.read_bytes() if p.arquivo.exists() else None
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    assert (p.arquivo.read_bytes() if p.arquivo.exists() else None) == antes
    p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert arquivo.abrir(p.arquivo) == ESTADO
    p.gravar(Estado("depois"))                            # volta a gravar normalmente


def test_pasta_apagada_e_recriada_so_com_confirmacao(bib):
    p = bib.criar("Projeto")
    p.arquivo.unlink()
    p.pasta.rmdir()
    with pytest.raises(MudancaExterna):
        p.gravar(ESTADO)
    p.gravar(ESTADO, ignorar_mudanca_externa=True)
    assert arquivo.abrir(p.arquivo) == ESTADO


def test_copias_de_seguranca_espacadas_e_limitadas(bib):
    relogio = bib._agora
    p = bib.criar("Projeto")
    p.gravar(Estado("1"))
    p.gravar(Estado("2"))                                 # menos de 10 minutos: sem nova cópia
    assert [arquivo.abrir(c) for c in bib.copias(p.pasta)] == [Estado()]
    for i in range(pr.MAX_COPIAS + 5):
        relogio.t += pr.INTERVALO_COPIAS + 1
        p.gravar(Estado(f"v{i}"))
    copias = bib.copias(p.pasta)
    assert len(copias) == pr.MAX_COPIAS
    assert arquivo.abrir(copias[-1]) == Estado(f"v{pr.MAX_COPIAS + 3}")


def test_gravar_o_mesmo_conteudo_nao_cria_copia(bib):
    p = bib.criar("Projeto")
    bib._agora.t += pr.INTERVALO_COPIAS + 1
    p.gravar(Estado())
    assert bib.copias(p.pasta) == []


def test_salvar_como_cria_a_pasta_e_tira_da_pasta_do_evr_sem_apagar(bib, tmp_path):
    p = bib.criar("Projeto")
    antiga = p.pasta
    destino = tmp_path / "Documentos" / "Roteiro"
    destino.parent.mkdir()
    p.mudar_para(destino, ESTADO)
    assert p.pasta == destino.resolve() and not p.interno and p.nome == "Roteiro"
    assert [x.name for x in destino.iterdir()] == [ARQUIVO_ROTEIRO]
    assert arquivo.abrir(destino / ARQUIVO_ROTEIRO) == ESTADO
    assert not antiga.exists()                            # a pasta do EVR ficou vazia e foi removida
    assert [arquivo.abrir(c) for c in bib.copias(antiga)] == [Estado()]     # o roteiro antigo virou cópia
    assert bib.recentes() == [destino.resolve()]
    with pytest.raises(ProjetoEmUso):                     # a trava foi junto
        bib.abrir(destino)
    p.gravar(Estado("depois"))
    assert arquivo.abrir(destino / ARQUIVO_ROTEIRO) == Estado("depois")


def test_salvar_como_aceita_pasta_vazia(bib, tmp_path):
    destino = tmp_path / "vazia"
    destino.mkdir()
    p = bib.criar("Projeto")
    p.mudar_para(destino, ESTADO)
    assert arquivo.abrir(destino / ARQUIVO_ROTEIRO) == ESTADO


def test_salvar_como_mantem_outros_arquivos_da_pasta_antiga(bib, tmp_path):
    p = bib.criar("Projeto")
    (p.pasta / "anotacoes.txt").write_text("x", encoding="utf-8")
    antiga = p.pasta
    p.mudar_para(tmp_path / "Novo", ESTADO)
    assert [x.name for x in antiga.iterdir()] == ["anotacoes.txt"]


@pytest.mark.parametrize("ocupado", ["pasta com conteúdo", "arquivo", "sem pasta acima"])
def test_salvar_como_nunca_substitui_nada(bib, tmp_path, ocupado):
    destino = tmp_path / "ocupado"
    if ocupado == "pasta com conteúdo":
        destino.mkdir()
        (destino / "algo.txt").write_text("de alguém", encoding="utf-8")
    elif ocupado == "arquivo":
        destino.write_text("de alguém", encoding="utf-8")
    else:
        destino = tmp_path / "nao-existe" / "projeto"
    p = bib.criar("Projeto")
    antiga = p.pasta
    with pytest.raises(ErroProjeto):
        p.mudar_para(destino, ESTADO)
    if ocupado == "pasta com conteúdo":
        assert [x.name for x in destino.iterdir()] == ["algo.txt"]
    elif ocupado == "arquivo":
        assert destino.read_text(encoding="utf-8") == "de alguém"
    else:
        assert not destino.parent.exists()
    assert p.pasta == antiga and p.arquivo.exists()
    p.gravar(ESTADO)                                      # continua funcionando no lugar antigo


def test_listar_pastas_do_evr_e_recentes_de_fora(bib, tmp_path):
    a = bib.criar("A")
    a.fechar()
    bib._agora.t += 1
    fora = bib.criar("Fora")
    fora.mudar_para(tmp_path / "Externo", ESTADO)
    fora.fechar()
    (bib.pasta_projetos / "sem roteiro").mkdir()           # não é projeto: não aparece
    itens = bib.listar()
    assert {(i.nome, i.interno) for i in itens} == {("A", True), ("Externo", False)}
    assert all(i.modificado > 0 for i in itens)


def test_recentes_ignoram_apagados_e_lista_corrompida(bib):
    a = bib.criar("A")
    b = bib.criar("B")
    b.fechar()
    (b.arquivo).unlink()
    assert bib.recentes() == [a.pasta]
    (bib.base / "recentes.json").write_text("{", encoding="utf-8")
    assert bib.recentes() == [] and bib.ultimo() is None
    assert [i.nome for i in bib.listar()] == ["A"]        # a lista de projetos não depende dos recentes


def test_recentes_limitados(bib):
    for i in range(pr.MAX_RECENTES + 3):
        bib.criar(f"P{i}").fechar()
    assert len(bib.recentes()) == pr.MAX_RECENTES and bib.ultimo().name == f"P{pr.MAX_RECENTES + 2}"


# ====================================================================== migração da primeira versão

def test_arquivos_soltos_viram_pastas(tmp_path):
    base = tmp_path / "app"
    projetos = base / "projetos"
    projetos.mkdir(parents=True)
    arquivo.salvar(projetos / "Antigo.md", ESTADO)
    arquivo.salvar(projetos / "Outro.md", Estado("outro"))
    (projetos / "Outro").mkdir()                          # o nome já está em uso: vira "Outro 2"
    (base / "recentes.json").write_text(json.dumps({"versao": 1, "recentes": [
        str((projetos / "Outro.md").resolve()), str((projetos / "Antigo.md").resolve())]}), encoding="utf-8")
    copias = base / "copias" / pr._chave((projetos / "Antigo.md").resolve())
    copias.mkdir(parents=True)
    (copias / "1.md").write_text(arquivo.serializar(Estado("cópia")), encoding="utf-8")

    bib = Biblioteca(base)
    assert sorted(p.name for p in projetos.iterdir()) == ["Antigo", "Outro", "Outro 2"]
    assert arquivo.abrir(projetos / "Antigo" / ARQUIVO_ROTEIRO) == ESTADO
    assert arquivo.abrir(projetos / "Outro 2" / ARQUIVO_ROTEIRO) == Estado("outro")
    assert bib.recentes() == [(projetos / "Outro 2").resolve(), (projetos / "Antigo").resolve()]
    assert [arquivo.abrir(c) for c in bib.copias(projetos / "Antigo")] == [Estado("cópia")]


def test_arquivo_solto_aberto_por_evr_antigo_fica_para_depois(tmp_path):
    base = tmp_path / "app"
    projetos = base / "projetos"
    projetos.mkdir(parents=True)
    arquivo.salvar(projetos / "Aberto.md", ESTADO)
    (base / "travas").mkdir()
    trava = pr.QLockFile(str(base / "travas" / f"{pr._chave((projetos / 'Aberto.md').resolve())}.lock"))
    assert trava.tryLock(0)
    Biblioteca(base)
    assert (projetos / "Aberto.md").exists()
    trava.unlock()
    Biblioteca(base)
    assert arquivo.abrir(projetos / "Aberto" / ARQUIVO_ROTEIRO) == ESTADO
