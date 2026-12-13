"""Formatação de trechos no documento: anda junto com o texto em toda operação e volta com o desfazer."""

import random

import pytest

from evr import arquivo
from evr.documento import Card, Documento, ErroOperacao, Estado, LADOS
from evr.formato import ESTILOS, ITALICO, MARCA, NEGRITO, SUBLINHADO, conferir


def ids():
    n = iter(range(10_000))
    return lambda: f"n{next(n)}"


def test_formatar_e_desfazer():
    doc = Documento(Estado("um dois tres"))
    doc.formatar(None, 3, 7, NEGRITO, True)
    doc.formatar(None, 0, 7, ITALICO, True)
    assert doc.estado.formatos == ((3, 7, NEGRITO), (0, 7, ITALICO))
    assert doc.formatar(None, 3, 7, NEGRITO, True) == ()          # já está: nenhum passo
    doc.limpar_formatacao(None, 0, 12)
    assert doc.estado.formatos == ()
    doc.desfazer()
    doc.desfazer()
    assert doc.estado.formatos == ((3, 7, NEGRITO),)


def test_apagar_e_desfazer_devolve_o_texto_com_a_formatacao():
    doc = Documento(Estado("um dois tres", formatos=((3, 7, NEGRITO),)))
    doc.substituir(2, 8, "")
    assert doc.estado.texto == "umtres" and doc.estado.formatos == ()
    doc.desfazer()
    assert doc.estado.formatos == ((3, 7, NEGRITO),)


def test_digitar_no_meio_sem_formato_corta_e_digitacao_continua_junta():
    doc = Documento(Estado("abcd", formatos=((0, 4, NEGRITO),)))
    doc.substituir(2, 2, "x", digitacao=True)
    doc.substituir(3, 3, "y", digitacao=True, formato_novo=((0, 1, NEGRITO),))
    assert doc.estado.texto == "abxycd" and doc.estado.formatos == ((0, 2, NEGRITO), (3, 6, NEGRITO))
    assert doc.total_desfazer == 1                       # a digitação continua num passo só
    doc.desfazer()
    assert doc.estado == Estado("abcd", formatos=((0, 4, NEGRITO),))


def test_mover_para_card_e_voltar_mantem_a_formatacao():
    doc = Documento(Estado("antes MEIO depois", formatos=((6, 10, NEGRITO), (0, 17, MARCA))), ids())
    doc.mover_para_card(6, 10, "esquerda", 0)
    card = doc.estado.esquerda[0]
    assert card.texto == "MEIO" and card.formatos == ((0, 4, NEGRITO), (0, 4, MARCA))
    doc.mover_para_texto(card.id, 6)
    assert doc.estado.formatos == ((6, 10, NEGRITO), (0, 17, MARCA))


def test_trecho_de_card_formatado_vira_card_e_vai_ao_texto():
    doc = Documento(Estado("", (Card("e1", "abc def", formatos=((4, 7, ITALICO),)),)), ids())
    doc.formatar("e1", 0, 3, SUBLINHADO, True)
    doc.extrair_para_card("e1", 4, 7, "direita", 0)
    assert doc.estado.direita[0].formatos == ((0, 3, ITALICO),)
    doc.mover_trecho_para_texto("e1", 0, 3, 0)
    assert doc.estado.texto == "abc" and doc.estado.formatos == ((0, 3, SUBLINHADO),)


def test_formatacao_invalida_e_recusada():
    with pytest.raises(ErroOperacao):
        Documento(Estado("ab", formatos=((0, 5, NEGRITO),)))
    doc = Documento(Estado("ab"))
    with pytest.raises(ErroOperacao):
        doc.formatar(None, 0, 1, "piscante", True)
    with pytest.raises(ErroOperacao):
        doc.substituir(0, 0, "x", formato_novo=((0, 2, NEGRITO),))
    assert doc.total_desfazer == 0


def test_arquivo_grava_e_reabre_a_formatacao(tmp_path):
    estado = Estado("ab\ncd", (Card("e1", "x*y", formatos=((0, 3, ITALICO),)),), (), ((0, 1, NEGRITO), (3, 4, MARCA)))
    arquivo.salvar(tmp_path / "roteiro.md", estado)
    assert arquivo.abrir(tmp_path / "roteiro.md") == estado


def test_formatacao_nunca_cobre_quebra_de_linha():
    doc = Documento(Estado("ab\ncd"))
    doc.formatar(None, 0, 5, NEGRITO, True)
    assert doc.estado.formatos == ((0, 2, NEGRITO), (3, 5, NEGRITO))
    with pytest.raises(ErroOperacao):
        Documento(Estado("ab\ncd", formatos=((0, 5, NEGRITO),)))


@pytest.mark.parametrize("semente", range(6))
def test_operacoes_aleatorias_com_formatacao(semente):
    rnd = random.Random(semente)
    doc = Documento(Estado("abcdef ghij", (Card("e1", "klmn"),), (Card("d1", "op"),)), ids())
    estados = [doc.estado]

    def trecho(texto):
        a = rnd.randint(0, len(texto))
        return a, rnd.randint(a, len(texto))

    def formato_aleatorio(tamanho):
        return tuple(sorted({(i, i + 1, e) for i in range(tamanho) for e in ESTILOS if rnd.random() < 0.2},
                            key=lambda x: (ESTILOS.index(x[2]), x[0])))

    def cards():
        return [c for lado in LADOS for c in doc.estado.lado(lado)]

    for _ in range(300):
        escolha = rnd.random()
        try:
            if escolha < 0.25:
                a, b = trecho(doc.estado.texto)
                novo = rnd.choice(["", "x", "yz", "\n"])
                from evr.formato import normal
                doc.substituir(a, b, novo, digitacao=rnd.random() < 0.5, formato_novo=normal(formato_aleatorio(len(novo))))
            elif escolha < 0.45:
                alvo = rnd.choice([None, *[c.id for c in cards()]])
                texto = doc.estado.texto if alvo is None else doc.estado.localizar(alvo)[2].texto
                a, b = trecho(texto)
                if rnd.random() < 0.8:
                    doc.formatar(alvo, a, b, rnd.choice(ESTILOS), rnd.random() < 0.7)
                else:
                    doc.limpar_formatacao(alvo, a, b)
            elif escolha < 0.55:
                a, b = trecho(doc.estado.texto)
                doc.mover_para_card(a, b, rnd.choice(LADOS), 0)
            elif escolha < 0.65 and cards():
                card = rnd.choice(cards())
                a, b = trecho(card.texto)
                rnd.choice([lambda: doc.mover_trecho_para_texto(card.id, a, b, rnd.randint(0, len(doc.estado.texto))),
                            lambda: doc.extrair_para_card(card.id, a, b, rnd.choice(LADOS), 0),
                            lambda: doc.mover_para_texto(card.id, rnd.randint(0, len(doc.estado.texto)))])()
            elif escolha < 0.8 and doc.total_desfazer:
                doc.desfazer()
                continue
            elif doc.total_refazer:
                doc.refazer()
                continue
            else:
                continue
        except ErroOperacao:
            continue
        estado = doc.estado
        conferir(estado.formatos, len(estado.texto))
        for card in cards():
            conferir(card.formatos, len(card.texto))
    while doc.total_refazer:                             # o último sorteio pode ter sido um desfazer
        doc.refazer()
    final = doc.estado
    while doc.total_desfazer:
        doc.desfazer()
    assert doc.estado == estados[0]
    while doc.total_refazer:
        doc.refazer()
    assert doc.estado == final
