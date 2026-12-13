"""O que é falado, quanto tempo leva e em que ordem: a escaleta do roteiro. Sem interface.

Serve aos dois usos do roteiro falado:
- **vídeo gravado:** a duração estimada e os capítulos (o minuto em que cada seção começa, para a descrição);
- **live:** a escaleta, com o início e a duração de cada bloco, incluindo os que não têm texto (intervalo,
  perguntas do público), que entram como **tempo fixo**.

Regras (todas a partir da formatação, veja formato.py):
- O trecho marcado como **não falado** (`nota`) e o **título de seção** (`secao`) não contam palavras.
- Uma linha com algum trecho de `secao` começa uma seção; o título é o texto marcado.
- **Tempo fixo:** dentro de um trecho não falado (ou de um título), `+M:SS` ou `+H:MM:SS`, separado por espaços,
  soma esse tempo, que não vem de palavras. Fora deles é texto comum: o que se digita na fala nunca vira tempo.

As palavras são contadas como em tempo_fala: o que está entre espaços. Um trecho não falado no meio de uma palavra
a divide em duas.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

from evr import formato as fmt
from evr.formato import Formatos
from evr.tempo_fala import contar_palavras, formatar, segundos

TEMPO_FIXO = re.compile(r"(?<!\S)\+(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?!\S)")
_TEMPO_DIGITADO = re.compile(r"\s*(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)\s*")
TITULO_INICIO = "Início"                         # o trecho antes do primeiro título, nos capítulos
SEM_TITULO = "Seção sem título"


@dataclass(frozen=True, slots=True)
class Linha:
    palavras: int                                # só as faladas
    fixo: float                                  # segundos de tempo fixo
    titulo: str | None                           # com título de seção, o texto dele (pode ser "")


@dataclass(frozen=True, slots=True)
class Secao:
    titulo: str | None                           # None: o trecho antes do primeiro título
    linha: int                                   # a linha (parágrafo) onde a seção começa, a partir de 0
    inicio: float                                # segundos desde o começo do roteiro
    duracao: float
    palavras: int
    fixo: float


# ====================================================================== tempo fixo

def ler_tempo(texto: str) -> int | None:
    """`M:SS` ou `H:MM:SS` digitado pela pessoa, em segundos; None se não for um tempo válido ou for zero."""
    m = _TEMPO_DIGITADO.fullmatch(texto)
    if m is None:
        return None
    horas, minutos, segs = int(m[1] or 0), int(m[2]), int(m[3])
    if m[1] is not None and minutos > 59:
        return None
    total = horas * 3600 + minutos * 60 + segs
    return total or None


def marcacao(segundos_: int) -> str:
    """O texto do tempo fixo, como entra no roteiro: `+5:00`, `+1:02:03`."""
    return "+" + formatar(segundos_)


def _fixo(texto: str) -> float:
    total = 0
    for m in TEMPO_FIXO.finditer(texto):
        horas, minutos, segs = int(m[1] or 0), int(m[2]), int(m[3])
        if m[1] is None or minutos < 60:
            total += horas * 3600 + minutos * 60 + segs
    return total


# ====================================================================== análise por linha

def _nao_falados(formatos: Formatos) -> list[tuple[int, int, str]]:
    return sorted((i, f, e) for i, f, e in formatos if e in fmt.NAO_FALADOS)


def analisar(texto: str, formatos: Formatos) -> list[Linha]:
    """Uma `Linha` por linha do texto (separadas por `\\n`)."""
    linhas = texto.split("\n")
    inicios = [0]
    for linha in linhas[:-1]:
        inicios.append(inicios[-1] + len(linha) + 1)
    por_linha: dict[int, list[tuple[int, int, str]]] = {}
    for i, f, e in _nao_falados(formatos):
        n = bisect.bisect_right(inicios, i) - 1          # a formatação nunca cobre uma quebra de linha
        por_linha.setdefault(n, []).append((i - inicios[n], f - inicios[n], e))
    resultado = []
    for n, linha in enumerate(linhas):
        trechos = por_linha.get(n)
        if not trechos:
            resultado.append(Linha(contar_palavras(linha), 0, None))
            continue
        falada = list(linha)
        fixo, titulo, tem_titulo = 0.0, [], False
        # Cada trecho conta uma vez, mesmo marcado como não falado e título ao mesmo tempo.
        for i, f in _juntar((i, f) for i, f, _e in trechos):
            falada[i:f] = " " * (f - i)
            fixo += _fixo(linha[i:f])
        for i, f, e in trechos:
            if e == fmt.SECAO:
                tem_titulo = True
                titulo.append(TEMPO_FIXO.sub(" ", linha[i:f]))
        resultado.append(Linha(contar_palavras("".join(falada)), fixo,
                               " ".join(" ".join(titulo).split()) if tem_titulo else None))
    return resultado


def _juntar(intervalos) -> list[tuple[int, int]]:
    juntos: list[list[int]] = []
    for i, f in sorted(intervalos):
        if juntos and i <= juntos[-1][1]:
            juntos[-1][1] = max(juntos[-1][1], f)
        else:
            juntos.append([i, f])
    return [(i, f) for i, f in juntos]


def totais(linhas: list[Linha]) -> tuple[int, float]:
    """(palavras faladas, segundos de tempo fixo)."""
    return sum(l.palavras for l in linhas), sum(l.fixo for l in linhas)


def tempo(palavras: int, fixo: float, ppm: int) -> float:
    return segundos(palavras, ppm) + fixo


def sequencias(textos: list[str], linhas: list[Linha], ppm: int) -> list[float | None]:
    """Como tempo_fala.sequencias, já em segundos e com o tempo fixo: para cada linha, a duração da sequência que
    começa nela, ou None se nenhuma começa ali."""
    resultado: list[float | None] = [None] * len(textos)
    inicio: int | None = None
    for n, (texto, linha) in enumerate(zip(textos, linhas)):
        if texto.strip():
            if inicio is None:
                inicio = n
                resultado[n] = 0.0
            resultado[inicio] += tempo(linha.palavras, linha.fixo, ppm)
        else:
            inicio = None
    return resultado


# ====================================================================== escaleta e capítulos

def secoes(linhas: list[Linha], ppm: int) -> list[Secao]:
    """As seções na ordem do roteiro. O trecho antes do primeiro título só entra se tiver fala ou tempo fixo."""
    resultado: list[Secao] = []
    titulo, comeco, palavras, fixo, decorrido = None, 0, 0, 0.0, 0.0

    def fechar() -> None:
        if titulo is not None or palavras or fixo:
            resultado.append(Secao(titulo, comeco, decorrido, tempo(palavras, fixo, ppm), palavras, fixo))

    for n, linha in enumerate(linhas):
        if linha.titulo is not None:
            fechar()
            decorrido += tempo(palavras, fixo, ppm)
            titulo, comeco, palavras, fixo = linha.titulo, n, 0, 0.0
        palavras += linha.palavras
        fixo += linha.fixo
    fechar()
    return resultado


def capitulos(lista: list[Secao]) -> str:
    """Uma linha por seção, `M:SS Título`, como na descrição de um vídeo. Vazio se não houver títulos.

    O primeiro capítulo sempre começa em 0:00: o trecho antes do primeiro título vira "Início"."""
    if not any(s.titulo is not None for s in lista):
        return ""
    return "\n".join(f"{formatar(s.inicio)} {nome(s)}" for s in lista) + "\n"


def nome(secao: Secao) -> str:
    if secao.titulo is None:
        return TITULO_INICIO
    return secao.titulo or SEM_TITULO


# ====================================================================== exportação

def fala(texto: str, formatos: Formatos) -> str:
    """Só o que é falado, em texto simples (para um teleprompter ou para quem vai ler): sem trechos não falados,
    sem títulos e sem formatação. Os cards nunca entram.

    Numa linha de onde saiu um trecho, os espaços seguidos viram um só; uma linha que fica vazia sai, e linhas vazias
    seguidas viram uma. As outras linhas ficam exatamente como foram escritas."""
    linhas = texto.split("\n")
    inicios = [0]
    for linha in linhas[:-1]:
        inicios.append(inicios[-1] + len(linha) + 1)
    por_linha: dict[int, list[tuple[int, int]]] = {}
    for i, f, _e in _nao_falados(formatos):
        n = bisect.bisect_right(inicios, i) - 1
        por_linha.setdefault(n, []).append((i - inicios[n], f - inicios[n]))
    saida: list[str] = []
    for n, linha in enumerate(linhas):
        trechos = por_linha.get(n)
        if trechos:
            partes, pos = [], 0
            for i, f in _juntar(trechos):
                partes.append(linha[pos:i])
                pos = f
            partes.append(linha[pos:])
            linha = " ".join(" ".join(partes).split())
            if not linha:
                continue                                 # a linha era toda não falada
        if not linha.strip() and (not saida or not saida[-1].strip()):
            continue                                     # linhas vazias seguidas, ou no começo
        saida.append(linha)
    while saida and not saida[-1].strip():
        saida.pop()
    return "\n".join(saida) + "\n" if saida else ""


def relogio(segundos_do_dia: float) -> str:
    """O horário, `HH:MM`, de um ponto do dia em segundos; passa da meia-noite sem erro."""
    minutos = int(segundos_do_dia // 60) % (24 * 60)
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def texto_escaleta(lista: list[Secao], comeco: int | None = None) -> str:
    """A escaleta em texto, separada por tabulações (cola numa planilha ou numa mensagem). `comeco`: o horário de
    início da live, em segundos desde a meia-noite, para mostrar o horário de cada bloco."""
    linhas = []
    for s in lista:
        colunas = [formatar(s.inicio)]
        if comeco is not None:
            colunas.append(relogio(comeco + s.inicio))
        colunas += [nome(s), "~" + formatar(s.duracao)]
        linhas.append("\t".join(colunas))
    return "\n".join(linhas) + "\n" if linhas else ""
