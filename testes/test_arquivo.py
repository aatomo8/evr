"""Testes 5 a 7 "sem interface" de docs/PROTOTIPO.md."""

import os
import random
import stat
import sys

import pytest

from evr import arquivo as a
from evr.aparencia import Cores
from evr.arquivo import ErroArquivo, FormatoDesconhecido
from evr.documento import Card, Documento, Estado
from evr.formato import ITALICO, MARCA, NEGRITO, SUBLINHADO

LARANJA = Cores("#000000", "#ff8800", True)
EXEMPLO = Estado("TEXTO 🎬\n\n# Cards\n:::\nfim",
                 (Card("e1", "A\n:::\nRESTO"), Card("e2", "::: ID\nB")),
                 (Card("d1", "D", (("claro", Cores("#ffffff", "#000000")), ("escuro", LARANJA))),
                  Card("d2", "último")))

MARKDOWN = r"""+++
formato = "evr/1"
+++

# Veio principal

TEXTO 🎬

\# Cards
:::
fim

# Cards

## esquerda

:::: {.card #e1}
A
:::
RESTO
::::

:::: {.card #e2}
::: ID
B
::::

## direita

::: {.card #d1 cor-claro="#ffffff #000000 normal" cor-escuro="#000000 #ff8800 negrito"}
D
:::

::: {.card #d2}
último
:::

<!-- fim do roteiro EVR -->
"""

FORMATADO = Estado("Olá *mundo* 2+2=4 a_b \\ fim\n\nnegrito e itálico juntos",
                   (Card("e1", "# Cards\nmarca e sublinhado",
                         formatos=((8, 13, SUBLINHADO), (16, 26, SUBLINHADO), (8, 13, MARCA))),), (),
                   ((0, 3, NEGRITO), (29, 38, NEGRITO), (37, 53, ITALICO)))

MARKDOWN_FORMATADO = r"""+++
formato = "evr/1"
+++

# Veio principal

**Olá** \*mundo\* 2\+2\=4 a\_b \\ fim

**negrito _e** itálico juntos_

# Cards

## esquerda

::: {.card #e1}
# Cards
++==marca==++ e ++sublinhado++
:::

## direita

<!-- fim do roteiro EVR -->
"""

DIFICEIS = {
    "vazio": "",
    "só um espaço": " ",
    "só quebras de linha": "\n\n\n",
    "linhas em branco nas pontas": "\n\nx\n\n",
    "espaços nas pontas": "  x\t ",
    "emoji": "🎬👩🏽‍💻",
    "acento combinado": "é é",
    "espaço não separável": " x ",
    "BOM no texto": "﻿x",
    "separadores que splitlines() divide": "a\x0bb\x0cc\x1cd\x1de\x1ef\x85g",
    "caractere nulo": "a\x00b",
    "fechamento sem par": "A\n:::\nRESTO",
    "abertura sem par": "::: ID\nA",
    "abertura de card": "::: {.card #e1}\nA",
    "muitos dois-pontos": "x\n::::::::::\n:::",
    "dois-pontos fora do início": " :::::\nx ::::",
    "título reservado": "# Cards",
    "título reservado com barras": "\\# Cards\n\\\\# Cards\n\\\\\\# Cards",
    "quase reservado": "# Cards \n # Cards\n\\ # Cards",
    "outros títulos": "# Veio principal\n## esquerda\n## direita",
    "marca de fim": a.FIM,
    "cabeçalho": '+++\nformato = "x"\n+++',
    "um arquivo inteiro": MARKDOWN,
}


# ====================================================================== 5 e 6. volta idêntico

def test_formato_gravado_e_o_documentado():
    """Uma mudança aqui muda o formato evr/1: atualizar também os exemplos e a documentação."""
    assert a.serializar(EXEMPLO) == MARKDOWN
    assert a.interpretar(MARKDOWN) == EXEMPLO
    assert a.serializar(FORMATADO) == MARKDOWN_FORMATADO
    assert a.interpretar(MARKDOWN_FORMATADO) == FORMATADO


@pytest.mark.parametrize("linha", ["a * b", "a + b", "a = b", "fim \\", "\\x", "**aberto", "_x", "==x"])
def test_marca_quebrada_e_recusada(linha):
    with pytest.raises(a.ErroArquivo):
        a.interpretar(MARKDOWN_FORMATADO.replace("**Olá**", linha, 1))


