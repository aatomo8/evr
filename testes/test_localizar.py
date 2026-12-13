"""Localizar: busca sem maiúsculas e acentos, na ordem da tela. Sem janela."""

import pytest

pytest.importorskip("PySide6")

from evr.localizar import dobrar, ocorrencias, procurar  # noqa: E402


def test_dobrar_mantem_o_tamanho():
    for texto in ("Ação É ÇÃO", "straße", "İstanbul", "🎬 emoji", "ﬁ"):
        assert len(dobrar(texto)) == len(texto)
    assert dobrar("Ação") == "acao"


def test_ocorrencias_sem_acento_nem_maiuscula_e_sem_sobrepor():
    assert ocorrencias("Ação, acao e AÇÃO", "acao") == [0, 6, 13]
    assert ocorrencias("aaaa", "aa") == [0, 2]
    assert ocorrencias("abc", "") == [] and ocorrencias("", "a") == []


TEXTOS = [(None, "um x dois x"), ("e1", "x no card"), ("d1", "nada"), ("d2", "fim x")]


def test_proximo_segue_a_ordem_da_tela_e_volta_ao_comeco():
    r = procurar(TEXTOS, "x", (None, 0, 0))
    assert (r.alvo, r.inicio, r.fim, r.numero, r.total) == (None, 3, 4, 1, 4)
    r = procurar(TEXTOS, "x", (None, 3, 4))
    assert (r.alvo, r.inicio, r.numero) == (None, 10, 2)
    r = procurar(TEXTOS, "x", (None, 10, 11))
    assert (r.alvo, r.inicio, r.numero) == ("e1", 0, 3)
    r = procurar(TEXTOS, "x", ("e1", 0, 1))
    assert (r.alvo, r.inicio) == ("d2", 4)
    r = procurar(TEXTOS, "x", ("d2", 4, 5))
    assert (r.alvo, r.inicio, r.numero) == (None, 3, 1)  # depois do último, volta ao primeiro


def test_anterior_e_volta_ao_fim():
    r = procurar(TEXTOS, "x", ("e1", 0, 1), para_tras=True)
    assert (r.alvo, r.inicio) == (None, 10)
    r = procurar(TEXTOS, "x", (None, 3, 4), para_tras=True)
    assert (r.alvo, r.inicio, r.numero) == ("d2", 4, 4)


def test_enquanto_digita_fica_no_mesmo_resultado():
    textos = [(None, "casa casamento")]
    r = procurar(textos, "casa", (None, 0, 3), incluir_atual=True)   # a seleção era "cas"
    assert (r.inicio, r.fim) == (0, 4)
    r = procurar(textos, "casam", (None, 0, 4), incluir_atual=True)
    assert (r.inicio, r.fim) == (5, 10)


def test_sem_resultado_e_alvo_que_sumiu():
    assert procurar(TEXTOS, "zzz", (None, 0, 0)) is None
    r = procurar(TEXTOS, "x", ("apagado", 0, 0))         # o card de partida não existe mais: parte do roteiro
    assert r.alvo is None and r.inicio == 3
