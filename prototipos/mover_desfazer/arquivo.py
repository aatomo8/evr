"""Formato experimental do protótipo: um Markdown que volta idêntico ao ser aberto. Sem interface.

    +++
    formato = "evr-experimental/2"
    +++

    # Veio principal

    TEXTO

    # Cards

    ## esquerda

    ::: {.card #ID}
    TEXTO DO CARD
    :::

    ::: {.card #ID cor-PERFIL="#FUNDO #TEXTO PESO"}
    CARD COM CORES PRÓPRIAS NO PERFIL (PESO: normal ou negrito)
    :::

    ## direita

    <!-- fim do roteiro EVR -->

Cada linha do arquivo é conteúdo ou uma parte esperada da estrutura. Qualquer outra coisa é um erro: nada é
descartado em silêncio. A marca de fim revela arquivos cortados, até os cortados logo depois de um card completo.

A versão 1, sem cores nos cards, ainda é aberta; ao salvar, o arquivo passa para a versão 2.
"""

from __future__ import annotations

import os
import re
import shutil
import uuid
from pathlib import Path

from aparencia import Cores, ErroCores
from documento import LADOS, Card, ErroOperacao, Estado, normalizar

FORMATO = "evr-experimental/2"
FORMATOS_LIDOS = ("evr-experimental/1", FORMATO)
TITULO_TEXTO = "# Veio principal"
TITULO_CARDS = "# Cards"
FIM = "<!-- fim do roteiro EVR -->"

_CABECALHO = re.compile(r'formato = "([^"]*)"')
_ID = re.compile(r"[A-Za-z0-9_-]+")
_ABRE_CARD = re.compile(r"(:{3,}) \{\.card #([A-Za-z0-9_-]+)((?: cor-[A-Za-z0-9_-]+=\"[^\"]*\")*)\}")
_COR = re.compile(r' cor-([A-Za-z0-9_-]+)="(#[0-9a-f]{6}) (#[0-9a-f]{6}) (normal|negrito)"')
_DOIS_PONTOS = re.compile(r"^:+", re.MULTILINE)
_RESERVADA = re.compile(r"\\*" + re.escape(TITULO_CARDS))
_RESERVADA_ESCAPADA = re.compile(r"\\+" + re.escape(TITULO_CARDS))


class ErroArquivo(ValueError):
    """O conteúdo não pode ser lido ou gravado sem risco de perda."""


class FormatoDesconhecido(ErroArquivo):
    """O arquivo não é deste formato ou é de outra versão."""


# ====================================================================== estado → texto

def serializar(estado: Estado) -> str:
    _conferir(estado)
    linhas = ["+++", f'formato = "{FORMATO}"', "+++", "", TITULO_TEXTO, ""]
    linhas += ["\\" + l if _RESERVADA.fullmatch(l) else l for l in estado.texto.split("\n")]
    linhas += ["", TITULO_CARDS, ""]
    for lado in LADOS:
        linhas += [f"## {lado}", ""]
        for card in estado.lado(lado):
            cerca = _cerca(card.texto)
            linhas += [f"{cerca} {{.card #{card.id}{_atributos(card)}}}", *card.texto.split("\n"), cerca, ""]
    linhas += [FIM, ""]
    return "\n".join(linhas)


def _atributos(card: Card) -> str:
    return "".join(f' cor-{perfil}="{c.fundo} {c.texto} {"negrito" if c.negrito else "normal"}"'
                   for perfil, c in card.cores)


def _ler_cores(atributos: str, linha: int) -> tuple[tuple[str, Cores], ...]:
    cores, pos = [], 0
    while pos < len(atributos):
        m = _COR.match(atributos, pos)
        if m is None:
            raise ErroArquivo(f"Linha {linha}: cores do card inválidas")
        try:
            cores.append((m[1], Cores(m[2], m[3], m[4] == "negrito")))
        except ErroCores as exc:
            raise ErroArquivo(f"Linha {linha}: {exc}") from exc
        pos = m.end()
    perfis = [p for p, _c in cores]
    if perfis != sorted(set(perfis)):
        raise ErroArquivo(f"Linha {linha}: perfis repetidos ou fora de ordem nas cores do card")
    return tuple(cores)


def _cerca(texto: str) -> str:
    """Mais `:` do que qualquer linha do conteúdo tem no início: nenhuma delas pode fechar o card."""
    maior = max((len(m) for m in _DOIS_PONTOS.findall(texto)), default=0)
    return ":" * max(3, maior + 1)


def _conferir(estado: Estado) -> None:
    cards = [c for lado in LADOS for c in estado.lado(lado)]
    for texto in (estado.texto, *(c.texto for c in cards)):
        try:
            normalizado = normalizar(texto)
        except ErroOperacao as exc:
            raise ErroArquivo(str(exc)) from exc
        if normalizado != texto:
            raise ErroArquivo("O documento tem quebras de linha fora do padrão")
    ids = [c.id for c in cards]
    for card in cards:
        perfis = [p for p, _c in card.cores]
        if perfis != sorted(set(perfis)) or not all(_ID.fullmatch(p) and isinstance(c, Cores) for p, c in card.cores):
            raise ErroArquivo(f"Cores inválidas no card {card.id!r}")
    if len(ids) != len(set(ids)):
        raise ErroArquivo("Há cards com o mesmo ID")
    if invalidos := [i for i in ids if not _ID.fullmatch(i)]:
        raise ErroArquivo(f"ID de card inválido: {invalidos[0]!r}")