def test_formatacao_em_trechos_dificeis_volta_identica(tmp_path):
    import random
    from evr.formato import ESTILOS, normal, tirar_quebras
    rnd = random.Random(5)
    for texto in [*DIFICEIS.values(), "**_++==\\*", "a*b_c+d=e\\f"]:
        for _ in range(5):
            formatos = tirar_quebras(normal((i, rnd.randint(i, len(texto)), rnd.choice(ESTILOS))
                                            for i in sorted(rnd.sample(range(len(texto) + 1), min(3, len(texto) + 1)))),
                                     texto)
            estado = Estado(texto, (Card("e1", texto or "x", formatos=formatos if texto else ()),), (), formatos)
            destino = tmp_path / "roteiro.md"
            a.salvar(destino, estado)
            assert a.abrir(destino) == estado


@pytest.mark.parametrize("nome", DIFICEIS)
def test_caso_dificil_volta_identico(nome, tmp_path):
    texto, destino = DIFICEIS[nome], tmp_path / "roteiro.md"
    for estado in (Estado(texto),
                   Estado("", (Card("e1", texto),)),
                   Estado(texto, (Card("e1", texto), Card("e2", "x")), (Card("d1", texto), Card("d2", texto)))):
        a.salvar(destino, estado)
        assert a.abrir(destino) == estado


@pytest.mark.parametrize("semente", range(5))
def test_documentos_aleatorios_voltam_identicos(semente):
    rnd = random.Random(semente)
    linhas = [l for t in DIFICEIS.values() for l in t.split("\n")]

    def texto():
        return "\n".join(rnd.choices(linhas, k=rnd.randint(1, 8)))

    def cor():
        return f"#{rnd.randrange(1 << 24):06x}"

    def cores():
        perfis = sorted(rnd.sample(["claro", "escuro", "p1", "outro_2"], rnd.randint(0, 3)))
        return tuple((p, Cores(cor(), cor(), rnd.random() < 0.5)) for p in perfis)

    for i in range(2_000):
        ids = iter(range(100))
        estado = Estado(texto(), *(tuple(Card(f"c{next(ids)}", texto(), cores()) for _ in range(rnd.randint(0, 4)))
                                   for _ in range(2)))
        assert a.interpretar(a.serializar(estado)) == estado, (semente, i)


def test_card_esvaziado_na_edicao_volta_vazio(tmp_path):
    destino = tmp_path / "roteiro.md"
    doc = Documento(Estado("x", (Card("e1", "A"), Card("e2", "B"))))
    doc.editar_card("e1", 0, 1, "")
    a.salvar(destino, doc.estado)
    assert a.abrir(destino) == doc.estado


def test_mover_salvar_reabrir_e_continuar(tmp_path):
    destino = tmp_path / "roteiro.md"
    doc = Documento(Estado("antes\n::: ID\nmeio\n:::\ndepois"))
    doc.mover_para_card(6, 18, "direita", 0)             # leva só a abertura: o fechamento fica no texto
    a.salvar(destino, doc.estado)
    reaberto = Documento(a.abrir(destino))
    assert reaberto.estado == doc.estado
    reaberto.mover_para_texto(reaberto.estado.direita[0].id, 6)
    assert reaberto.estado.texto == "antes\n::: ID\nmeio\n:::\ndepois"


@pytest.mark.parametrize("converter", [
    lambda b: b.replace(b"\n", b"\r\n"), lambda b: b"\xef\xbb\xbf" + b, lambda b: b.removesuffix(b"\n"),
], ids=["CRLF", "BOM", "sem a última quebra"])
def test_aceita_mudancas_comuns_de_outros_editores(converter, tmp_path):
    origem = tmp_path / "roteiro.md"
    origem.write_bytes(converter(MARKDOWN.encode()))
    assert a.abrir(origem) == EXEMPLO


def test_editar_card_fora_do_app_nao_exige_a_menor_cerca():
    editado = MARKDOWN.replace("A\n:::\nRESTO", "A\nRESTO")
    assert a.interpretar(editado).esquerda[0] == Card("e1", "A\nRESTO")


# ====================================================================== 7. recusa sem alterar o arquivo

def test_todo_corte_e_recusado():
    """Corta o arquivo em cada byte. Só pode faltar a última quebra de linha, que não é conteúdo."""
    dados = MARKDOWN.encode()
    for tamanho in range(len(dados) - 1):
        with pytest.raises((ErroArquivo, UnicodeDecodeError)):
            a.interpretar(dados[:tamanho].decode("utf-8-sig"))


