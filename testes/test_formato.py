"""Formatação de trechos: as contas puras, conferidas com um modelo ingênuo (um conjunto de estilos por caractere)."""

import random

import pytest

from evr.formato import (ESTILOS, ITALICO, MARCA, NEGRITO, ErroFormato, aplicar_estilo, conferir, estilos_em, normal,
                     recortar, substituir_trecho, trocar)


def por_caractere(formatos, tamanho):
    return [frozenset(e for i, f, e in formatos if i <= p < f) for p in range(tamanho)]


def de_caracteres(conjuntos):
    return normal((p, p + 1, e) for p, estilos in enumerate(conjuntos) for e in estilos)


def test_forma_normal_junta_os_que_se_encostam_e_ordena():
    assert normal([(5, 8, NEGRITO), (0, 2, ITALICO), (2, 5, NEGRITO), (3, 3, MARCA)]) == \
        ((2, 8, NEGRITO), (0, 2, ITALICO))
    with pytest.raises(ErroFormato):
        normal([(0, 1, "piscante")])
    with pytest.raises(ErroFormato):
        conferir(((2, 1, NEGRITO),), 5)
    with pytest.raises(ErroFormato):
        conferir(((0, 6, NEGRITO),), 5)


def test_trocar_corta_o_intervalo_em_volta_do_texto_inserido():
    f = ((0, 10, NEGRITO),)
    assert trocar(f, 4, 0, 3) == ((0, 4, NEGRITO), (7, 13, NEGRITO))       # digitado sem negrito no meio
    assert trocar(f, 4, 0, 3, ((0, 3, NEGRITO),)) == ((0, 13, NEGRITO),)    # digitado em negrito: um só
    assert trocar(f, 2, 3, 0) == ((0, 7, NEGRITO),)                         # apagar dentro dele


def test_estilos_em_um_trecho_e_no_cursor():
    f = ((0, 5, NEGRITO), (3, 8, ITALICO))
    assert estilos_em(f, 3, 5) == {NEGRITO, ITALICO}
    assert estilos_em(f, 4, 7) == {ITALICO}
    assert estilos_em(f, 5, 5) == {NEGRITO, ITALICO}                         # o caractere antes do cursor
    assert estilos_em(f, 0, 0) == frozenset()


def test_contas_iguais_ao_modelo_por_caractere():
    rnd = random.Random(11)
    for _ in range(4000):
        tamanho = rnd.randint(0, 20)
        modelo = [frozenset(rnd.sample(ESTILOS, rnd.randint(0, 2))) for _ in range(tamanho)]
        f = de_caracteres(modelo)
        assert por_caractere(f, tamanho) == modelo
        conferir(f, tamanho)
        a = rnd.randint(0, tamanho)
        b = rnd.randint(a, tamanho)
        assert por_caractere(recortar(f, a, b), b - a) == modelo[a:b]
        n = rnd.randint(0, 5)
        inseridos_modelo = [frozenset(rnd.sample(ESTILOS, rnd.randint(0, 2))) for _ in range(n)]
        novo = trocar(f, a, b - a, n, de_caracteres(inseridos_modelo))
        esperado = modelo[:a] + inseridos_modelo + modelo[b:]
        assert por_caractere(novo, len(esperado)) == esperado
        conferir(novo, len(esperado))
        estilo, ligar = rnd.choice(ESTILOS), rnd.random() < 0.5
        aplicado = aplicar_estilo(f, a, b, estilo, ligar)
        assert por_caractere(aplicado, tamanho) == [
            (s | {estilo} if ligar else s - {estilo}) if a <= p < b else s for p, s in enumerate(modelo)]
        trecho = [frozenset(rnd.sample(ESTILOS, rnd.randint(0, 2))) for _ in range(b - a)]
        assert por_caractere(substituir_trecho(f, a, b, de_caracteres(trecho)), tamanho) == \
            modelo[:a] + trecho + modelo[b:]
        if a < b:
            assert estilos_em(f, a, b) == frozenset.intersection(*modelo[a:b])
