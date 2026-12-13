"""Escaleta, tempo fixo, capítulos e fala exportada: contas puras, sem janela."""

import pytest

from evr import escaleta as esc
from evr.formato import NEGRITO, NOTA, SECAO


def marcado(*partes):
    """Monta (texto, formatos) a partir de pedaços: str comum ou (str, estilo)."""
    texto, formatos = "", []
    for parte in partes:
        if isinstance(parte, tuple):
            trecho, estilo = parte
            formatos.append((len(texto), len(texto) + len(trecho), estilo))
            texto += trecho
        else:
            texto += parte
    return texto, tuple(sorted(formatos, key=lambda f: (("negrito", "italico", "sublinhado", "marca", "nota",
                                                         "secao").index(f[2]), f[0])))


def test_nao_falado_e_titulo_nao_contam_palavras():
    texto, formatos = marcado(("Abertura", SECAO), "\num dois ", ("mostrar a tela", NOTA), " tres\n",
                              ("só instrução", NOTA))
    linhas = esc.analisar(texto, formatos)
    assert [l.palavras for l in linhas] == [0, 3, 0]
    assert [l.titulo for l in linhas] == ["Abertura", None, None]
    assert esc.totais(linhas) == (3, 0)


def test_negrito_continua_sendo_falado():
    texto, formatos = marcado(("um dois", NEGRITO), " tres")
    assert esc.totais(esc.analisar(texto, formatos)) == (3, 0)


def test_tempo_fixo_so_dentro_do_que_nao_e_falado():
    texto, formatos = marcado("o placar foi +2:00 hoje\n", ("intervalo +5:00", NOTA), "\n",
                              ("Perguntas +10:00", SECAO), "\n", ("vinheta +0:30 e +1:00:00", NOTA))
    linhas = esc.analisar(texto, formatos)
    assert [l.fixo for l in linhas] == [0, 300, 600, 30 + 3600]
    assert linhas[0].palavras == 5                       # "+2:00" na fala é texto comum, e conta como palavra
    assert linhas[2].titulo == "Perguntas"               # o tempo não entra no título


@pytest.mark.parametrize("texto", ["+5", "+5:0", "+5:60", "x+5:00", "+5:00x", "+1:60:00", "5:00"])
def test_tempo_fixo_mal_escrito_nao_conta(texto):
    t, f = marcado((texto, NOTA))
    assert esc.analisar(t, f)[0].fixo == 0


@pytest.mark.parametrize("digitado, segundos", [("5:00", 300), (" 0:45 ", 45), ("1:02:03", 3723), ("90:00", 5400),
                                                ("0:00", None), ("5", None), ("1:60:00", None), ("a:bc", None)])
def test_ler_tempo(digitado, segundos):
    assert esc.ler_tempo(digitado) == segundos


def test_marcacao_volta_pelo_leitor():
    for segundos in (45, 300, 3723):
        t, f = marcado((esc.marcacao(segundos), NOTA))
        assert esc.analisar(t, f)[0].fixo == segundos


def test_sequencias_em_segundos_com_tempo_fixo():
    texto, formatos = marcado(" ".join(["p"] * 150), "\n", ("pausa +0:30", NOTA), "\n\n", ("só nota", NOTA))
    textos = texto.split("\n")
    assert esc.sequencias(textos, esc.analisar(texto, formatos), 150) == [90, None, None, 0]


def test_secoes_inicio_duracao_e_trecho_antes_do_primeiro_titulo():
    texto, formatos = marcado(" ".join(["p"] * 75), "\n\n", ("Primeira", SECAO), "\n", " ".join(["p"] * 150),
                              "\n\n", ("Intervalo +2:00", SECAO), "\n\n", ("Última", SECAO), "\n", "p p")
    lista = esc.secoes(esc.analisar(texto, formatos), 150)
    assert [(s.titulo, s.linha, s.inicio, s.duracao) for s in lista] == [
        (None, 0, 0, 30), ("Primeira", 2, 30, 60), ("Intervalo", 5, 90, 120), ("Última", 7, 210, 0.8)]
    assert esc.capitulos(lista) == "0:00 Início\n0:30 Primeira\n1:30 Intervalo\n3:30 Última\n"


def test_sem_fala_antes_do_titulo_o_primeiro_capitulo_comeca_nele():
    texto, formatos = marcado(("só uma nota", NOTA), "\n", ("Abertura", SECAO), "\nfala")
    lista = esc.secoes(esc.analisar(texto, formatos), 150)
    assert [s.titulo for s in lista] == ["Abertura"]
    assert esc.capitulos(lista).startswith("0:00 Abertura")


def test_sem_titulos_nao_ha_capitulos_e_titulo_vazio_tem_nome():
    lista = esc.secoes(esc.analisar("só fala", ()), 150)
    assert [s.titulo for s in lista] == [None] and esc.capitulos(lista) == ""
    t, f = marcado(("+1:00", SECAO))
    assert esc.nome(esc.secoes(esc.analisar(t, f), 150)[0]) == esc.SEM_TITULO
    assert esc.secoes([], 150) == []


def test_titulo_partido_na_linha_e_nao_falado_junto():
    texto, formatos = marcado(("Parte", SECAO), " de ", ("um", SECAO))
    linha = esc.analisar(texto, formatos)[0]
    assert linha.titulo == "Parte um" and linha.palavras == 1   # "de" ficou sem marcação: é falado
    # Não falado e título no mesmo trecho: o tempo fixo conta uma vez só.
    texto = "Bloco +1:00"
    assert esc.analisar(texto, ((0, 11, NOTA), (0, 11, SECAO)))[0].fixo == 60


def test_texto_escaleta_com_horario():
    texto, formatos = marcado(("Abertura", SECAO), "\n", " ".join(["p"] * 150), "\n", ("Fim +30:00", SECAO))
    lista = esc.secoes(esc.analisar(texto, formatos), 150)
    assert esc.texto_escaleta(lista) == "0:00\tAbertura\t~1:00\n1:00\tFim\t~30:00\n"
    assert esc.texto_escaleta(lista, 23 * 3600 + 59 * 60 + 30) == \
        "0:00\t23:59\tAbertura\t~1:00\n1:00\t00:00\tFim\t~30:00\n"   # passa da meia-noite


def test_fala_exportada_sem_nao_falado_nem_titulos():
    texto, formatos = marcado(("Abertura", SECAO), "\nOlá,  ", ("(sorri)", NOTA), " tudo bem?\n\n",
                              ("corta para a tela", NOTA), "\n\n", "Segunda  parte, intacta.\n", ("fim", NOTA))
    assert esc.fala(texto, formatos) == "Olá, tudo bem?\n\nSegunda  parte, intacta.\n"
    assert esc.fala("", ()) == "" and esc.fala("\n\n", ()) == ""
    t, f = marcado(("tudo é nota", NOTA))
    assert esc.fala(t, f) == ""