# ====================================================================== texto → estado

class _Leitor:
    def __init__(self, linhas: list[str]):
        self.linhas, self.pos = linhas, 0

    def proxima(self, esperado: str) -> str:
        if self.pos >= len(self.linhas):
            raise ErroArquivo(f"O arquivo terminou antes do esperado (faltou: {esperado})")
        self.pos += 1
        return self.linhas[self.pos - 1]

    def exigir(self, *esperadas: str) -> None:
        for esperada in esperadas:
            nome = repr(esperada) if esperada else "linha em branco"
            if self.proxima(nome) != esperada:
                raise ErroArquivo(f"Linha {self.pos}: era esperado {nome}")

    def ate(self, final: str, nome: str) -> list[str]:
        """As linhas até `final`, que também é consumida."""
        inicio = self.pos
        while self.proxima(nome) != final:
            pass
        return self.linhas[inicio:self.pos - 1]


def interpretar(conteudo: str) -> Estado:
    # Não usar splitlines(): ele também divide em caracteres que podem fazer parte do texto (ex.: \x0c, \x85).
    try:
        linhas = normalizar(conteudo).split("\n")
    except ErroOperacao as exc:
        raise ErroArquivo(str(exc)) from exc
    if linhas[-1] == "":
        linhas.pop()                                     # quebra de linha do fim do arquivo (opcional)
    cabecalho = _CABECALHO.fullmatch(linhas[1]) if len(linhas) > 2 and linhas[0] == linhas[2] == "+++" else None
    if cabecalho is None:
        raise FormatoDesconhecido("Este arquivo não é um roteiro do protótipo do EVR")
    if cabecalho[1] not in FORMATOS_LIDOS:
        raise FormatoDesconhecido(f"Versão de formato desconhecida: {cabecalho[1]!r}")

    leitor = _Leitor(linhas)
    leitor.pos = 3
    leitor.exigir("", TITULO_TEXTO, "")
    texto = leitor.ate(TITULO_CARDS, repr(TITULO_CARDS))
    if len(texto) < 2 or texto.pop() != "":
        raise ErroArquivo(f"Linha {leitor.pos}: falta a linha em branco antes de {TITULO_CARDS!r}")
    texto = [l[1:] if _RESERVADA_ESCAPADA.fullmatch(l) else l for l in texto]
    leitor.exigir("", f"## {LADOS[0]}", "")
    esquerda = _ler_cards(leitor, f"## {LADOS[1]}")
    leitor.exigir("")
    direita = _ler_cards(leitor, FIM)
    if leitor.pos != len(linhas):
        raise ErroArquivo(f"Linha {leitor.pos + 1}: há conteúdo depois do fim do roteiro")
    estado = Estado("\n".join(texto), esquerda, direita)
    _conferir(estado)
    return estado


def _ler_cards(leitor: _Leitor, final: str) -> tuple[Card, ...]:
    cards = []
    while (linha := leitor.proxima(repr(final))) != final:
        abertura = _ABRE_CARD.fullmatch(linha)
        if abertura is None:
            raise ErroArquivo(f"Linha {leitor.pos}: era esperado um card ou {final!r}")
        cerca, id_, atributos = abertura.groups()
        cores = _ler_cores(atributos, leitor.pos)
        conteudo = leitor.ate(cerca, f"fim do card {id_}")
        if not conteudo:
            raise ErroArquivo(f"Linha {leitor.pos}: o card {id_} não tem nenhuma linha")
        cards.append(Card(id_, "\n".join(conteudo), cores))
        leitor.exigir("")
    return tuple(cards)


# ====================================================================== disco

def abrir(origem: Path) -> Estado:
    """Só lê. Se houver erro, o arquivo continua como está."""
    try:
        # Bytes, e não texto: o Python não pode converter quebras de linha. O BOM de alguns editores é aceito.
        return interpretar(Path(origem).read_bytes().decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ErroArquivo("O arquivo está danificado ou não está em UTF-8") from exc


def salvar(destino: Path, estado: Estado) -> None:
    """Troca o arquivo inteiro de uma vez; se algo falhar antes da troca, o anterior continua intacto.

    Só substitui um arquivo que também consiga abrir: um arquivo danificado, de outra versão ou de outro programa
    nunca é sobrescrito. Detectar mudanças feitas por outro programa fica fora do protótipo.
    """
    destino = Path(destino).resolve()                    # em um link simbólico, troca o arquivo e mantém o link
    conteudo = serializar(estado)
    if interpretar(conteudo) != estado:
        raise ErroArquivo("O conteúdo gerado não volta idêntico; nada foi gravado")
    existe = destino.exists()
    if existe:
        abrir(destino)
    temporario = destino.with_name(f".{destino.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(temporario, "xb") as f:
            f.write(conteudo.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())                         # os dados chegam ao disco antes da troca
        if existe:
            shutil.copymode(destino, temporario)
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)
