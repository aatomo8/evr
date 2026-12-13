"""Texto aparado: as regras do roteiro e dos cards, sem interface.

1. Nenhuma linha termina com espaços ou tabs.
2. No máximo uma linha vazia seguida (uma linha só com espaços conta como vazia).
3. Nenhuma linha vazia no começo nem no fim do texto.

A linha do cursor é a exceção enquanto se escreve: não é mexida nem removida, e separa as linhas vazias em volta. Sem
isso, não daria para escrever um espaço antes da próxima palavra, nem abrir uma linha nova no fim do texto ou entre
dois parágrafos para começar outro. Ela é aparada quando outra edição a alcança (um Enter, por exemplo) ou pelo
comando Editar → Aparar texto.

O editor aplica as regras em volta de cada Enter, Backspace, Delete, colagem e recorte, na mesma mudança: o Ctrl+Z
desfaz tudo de uma vez. Nada é aparado sem que a pessoa veja na hora.
"""

from __future__ import annotations

import difflib

ESPACOS_NO_FIM = " \t"


def aparar(texto: str, cursor: int | None = None, *, inicio_do_texto: bool = True, fim_do_texto: bool = True,
           cursor_separa: bool = True) -> tuple[str, int | None]:
    """Devolve o texto aparado e a nova posição do cursor (None se `cursor` for None).

    `inicio_do_texto` e `fim_do_texto` dizem se `texto` começa e termina junto com o texto inteiro: num trecho do
    meio, uma linha vazia na borda pode estar separando o trecho do resto e não é removida.

    `cursor_separa`: a linha vazia do cursor separa as vazias em volta (enquanto se escreve, para abrir espaço entre
    dois parágrafos). Sem isso (ao sair de uma linha editada), ela conta como vazia: continua no lugar, e as vazias
    encostadas nela saem."""
    linha_cursor = coluna = -1
    if cursor is not None:
        linha_cursor = texto.count("\n", 0, cursor)
        coluna = cursor - (texto.rfind("\n", 0, cursor) + 1)
    saida: list[tuple[str, bool]] = []                  # (conteúdo, é uma linha vazia removível)
    cursor_em = -1
    for i, linha in enumerate(texto.split("\n")):
        if i == linha_cursor:
            cursor_em = len(saida)
            saida.append((linha, False))
            continue
        conteudo = linha.rstrip(ESPACOS_NO_FIM)
        if conteudo.strip(ESPACOS_NO_FIM):
            saida.append((conteudo, False))
        elif (not saida and not inicio_do_texto) or (saida and not saida[-1][1]):
            saida.append(("", True))                    # a primeira vazia depois de uma linha com texto (ou do cursor)
    if not cursor_separa and cursor_em >= 0 and not saida[cursor_em][0].strip(ESPACOS_NO_FIM):
        if cursor_em + 1 < len(saida) and saida[cursor_em + 1][1]:
            del saida[cursor_em + 1]
        if cursor_em > 0 and saida[cursor_em - 1][1]:
            del saida[cursor_em - 1]
            cursor_em -= 1
    if fim_do_texto:
        while saida and saida[-1][1]:
            saida.pop()
    novo = "\n".join(conteudo for conteudo, _vazia in saida)
    if cursor is None:
        return novo, None
    return novo, sum(len(conteudo) + 1 for conteudo, _vazia in saida[:cursor_em]) + coluna


def esta_aparado(texto: str) -> bool:
    return aparar(texto)[0] == texto


def regiao_em_volta(texto: str, de: int, ate: int) -> tuple[int, int]:
    """Das linhas de `de` a `ate`, estendido para cada lado até a primeira linha com texto (inclusive): o bastante
    para ver todas as linhas vazias que uma edição entre `de` e `ate` pode ter juntado, e para que tirar linhas do
    fim não deixe para trás a quebra da linha anterior."""
    inicio = texto.rfind("\n", 0, de) + 1
    while inicio > 0:
        anterior = texto.rfind("\n", 0, inicio - 1) + 1
        linha, inicio = texto[anterior:inicio - 1], anterior
        if linha.strip(ESPACOS_NO_FIM):
            break
    fim = texto.find("\n", ate)
    fim = len(texto) if fim == -1 else fim
    while fim < len(texto):
        seguinte = texto.find("\n", fim + 1)
        seguinte = len(texto) if seguinte == -1 else seguinte
        linha, fim = texto[fim + 1:seguinte], seguinte
        if linha.strip(ESPACOS_NO_FIM):
            break
    return inicio, fim


def _linhas_com_quebra(texto: str) -> list[str]:
    """Cada linha com a quebra que vem depois dela; juntas, refazem o texto exato."""
    linhas = texto.split("\n")
    return [linha + "\n" for linha in linhas[:-1]] + [linhas[-1]]


def trocas(antes: str, depois: str) -> list[tuple[int, int, str]]:
    """As trocas (início, fim, novo) em `antes` que levam a `depois`, linha a linha, da última para a primeira: aplicadas
    nessa ordem, as posições das próximas continuam valendo. Assim, aparar um roteiro longo mexe só nas linhas que
    mudam, e não no texto inteiro."""
    linhas_antes, linhas_depois = _linhas_com_quebra(antes), _linhas_com_quebra(depois)
    inicios = [0]
    for linha in linhas_antes:
        inicios.append(inicios[-1] + len(linha))
    resultado = [(inicios[i1], inicios[i2], "".join(linhas_depois[j1:j2]))
                 for operacao, i1, i2, j1, j2
                 in difflib.SequenceMatcher(None, linhas_antes, linhas_depois, autojunk=False).get_opcodes()
                 if operacao != "equal"]
    resultado.reverse()
    return resultado
