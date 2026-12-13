"""Texto aparado: as regras puras, sem janela."""

import random

import pytest

from evr.aparar import aparar, esta_aparado, regiao_em_volta, trocas


@pytest.mark.parametrize("texto, esperado", [
    ("a\n\n\n\nb", "a\n\nb"),                       # no máximo uma linha vazia seguida
    ("\n\n  \na", "a"),                             # nada vazio no começo
    ("a\n\n \n\t\n", "a"),                          # nem no fim; só espaços conta como vazia
    ("a  \nb\t\nc ", "a\nb\nc"),                    # espaços no fim da linha
    ("  recuo", "  recuo"),                         # o começo da linha não é mexido
    ("a  b", "a  b"),                               # nem o meio
    ("", ""), ("\n", ""), ("a\n\nb", "a\n\nb"),
])
def test_regras(texto, esperado):
    assert aparar(texto) == (esperado, None)


@pytest.mark.parametrize("texto, cursor, esperado", [
    ("Para\n\n", 6, ("Para\n\n", 6)),               # no fim: uma vazia e a linha onde se vai escrever
    ("Para\n\n\n", 7, ("Para\n\n", 6)),             # o terceiro Enter não faz nada
    ("A\n\n\n\nB", 3, ("A\n\n\n\nB", 3)),           # a linha do cursor separa: dá para abrir espaço entre dois
    ("A\n\n\n\n\nB", 3, ("A\n\n\n\nB", 3)),
    ("abc  ", 5, ("abc  ", 5)),                     # o espaço antes da próxima palavra fica
    ("abc  \nd", 7, ("abc\nd", 5)),                 # o da linha anterior, não
    ("\nA", 1, ("A", 0)),                           # Enter no começo do texto não abre linha vazia
])
def test_linha_do_cursor(texto, cursor, esperado):
    assert aparar(texto, cursor) == esperado


def test_trecho_do_meio_nao_perde_a_separacao_das_bordas():
    assert aparar("\nx\n", inicio_do_texto=False, fim_do_texto=False) == ("\nx\n", None)
    assert aparar("\nx\n", inicio_do_texto=True, fim_do_texto=True) == ("x", None)


def test_regiao_vai_da_linha_anterior_a_seguinte():
    texto = "um\ndois\ntres\nquatro\ncinco"
    assert texto[slice(*regiao_em_volta(texto, 9, 9))] == "dois\ntres\nquatro"
    assert regiao_em_volta(texto, 0, 0) == (0, len("um\ndois"))
    assert regiao_em_volta(texto, len(texto), len(texto)) == (len("um\ndois\ntres\n"), len(texto))


def test_trocas_sempre_refazem_o_resultado_e_aparar_de_novo_nao_muda():
    rnd = random.Random(7)
    for _ in range(3000):
        texto = "".join(rnd.choice("ab \t\n") for _ in range(rnd.randint(0, 40)))
        aparado, _ = aparar(texto)
        resultado = texto
        for inicio, fim, novo in trocas(texto, aparado):
            resultado = resultado[:inicio] + novo + resultado[fim:]
        assert resultado == aparado and esta_aparado(aparado)
        cursor = rnd.randint(0, len(texto))
        com_cursor, posicao = aparar(texto, cursor)
        assert 0 <= posicao <= len(com_cursor)
        assert com_cursor[:posicao].split("\n")[-1] == texto[:cursor].split("\n")[-1]   # a mesma coluna


def test_trocas_so_mexem_nas_linhas_que_mudam():
    antes = "\n".join(f"linha {i}" for i in range(1000)) + "\n\n\nfim  "
    lista = trocas(antes, aparar(antes)[0])
    assert all(fim - inicio < 20 for inicio, fim, _novo in lista)


def test_ao_sair_a_linha_vazia_do_cursor_conta_como_vazia():
    assert aparar("C\n\n\n\nB", 4, cursor_separa=False) == ("C\n\nB", 2)
    assert aparar("C\n\n\nB", 3, cursor_separa=False) == ("C\n\nB", 2)
    assert aparar("C\nx\n\nB", 2, cursor_separa=False) == ("C\nx\n\nB", 2)   # com texto, nada muda
