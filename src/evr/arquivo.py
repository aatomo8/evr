"""Formato do roteiro (evr/1): um Markdown que volta idêntico ao ser aberto. Sem interface.

    +++
    formato = "evr/1"

    [metadados]                ← opcional: campos livres do projeto, texto ou lista de textos (TOML)
    CHAVE = "VALOR"
    "OUTRA CHAVE" = ["ITEM", "ITEM"]
    +++

    # Veio principal

    TEXTO, com **negrito**, _itálico_, ++sublinhado++ e ==marca-texto==
    §§TÍTULO DE SEÇÃO§§
    TEXTO FALADO %%TRECHO NÃO FALADO%%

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

Formatação: toda marca vale dentro da linha. Os caracteres `\\ * _ + = % §` escritos pela pessoa são sempre
protegidos com `\\`: assim, qualquer marca sem proteção é formatação, sem adivinhação, e o que se digita nunca vira
formatação ao reabrir. `%%` (não falado, como os comentários do Obsidian) e `§§` (título de seção) vieram depois: um
`%` ou um `§` sozinho e sem proteção, de um arquivo gravado antes deles, é lido como texto.

Há uma versão só enquanto o EVR é construído: uma mudança no formato muda a versão 1, e os arquivos de teste são
refeitos. Um arquivo de outro formato é recusado, nunca lido pela metade.
"""

from __future__ import annotations

import os
import tomllib
import re
import shutil
import uuid
from pathlib import Path

from evr import formato as fmt
from evr.aparencia import Cores, ErroCores
from evr.documento import LADOS, Card, ErroOperacao, Estado, Metadados, metadados_validos, normalizar

FORMATO = "evr/1"
MARCAS = {fmt.NEGRITO: "**", fmt.ITALICO: "_", fmt.SUBLINHADO: "++", fmt.MARCA: "==", fmt.NOTA: "%%",
          fmt.SECAO: "§§"}
_POR_MARCA = {m: e for e, m in MARCAS.items()}
_PROTEGIDOS = set("\\*_+=%§")
_TOLERADOS = set("%§")                                   # sozinhos e sem proteção: texto de arquivos anteriores
TITULO_TEXTO = "# Veio principal"
TITULO_CARDS = "# Cards"
FIM = "<!-- fim do roteiro EVR -->"