DANIFICADOS = {
    "vazio": "",
    "outro markdown": "# Título\n\nTexto\n",
    "formato do PMT": '+++\nformato = "pmt-roteiro-longo/1"\n+++\n\n# Veio principal\n\nTexto\n\n# Cards\n',
    "outra versão": MARKDOWN.replace('"evr/1"', '"evr/2"'),
    "formato antigo do protótipo": MARKDOWN.replace('"evr/1"', '"evr-experimental/2"'),
    "campo desconhecido": MARKDOWN.replace('/1"\n', '/1"\ncampo = 1\n', 1),
    "sem título do texto": MARKDOWN.replace("# Veio principal\n", "", 1),
    "título reservado solto no texto": MARKDOWN.replace("\\# Cards", "# Cards"),
    "sem separador antes dos cards": MARKDOWN.replace("fim\n\n# Cards", "fim\n# Cards"),
    "lado renomeado": MARKDOWN.replace("## esquerda", "## outro"),
    "lados trocados": MARKDOWN.replace("## esquerda", "##").replace("## direita", "## esquerda"),
    "sem o segundo lado": MARKDOWN.replace("## direita\n\n", ""),
    "card sem fechamento": MARKDOWN.replace("último\n:::", "último"),
    "fechamento de outro tamanho": MARKDOWN.replace("último\n:::", "último\n::::"),
    "fechamento com espaço": MARKDOWN.replace("último\n:::", "último\n::: "),
    "card sem ID": MARKDOWN.replace(" #d1", ""),
    "ID inválido": MARKDOWN.replace("#d1", "#d 1"),
    "ID repetido": MARKDOWN.replace("#d1", "#e1"),
    "card sem linhas": MARKDOWN.replace("#d2}\núltimo\n", "#d2}\n"),
    "texto entre cards": MARKDOWN.replace("::: {.card #d2}", "solto\n::: {.card #d2}"),
    "conteúdo depois do fim": MARKDOWN + "sobra\n",
    "fim repetido": MARKDOWN + a.FIM + "\n",
    "caractere inválido": MARKDOWN.replace("TEXTO", "TEXTO\ufdd0", 1),
}


@pytest.mark.parametrize("nome", DANIFICADOS)
def test_arquivo_danificado_e_recusado_e_nunca_sobrescrito(nome, tmp_path):
    destino, dados = tmp_path / "roteiro.md", DANIFICADOS[nome].encode()
    assert DANIFICADOS[nome] != MARKDOWN
    destino.write_bytes(dados)
    with pytest.raises(ErroArquivo):
        a.abrir(destino)
    with pytest.raises(ErroArquivo):
        a.salvar(destino, EXEMPLO)
    assert destino.read_bytes() == dados
    assert os.listdir(tmp_path) == ["roteiro.md"]


def test_arquivo_que_nao_e_utf8_e_recusado_e_nunca_sobrescrito(tmp_path):
    destino, dados = tmp_path / "roteiro.md", MARKDOWN.encode("utf-16")
    destino.write_bytes(dados)
    with pytest.raises(ErroArquivo):
        a.abrir(destino)
    with pytest.raises(ErroArquivo):
        a.salvar(destino, EXEMPLO)
    assert destino.read_bytes() == dados


@pytest.mark.parametrize("nome", ["outra versão", "formato antigo do protótipo", "formato do PMT", "outro markdown"])
def test_formato_desconhecido_tem_erro_proprio(nome):
    with pytest.raises(FormatoDesconhecido):
        a.interpretar(DANIFICADOS[nome])


INGRAVAVEIS = {
    "quebra fora do padrão": Estado("a\r\nb"),
    "unicode inválido": Estado("", (Card("e1", "\ud83c"),)),
    "caractere inválido": Estado("a\ufdd1b"),
    "ID repetido": Estado("", (Card("x", "A"),), (Card("x", "B"),)),
    "ID inválido": Estado("", (Card("a}\n:::", "A"),)),
    "ID vazio": Estado("", (Card("", "A"),)),
}


@pytest.mark.parametrize("nome", INGRAVAVEIS)
def test_estado_invalido_nao_substitui_o_arquivo(nome, tmp_path):
    destino = tmp_path / "roteiro.md"
    a.salvar(destino, EXEMPLO)
    antes = destino.read_bytes()
    with pytest.raises(ErroArquivo):
        a.salvar(destino, INGRAVAVEIS[nome])
    assert destino.read_bytes() == antes


def test_conteudo_que_nao_volta_identico_nao_e_gravado(tmp_path, monkeypatch):
    destino = tmp_path / "roteiro.md"
    a.salvar(destino, EXEMPLO)
    antes = destino.read_bytes()
    monkeypatch.setattr(a, "_cerca", lambda _texto: ":::")     # simula um defeito no delimitador
    with pytest.raises(ErroArquivo):
        a.salvar(destino, EXEMPLO)
    antes = destino.read_bytes()
    assert destino.read_bytes() == antes


