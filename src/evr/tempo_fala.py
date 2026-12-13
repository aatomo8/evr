"""Tempo de fala estimado, sem interface.

A velocidade muda de pessoa para pessoa (foi por isso que, antes, o EVR não mostrava tempo nenhum). Por isso ela é um
ajuste visível, em palavras por minuto, e todo tempo é mostrado como estimativa ("~").

Uma **sequência** é um bloco de linhas seguidas, sem linha vazia entre elas. A duração de cada uma aparece na margem
direita, na primeira linha do bloco. As palavras são contadas como na barra de edição: o que está entre espaços.
"""

from __future__ import annotations

VELOCIDADES = tuple(range(100, 201, 10))  # palavras por minuto
VELOCIDADE_PADRAO = 150                   # ponto de partida; o certo é ajustar para quem vai falar


def contar_palavras(texto: str) -> int:
    return len(texto.split())


def segundos(palavras: int, ppm: int) -> float:
    return palavras * 60 / ppm


def formatar(segundos_: float) -> str:
    """0:24, 12:05, 1:02:03. Arredonda para o segundo mais próximo."""
    total = round(segundos_)
    horas, resto = divmod(total, 3600)
    minutos, segs = divmod(resto, 60)
    return f"{horas}:{minutos:02d}:{segs:02d}" if horas else f"{minutos}:{segs:02d}"


def sequencias(linhas: list[str]) -> list[int | None]:
    """Para cada linha: as palavras da sequência que começa nela, ou None se nenhuma começa ali (linha vazia ou do
    meio de um bloco)."""
    resultado: list[int | None] = [None] * len(linhas)
    inicio: int | None = None
    for i, linha in enumerate(linhas):
        if linha.strip():
            if inicio is None:
                inicio = i
                resultado[i] = 0
            resultado[inicio] += contar_palavras(linha)
        else:
            inicio = None
    return resultado
