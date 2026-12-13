"""Formatação de trechos (negrito, itálico, sublinhado, marca-texto) e marcações do roteiro, sem interface.

As marcações são estilos como os outros, para andarem com o texto do mesmo jeito (desfazer, mover para card, salvar):
- **não falado** (`nota`): instruções de gravação, de edição ou de cena. Não contam no tempo de fala nem nas
  palavras, e ficam fora da exportação da fala (veja escaleta.py).
- **título de seção** (`secao`): começa uma seção da escaleta (os capítulos do vídeo, os blocos da live). Também não
  é falado.

A formatação de um texto é uma tupla de intervalos `(início, fim, estilo)`, com `início < fim`, em posições do texto
(caracteres Unicode, como `str`). Na forma normal, os intervalos de um mesmo estilo não se encostam nem se cruzam
(os que se encostam viram um só), e a tupla é ordenada por estilo e início. Assim, duas formatações iguais são
sempre a mesma tupla, e comparar é seguro.

A formatação nunca cobre uma quebra de linha: cada linha abre e fecha as suas marcas (é o que o Markdown aceita, e o
editor não tem como mostrar uma "quebra em negrito"). `tirar_quebras` corta os intervalos nelas.

As mudanças de texto levam a formatação do trecho que sai e do que entra (veja `trocar`). Por isso desfazer devolve o
texto com a formatação, e mover um trecho para um card a leva junto.
"""

from __future__ import annotations

import bisect

NEGRITO, ITALICO, SUBLINHADO, MARCA = "negrito", "italico", "sublinhado", "marca"
NOTA, SECAO = "nota", "secao"                            # marcações: não falado e título de seção
ESTILOS = (NEGRITO, ITALICO, SUBLINHADO, MARCA, NOTA, SECAO)
NAO_FALADOS = (NOTA, SECAO)

Intervalo = tuple[int, int, str]
Formatos = tuple[Intervalo, ...]


class ErroFormato(ValueError):
    """Formatação inválida."""


def normal(intervalos) -> Formatos:
    """A forma normal: sem intervalos vazios, os do mesmo estilo juntados, em ordem."""
    por_estilo: dict[str, list[tuple[int, int]]] = {}
    for inicio, fim, estilo in intervalos:
        if estilo not in ESTILOS:
            raise ErroFormato(f"Estilo desconhecido: {estilo!r}")
        if inicio < fim:
            por_estilo.setdefault(estilo, []).append((inicio, fim))
    resultado: list[Intervalo] = []
    for estilo in ESTILOS:
        juntos: list[list[int]] = []
        for inicio, fim in sorted(por_estilo.get(estilo, ())):
            if juntos and inicio <= juntos[-1][1]:
                juntos[-1][1] = max(juntos[-1][1], fim)
            else:
                juntos.append([inicio, fim])
        resultado += [(i, f, estilo) for i, f in juntos]
    return tuple(resultado)


def conferir(formatos: Formatos, tamanho: int) -> None:
    """Recusa formatação fora da forma normal ou além do texto."""
    if not isinstance(formatos, tuple) or any(not isinstance(i, tuple) or len(i) != 3 for i in formatos):
        raise ErroFormato("Formatação mal formada")
    if any(type(i) is not int or type(f) is not int for i, f, _e in formatos):
        raise ErroFormato("Posições da formatação precisam ser inteiras")
    if normal(formatos) != formatos:
        raise ErroFormato("Formatação fora da forma normal")
    if any(i < 0 or f > tamanho for i, f, _e in formatos):
        raise ErroFormato("Formatação além do texto")


def recortar(formatos: Formatos, inicio: int, fim: int) -> Formatos:
    """A formatação de `[início, fim)`, com posições contadas a partir de `início`."""
    return normal((max(i, inicio) - inicio, min(f, fim) - inicio, e) for i, f, e in formatos if i < fim and f > inicio)