@pytest.mark.parametrize("funcao", ["fsync", "replace"])
def test_falha_ao_gravar_mantem_o_anterior_e_nao_deixa_sobras(funcao, tmp_path, monkeypatch):
    destino = tmp_path / "roteiro.md"
    a.salvar(destino, EXEMPLO)
    antes = destino.read_bytes()

    def falhar(*_):
        raise OSError("falha simulada")

    monkeypatch.setattr(a.os, funcao, falhar)
    with pytest.raises(OSError, match="falha simulada"):
        a.salvar(destino, Estado("novo"))
    assert destino.read_bytes() == antes
    assert os.listdir(tmp_path) == ["roteiro.md"]


@pytest.mark.skipif(sys.platform == "win32", reason="permissões e links do POSIX")
def test_salvar_mantem_as_permissoes_e_o_link(tmp_path):
    real, link = tmp_path / "real.md", tmp_path / "link.md"
    a.salvar(real, EXEMPLO)
    real.chmod(0o640)
    link.symlink_to(real)
    a.salvar(link, Estado("novo"))
    assert link.is_symlink() and a.abrir(real) == Estado("novo")
    assert stat.S_IMODE(real.stat().st_mode) == 0o640


# ====================================================================== cores dos cards

@pytest.mark.parametrize("atributos", [
    ' cor-escuro="#000000 #ff8800"',                     # sem peso
    ' cor-escuro="#000000 #FF8800 normal"',              # maiúsculas
    ' cor-escuro="#000 #fff normal"',                    # forma curta
    ' cor-escuro="#000000 #ff8800 grosso"',
    ' cor-escuro="#000000 #ff8800 normal" cor-escuro="#000000 #ff8800 normal"',
    ' cor-escuro="#000000 #ff8800 normal" cor-claro="#000000 #ff8800 normal"',   # fora de ordem
    ' cor-="#000000 #ff8800 normal"',
    ' cor-escuro="#000000 #ff8800 normal" ',
    ' outro="x"',
])
def test_cores_invalidas_sao_recusadas(atributos):
    danificado = MARKDOWN.replace(
        ' cor-claro="#ffffff #000000 normal" cor-escuro="#000000 #ff8800 negrito"', atributos)
    with pytest.raises(ErroArquivo):
        a.interpretar(danificado)


def test_cores_mudadas_no_documento_voltam_identicas(tmp_path):
    destino = tmp_path / "roteiro.md"
    doc = Documento(EXEMPLO)
    doc.definir_cores_card("e1", "p1", Cores("#123456", "#abcdef", True))
    doc.definir_cores_card("d1", "claro", None)
    a.salvar(destino, doc.estado)
    assert a.abrir(destino) == doc.estado
    assert a.abrir(destino).localizar("d1")[2].cores == (("escuro", LARANJA),)


def test_perfil_com_id_invalido_nao_e_gravado(tmp_path):
    estado = Estado("", (Card("e1", "A", (("a b", LARANJA),)),))
    with pytest.raises(ErroArquivo):
        a.salvar(tmp_path / "roteiro.md", estado)


# ====================================================================== marcações do roteiro

def _com_linha(linha: str) -> str:
    """Um arquivo válido com `linha` (já no formato do arquivo) como texto do roteiro."""
    return a.serializar(Estado("X")).replace("\nX\n", f"\n{linha}\n")


def test_marcacoes_do_roteiro_voltam_identicas():
    from evr.formato import NOTA, SECAO
    estado = Estado("Abertura +5:00\nfala %20 § e %% %%\n(nota)",
                    (Card("e1", "card § nota", formatos=((7, 11, NOTA),)),), (),
                    ((0, 8, NEGRITO), (9, 14, NOTA), (34, 40, NOTA), (0, 14, SECAO)))
    estado = Documento(estado).estado
    conteudo = a.serializar(estado)
    assert "fala \\%20 \\§ e \\%\\% \\%\\%" in conteudo and "%%(nota)%%" in conteudo
    assert "card \\§ %%nota%%" in conteudo
    assert a.interpretar(conteudo) == estado


def test_porcentagem_e_paragrafo_sozinhos_de_arquivos_antigos_sao_texto():
    """Antes de `%%` e `§§`, `%` e `§` não eram protegidos: um arquivo daquela época ainda abre igual."""
    estado = a.interpretar(_com_linha("de \\+4% para \\+6% § 2"))
    assert estado.texto == "de +4% para +6% § 2" and estado.formatos == ()


@pytest.mark.parametrize("linha", ["%%aberto", "§§aberto", "texto %%"])
def test_marcacao_sem_fechamento_e_recusada(linha):
    with pytest.raises(ErroArquivo):
        a.interpretar(_com_linha(linha))
