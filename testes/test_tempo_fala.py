"""Tempo de fala estimado: contas puras, sem janela."""

import pytest

from evr.tempo_fala import VELOCIDADE_PADRAO, VELOCIDADES, contar_palavras, formatar, segundos, sequencias


@pytest.mark.parametrize("seg, texto", [(0, "0:00"), (24.4, "0:24"), (24.5, "0:24"), (59.6, "1:00"), (725, "12:05"),
                                        (3723, "1:02:03")])
def test_formatar(seg, texto):
    assert formatar(seg) == texto


def test_segundos_pela_velocidade():
    assert segundos(150, 150) == 60 and segundos(75, 150) == 30 and segundos(0, 100) == 0
    assert VELOCIDADE_PADRAO in VELOCIDADES


def test_sequencia_e_o_bloco_entre_linhas_vazias():
    linhas = ["um dois", "tres", "", "quatro cinco seis", "", "  ", "sete"]
    assert sequencias(linhas) == [3, None, None, 3, None, None, 1]
    assert sequencias([]) == [] and sequencias(["", ""]) == [None, None]
    assert contar_palavras("  a\tb\nc  ") == 3