def deslocar(formatos: Formatos, quanto: int) -> Formatos:
    return tuple((i + quanto, f + quanto, e) for i, f, e in formatos)


def trocar(formatos: Formatos, inicio: int, tamanho_removido: int, tamanho_inserido: int,
           inseridos: Formatos = ()) -> Formatos:
    """A formatação depois de trocar `[início, início + tamanho_removido)` por um texto de `tamanho_inserido`
    caracteres cuja formatação (contada a partir do começo dele) é `inseridos`.

    O texto inserido tem só a formatação de `inseridos`: um intervalo que passava pelo ponto da troca é cortado em
    volta dele. Quem decide se a digitação continua em negrito é quem monta `inseridos` (a tela, como no Word)."""
    fim = inicio + tamanho_removido
    delta = tamanho_inserido - tamanho_removido
    resultado: list[Intervalo] = []
    for i, f, e in formatos:
        if f <= inicio:
            resultado.append((i, f, e))
        elif i >= fim:
            resultado.append((i + delta, f + delta, e))
        else:                                            # cruza o trecho trocado: fica o que está fora dele
            if i < inicio:
                resultado.append((i, inicio, e))
            if f > fim:
                resultado.append((fim + delta, f + delta, e))
    # Os pedaços cortados em volta do trecho não podem se juntar por cima dele: só se juntam se `inseridos` tiver o
    # mesmo estilo de ponta a ponta, o que a forma normal resolve sozinha.
    return normal((*resultado, *deslocar(inseridos, inicio)))


def aplicar_estilo(formatos: Formatos, inicio: int, fim: int, estilo: str, ligar: bool) -> Formatos:
    """Liga ou desliga `estilo` em `[início, fim)`."""
    if estilo not in ESTILOS:
        raise ErroFormato(f"Estilo desconhecido: {estilo!r}")
    resultado: list[Intervalo] = []
    for i, f, e in formatos:
        if e != estilo or f <= inicio or i >= fim:
            resultado.append((i, f, e))
            continue
        if i < inicio:
            resultado.append((i, inicio, e))
        if f > fim:
            resultado.append((fim, f, e))
    if ligar:
        resultado.append((inicio, fim, estilo))
    return normal(resultado)


def substituir_trecho(formatos: Formatos, inicio: int, fim: int, novos: Formatos) -> Formatos:
    """Troca toda a formatação de `[início, fim)` por `novos` (contados a partir de `início`), sem mexer no texto."""
    resultado = formatos
    for estilo in ESTILOS:
        resultado = aplicar_estilo(resultado, inicio, fim, estilo, False)
    return normal((*resultado, *deslocar(recortar(novos, 0, fim - inicio), inicio)))


def estilos_em(formatos: Formatos, inicio: int, fim: int) -> frozenset[str]:
    """Os estilos que cobrem `[início, fim)` inteiro (num trecho vazio: os do caractere antes dele, como no Word)."""
    if inicio == fim:
        return frozenset(e for i, f, e in formatos if i < inicio <= f) if inicio > 0 else frozenset()
    trecho = recortar(formatos, inicio, fim)
    return frozenset(e for e in ESTILOS if (0, fim - inicio, e) in trecho)


def tirar_quebras(formatos: Formatos, texto: str) -> Formatos:
    """Corta os intervalos nas quebras de linha de `texto`: a formatação nunca as cobre."""
    quebras = [i for i, c in enumerate(texto) if c == "\n"]
    if not quebras:
        return formatos
    resultado: list[Intervalo] = []
    for i, f, e in formatos:
        inicio = i
        for q in quebras[bisect.bisect_left(quebras, i):bisect.bisect_left(quebras, f)]:
            resultado.append((inicio, q, e))
            inicio = q + 1
        resultado.append((inicio, f, e))
    return normal(resultado)


def cobre_quebra(formatos: Formatos, texto: str) -> bool:
    return any("\n" in texto[i:f] for i, f, _e in formatos)