_CHAVE_SIMPLES = re.compile(r"[A-Za-z0-9_-]+")
# No TOML, estes precisam de escape dentro de uma string; o resto do Unicode vai como está.
_ESCAPES_TOML = {"\\": "\\\\", '"': '\\"', "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}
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

def codificar(texto: str, formatos: fmt.Formatos) -> str:
    """O texto com as marcas de formatação e os caracteres especiais protegidos. A formatação não cobre quebras de
    linha, então cada linha abre e fecha as suas marcas."""
    abre: dict[int, list[str]] = {}
    fecha: dict[int, list[str]] = {}
    for inicio, fim, estilo in formatos:
        abre.setdefault(inicio, []).append(estilo)
        fecha.setdefault(fim, []).append(estilo)

    def marcas(posicao: int) -> list[str]:
        # Fecha na ordem inversa da abertura: estilos que começam e terminam juntos ficam aninhados (++==x==++).
        return ([MARCAS[e] for e in sorted(fecha.get(posicao, ()), key=fmt.ESTILOS.index, reverse=True)]
                + [MARCAS[e] for e in sorted(abre.get(posicao, ()), key=fmt.ESTILOS.index)])

    partes = []
    for posicao, caractere in enumerate(texto):
        partes += marcas(posicao)
        partes.append("\\" + caractere if caractere in _PROTEGIDOS else caractere)
    partes += marcas(len(texto))
    return "".join(partes)


def decodificar(linhas: list[str], numero: int = 0) -> tuple[str, fmt.Formatos]:
    """O contrário de `codificar`. `numero`: a linha do arquivo onde o trecho começa, para as mensagens de erro."""
    texto: list[str] = []
    intervalos: list[tuple[int, int, str]] = []
    posicao = 0
    for n, linha in enumerate(linhas):
        if n:
            texto.append("\n")
            posicao += 1
        abertos: dict[str, int] = {}
        i = 0
        while i < len(linha):
            c = linha[i]
            if c == "\\":
                if i + 1 >= len(linha) or linha[i + 1] not in _PROTEGIDOS:
                    raise ErroArquivo(f"Linha {numero + n}: \\ sem um caractere protegido depois")
                texto.append(linha[i + 1])
                posicao += 1
                i += 2
                continue
            marca = linha[i:i + 2] if linha[i:i + 2] in _POR_MARCA else (c if c in _POR_MARCA else None)
            if marca is None and c in _PROTEGIDOS and c not in _TOLERADOS:
                raise ErroArquivo(f"Linha {numero + n}: {c!r} sem proteção nem marca completa")
            if marca is None:
                texto.append(c)
                posicao += 1
                i += 1
                continue
            estilo = _POR_MARCA[marca]
            if estilo in abertos:
                intervalos.append((abertos.pop(estilo), posicao, estilo))
            else:
                abertos[estilo] = posicao
            i += len(marca)
        if abertos:
            raise ErroArquivo(f"Linha {numero + n}: marca de formatação sem fechamento")
    return "".join(texto), fmt.normal(intervalos)


def _toml_texto(texto: str) -> str:
    return '"' + "".join(_ESCAPES_TOML.get(c) or (f"\\u{ord(c):04x}" if ord(c) < 0x20 or ord(c) == 0x7F else c)
                         for c in texto) + '"'


def _cabecalho(metadados: Metadados) -> list[str]:
    linhas = ["+++", f"formato = {_toml_texto(FORMATO)}"]
    if metadados:
        linhas += ["", "[metadados]"]
        for chave, valor in metadados:
            nome = chave if _CHAVE_SIMPLES.fullmatch(chave) else _toml_texto(chave)
            conteudo = ("[" + ", ".join(_toml_texto(v) for v in valor) + "]" if isinstance(valor, tuple)
                        else _toml_texto(valor))
            linhas.append(f"{nome} = {conteudo}")
    return linhas + ["+++"]


def _ler_cabecalho(linhas: list[str]) -> tuple[Metadados, int]:
    """Os metadados e a linha onde o cabeçalho termina. Só `formato` e `[metadados]`: qualquer outra coisa é erro."""
    if not linhas or linhas[0] != "+++" or "+++" not in linhas[1:]:
        raise FormatoDesconhecido("Este arquivo não é um roteiro do EVR")
    fim = linhas.index("+++", 1)
    try:
        dados = tomllib.loads("\n".join(linhas[1:fim]))
    except tomllib.TOMLDecodeError as exc:
        raise FormatoDesconhecido(f"Cabeçalho inválido: {exc}") from exc
    if dados.get("formato") != FORMATO:
        raise FormatoDesconhecido(f"Formato desconhecido: {dados.get('formato')!r} (este EVR lê só {FORMATO!r})")
    if extras := set(dados) - {"formato", "metadados"}:
        raise ErroArquivo(f"Campo desconhecido no cabeçalho: {sorted(extras)[0]!r}")
    brutos = dados.get("metadados", {})
    if not isinstance(brutos, dict):
        raise ErroArquivo("[metadados] precisa ser uma tabela")
    pares = []
    for chave, valor in brutos.items():
        if isinstance(valor, list) and all(isinstance(v, str) for v in valor):
            valor = tuple(valor)
        elif not isinstance(valor, str):
            raise ErroArquivo(f"Metadado {chave!r}: só texto ou lista de textos")
        pares.append((chave, valor))
    try:
        return metadados_validos(tuple(pares)), fim
    except ErroOperacao as exc:
        raise ErroArquivo(str(exc)) from exc


def serializar(estado: Estado) -> str:
    _conferir(estado)
    linhas = [*_cabecalho(estado.metadados), "", TITULO_TEXTO, ""]
    linhas += ["\\" + l if _RESERVADA.fullmatch(l) else l
               for l in codificar(estado.texto, estado.formatos).split("\n")]
    linhas += ["", TITULO_CARDS, ""]
    for lado in LADOS:
        linhas += [f"## {lado}", ""]
        for card in estado.lado(lado):
            corpo = codificar(card.texto, card.formatos)
            cerca = _cerca(corpo)
            linhas += [f"{cerca} {{.card #{card.id}{_atributos(card)}}}", *corpo.split("\n"), cerca, ""]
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
    try:
        metadados_validos(estado.metadados)
    except ErroOperacao as exc:
        raise ErroArquivo(str(exc)) from exc
    cards = [c for lado in LADOS for c in estado.lado(lado)]
    for texto in (estado.texto, *(c.texto for c in cards)):
        try:
            normalizado = normalizar(texto)
        except ErroOperacao as exc:
            raise ErroArquivo(str(exc)) from exc
        if normalizado != texto:
            raise ErroArquivo("O documento tem quebras de linha fora do padrão")
    for texto, formatos in ((estado.texto, estado.formatos), *((c.texto, c.formatos) for c in cards)):
        try:
            fmt.conferir(formatos, len(texto))
        except fmt.ErroFormato as exc:
            raise ErroArquivo(f"Formatação inválida: {exc}") from exc
        if fmt.cobre_quebra(formatos, texto):
            raise ErroArquivo("Formatação inválida: cobre uma quebra de linha")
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
    metadados, fim_cabecalho = _ler_cabecalho(linhas)

    leitor = _Leitor(linhas)
    leitor.pos = fim_cabecalho + 1
    leitor.exigir("", TITULO_TEXTO, "")
    primeira_linha = leitor.pos + 1
    texto = leitor.ate(TITULO_CARDS, repr(TITULO_CARDS))
    if len(texto) < 2 or texto.pop() != "":
        raise ErroArquivo(f"Linha {leitor.pos}: falta a linha em branco antes de {TITULO_CARDS!r}")
    texto = [l[1:] if _RESERVADA_ESCAPADA.fullmatch(l) else l for l in texto]
    texto, formatos = decodificar(texto, primeira_linha)
    leitor.exigir("", f"## {LADOS[0]}", "")
    esquerda = _ler_cards(leitor, f"## {LADOS[1]}")
    leitor.exigir("")
    direita = _ler_cards(leitor, FIM)
    if leitor.pos != len(linhas):
        raise ErroArquivo(f"Linha {leitor.pos + 1}: há conteúdo depois do fim do roteiro")
    estado = Estado(texto, esquerda, direita, formatos, metadados)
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
        inicio = leitor.pos + 1
        conteudo = leitor.ate(cerca, f"fim do card {id_}")
        if not conteudo:
            raise ErroArquivo(f"Linha {leitor.pos}: o card {id_} não tem nenhuma linha")
        texto, formatos = decodificar(conteudo, inicio)
        cards.append(Card(id_, texto, cores, formatos))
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


def preparar(estado: Estado) -> str:
    """O texto do arquivo, só se ele voltar idêntico ao ser lido: o que não volta igual nunca é gravado."""
    conteudo = serializar(estado)
    if interpretar(conteudo) != estado:
        raise ErroArquivo("O conteúdo gerado não volta idêntico; nada foi gravado")
    return conteudo


def salvar(destino: Path, estado: Estado) -> None:
    """Troca o arquivo inteiro de uma vez; se algo falhar antes da troca, o anterior continua intacto.

    Só substitui um arquivo que também consiga abrir: um arquivo danificado, de outra versão ou de outro programa
    nunca é sobrescrito. Detectar mudanças feitas por outro programa ainda não é feito.
    """
    destino = Path(destino).resolve()                    # em um link simbólico, troca o arquivo e mantém o link
    conteudo = preparar(estado)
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
