"""Documento do protótipo: veio principal, cards e um único histórico. Sem interface.

Cada ação vira um passo: uma sequência de mudanças reversíveis. O estado é imutável, e o novo só substitui o
atual depois que todas as mudanças do passo foram aplicadas. Se uma falhar, nem o documento nem o histórico mudam.

As posições contam caracteres Unicode, como `str`. Converter as posições do Tk é papel da interface.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace

from aparencia import Cores

LADOS = ("esquerda", "direita")

_QUEBRAS = re.compile("\r\n|[\r  ]")
# Substitutos isolados não podem ser gravados em UTF-8; o Qt troca U+FDD0 e U+FDD1 por quebras de linha.
_INVALIDOS = re.compile("[\ud800-\udfff\ufdd0\ufdd1]")


class ErroOperacao(ValueError):
    """Pedido inválido. O documento e o histórico continuam como estavam."""


class EstadoInconsistente(RuntimeError):
    """Uma mudança não combina com o estado em que seria aplicada: é um defeito do programa."""


# ====================================================================== estado

@dataclass(frozen=True, slots=True)
class Card:
    id: str
    texto: str
    # Cores próprias, uma por perfil, em ordem de ID. Sem cores para o perfil atual, o card segue o perfil.
    cores: tuple[tuple[str, Cores], ...] = ()

    def cores_em(self, perfil: str) -> Cores | None:
        return dict(self.cores).get(perfil)


@dataclass(frozen=True, slots=True)
class Estado:
    texto: str = ""
    esquerda: tuple[Card, ...] = ()
    direita: tuple[Card, ...] = ()

    def lado(self, nome: str) -> tuple[Card, ...]:
        if nome not in LADOS:
            raise ErroOperacao(f"Lado desconhecido: {nome!r}")
        return self.esquerda if nome == "esquerda" else self.direita

    def com_lado(self, nome: str, cards: tuple[Card, ...]) -> Estado:
        self.lado(nome)                                  # valida o nome
        return replace(self, **{nome: cards})

    def localizar(self, id_: str) -> tuple[str, int, Card]:
        for nome in LADOS:
            for indice, card in enumerate(self.lado(nome)):
                if card.id == id_:
                    return nome, indice, card
        raise ErroOperacao(f"Card não encontrado: {id_!r}")


# ====================================================================== mudanças reversíveis

@dataclass(frozen=True, slots=True)
class TrocaTexto:
    inicio: int
    removido: str
    inserido: str

    def aplicar(self, estado: Estado) -> Estado:
        fim = self.inicio + len(self.removido)
        if not 0 <= self.inicio <= len(estado.texto) or estado.texto[self.inicio:fim] != self.removido:
            raise EstadoInconsistente("O texto a trocar não está na posição esperada")
        return replace(estado, texto=estado.texto[:self.inicio] + self.inserido + estado.texto[fim:])

    def inversa(self) -> TrocaTexto:
        return TrocaTexto(self.inicio, self.inserido, self.removido)


@dataclass(frozen=True, slots=True)
class InsereCard:
    lado: str
    indice: int
    card: Card

    def aplicar(self, estado: Estado) -> Estado:
        cards = estado.lado(self.lado)
        if not 0 <= self.indice <= len(cards):
            raise EstadoInconsistente("O lugar do card não existe")
        if any(c.id == self.card.id for nome in LADOS for c in estado.lado(nome)):
            raise EstadoInconsistente("Já existe um card com este ID")
        return estado.com_lado(self.lado, (*cards[:self.indice], self.card, *cards[self.indice:]))

    def inversa(self) -> RemoveCard:
        return RemoveCard(self.lado, self.indice, self.card)


@dataclass(frozen=True, slots=True)
class RemoveCard:
    lado: str
    indice: int
    card: Card

    def aplicar(self, estado: Estado) -> Estado:
        cards = estado.lado(self.lado)
        if not 0 <= self.indice < len(cards) or cards[self.indice] != self.card:
            raise EstadoInconsistente("O card a remover não está no lugar esperado")
        return estado.com_lado(self.lado, cards[:self.indice] + cards[self.indice + 1:])

    def inversa(self) -> InsereCard:
        return InsereCard(self.lado, self.indice, self.card)


@dataclass(frozen=True, slots=True)
class TrocaCard:
    """Troca um trecho do texto de um card. Guarda só o que mudou, e não o card inteiro, que pode ser enorme."""
    id: str
    inicio: int
    removido: str
    inserido: str

    def aplicar(self, estado: Estado) -> Estado:
        try:
            lado, indice, card = estado.localizar(self.id)
        except ErroOperacao as exc:
            raise EstadoInconsistente(str(exc)) from exc
        fim = self.inicio + len(self.removido)
        if not 0 <= self.inicio <= len(card.texto) or card.texto[self.inicio:fim] != self.removido:
            raise EstadoInconsistente("O texto a trocar não está na posição esperada do card")
        cards = estado.lado(lado)
        novo = replace(card, texto=card.texto[:self.inicio] + self.inserido + card.texto[fim:])
        return estado.com_lado(lado, (*cards[:indice], novo, *cards[indice + 1:]))

    def inversa(self) -> TrocaCard:
        return TrocaCard(self.id, self.inicio, self.inserido, self.removido)


@dataclass(frozen=True, slots=True)
class TrocaCoresCard:
    """Troca as cores de um card em um perfil. `None` = o card segue o perfil."""
    id: str
    perfil: str
    antes: Cores | None
    depois: Cores | None

    def aplicar(self, estado: Estado) -> Estado:
        try:
            lado, indice, card = estado.localizar(self.id)
        except ErroOperacao as exc:
            raise EstadoInconsistente(str(exc)) from exc
        if card.cores_em(self.perfil) != self.antes:
            raise EstadoInconsistente("As cores do card não são as esperadas")
        cores = {p: c for p, c in card.cores if p != self.perfil}
        if self.depois is not None:
            cores[self.perfil] = self.depois
        cards = estado.lado(lado)
        novo = replace(card, cores=tuple(sorted(cores.items())))
        return estado.com_lado(lado, (*cards[:indice], novo, *cards[indice + 1:]))

    def inversa(self) -> TrocaCoresCard:
        return TrocaCoresCard(self.id, self.perfil, self.depois, self.antes)


Mudanca = TrocaTexto | TrocaCard | TrocaCoresCard | InsereCard | RemoveCard
Passo = tuple[Mudanca, ...]


def inverter(passo: Passo) -> Passo:
    return tuple(m.inversa() for m in reversed(passo))


def _aplicar(estado: Estado, passo: Passo) -> Estado:
    for mudanca in passo:
        estado = mudanca.aplicar(estado)
    return estado


def normalizar(texto: str) -> str:
    """Toda quebra de linha vira `\\n`; o resto fica como veio. Recusa caracteres que seriam alterados ou não podem ser gravados."""
    if not isinstance(texto, str):
        raise ErroOperacao("O conteúdo precisa ser texto")
    if _INVALIDOS.search(texto):
        raise ErroOperacao("O texto tem caracteres Unicode inválidos")
    return _QUEBRAS.sub("\n", texto)


# ====================================================================== documento

class Documento:
    """Toda ação devolve o passo aplicado, para a interface atualizar só o que mudou. `()` = nada mudou."""

    def __init__(self, estado: Estado = Estado(), novo_id: Callable[[], str] = lambda: uuid.uuid4().hex):
        inicial = Estado(normalizar(estado.texto),
                         *(tuple(_card_valido(c) for c in estado.lado(nome)) for nome in LADOS))
        ids = [c.id for nome in LADOS for c in inicial.lado(nome)]
        if len(ids) != len(set(ids)):
            raise ErroOperacao("Há cards com o mesmo ID")
        self._estado = inicial
        self._novo_id = novo_id
        self._feitos: list[Passo] = []
        self._desfeitos: list[Passo] = []
        self._digitando = False                          # a próxima digitação pode continuar o último passo
        self.ao_mudar: Callable[[], None] | None = None  # avisado depois de cada mudança (ex.: salvar)

    @property
    def estado(self) -> Estado:
        return self._estado

    @property
    def total_desfazer(self) -> int:
        return len(self._feitos)

    @property
    def total_refazer(self) -> int:
        return len(self._desfeitos)

    # ------------------------------------------------------------------ texto
    def substituir(self, inicio: int, fim: int, novo: str, *, digitacao: bool = False) -> Passo:
        """Troca um trecho do veio principal. Com `digitacao`, pode continuar o passo anterior."""
        removido = self._trecho(inicio, fim)
        novo = normalizar(novo)
        if removido == novo:
            return ()
        return self._registrar((TrocaTexto(inicio, removido, novo),), digitacao=digitacao)

    def encerrar_digitacao(self) -> None:
        """A próxima digitação começa outro passo (ex.: após uma pausa ou quando o cursor muda de lugar)."""
        self._digitando = False

    # ------------------------------------------------------------------ entre o texto e os cards
    def mover_para_card(self, inicio: int, fim: int, lado: str, indice: int) -> Passo:
        trecho = self._trecho(inicio, fim)
        return self._registrar((TrocaTexto(inicio, trecho, ""), self._insercao(lado, indice, trecho)))

    def copiar_para_card(self, inicio: int, fim: int, lado: str, indice: int) -> Passo:
        return self._registrar((self._insercao(lado, indice, self._trecho(inicio, fim)),))

    def mover_para_texto(self, id_: str, posicao: int) -> Passo:
        """O texto do card entra exatamente como está, sem espaços ou quebras extras."""
        lado, indice, card = self._estado.localizar(id_)
        self._trecho(posicao, posicao)
        return self._registrar((RemoveCard(lado, indice, card), TrocaTexto(posicao, "", card.texto)))

    def copiar_para_texto(self, id_: str, posicao: int) -> Passo:
        card = self._estado.localizar(id_)[2]
        return self.substituir(posicao, posicao, card.texto)

    # ------------------------------------------------------------------ cards
    def criar_card(self, lado: str, indice: int, texto: str) -> Passo:
        return self._registrar((self._insercao(lado, indice, texto),))

    def editar_card(self, id_: str, inicio: int, fim: int, novo: str, *, digitacao: bool = False) -> Passo:
        """Como `substituir`, no texto de um card. Ele pode ficar vazio enquanto é reescrito: só `apagar_card` o
        apaga."""
        removido = self._fatia(self._estado.localizar(id_)[2].texto, inicio, fim)
        novo = normalizar(novo)
        if removido == novo:
            return ()
        return self._registrar((TrocaCard(id_, inicio, removido, novo),), digitacao=digitacao)

    def extrair_para_card(self, id_: str, inicio: int, fim: int, lado: str, indice: int) -> Passo:
        """Um trecho sai do card e vira um novo. `indice` conta o card de origem. Com o texto inteiro, o próprio card
        é movido, para não deixar um card vazio."""
        origem, antigo, card = self._estado.localizar(id_)
        trecho = self._fatia(card.texto, inicio, fim)
        insercao = self._insercao(lado, indice, trecho)
        if trecho == card.texto:
            return self.mover_card(id_, lado, indice - (lado == origem and indice > antigo))
        return self._registrar((TrocaCard(id_, inicio, trecho, ""), insercao))

    def copiar_do_card(self, id_: str, inicio: int, fim: int, lado: str, indice: int) -> Passo:
        trecho = self._fatia(self._estado.localizar(id_)[2].texto, inicio, fim)
        return self._registrar((self._insercao(lado, indice, trecho),))

    def mover_trecho_para_texto(self, id_: str, inicio: int, fim: int, posicao: int) -> Passo:
        """Leva um trecho do card ao roteiro. Com o texto inteiro, leva o card."""
        card = self._estado.localizar(id_)[2]
        trecho = self._fatia(card.texto, inicio, fim)
        self._trecho(posicao, posicao)
        if not trecho:
            return ()
        if trecho == card.texto:
            return self.mover_para_texto(id_, posicao)
        return self._registrar((TrocaCard(id_, inicio, trecho, ""), TrocaTexto(posicao, "", trecho)))

    def copiar_trecho_para_texto(self, id_: str, inicio: int, fim: int, posicao: int) -> Passo:
        trecho = self._fatia(self._estado.localizar(id_)[2].texto, inicio, fim)
        return self.substituir(posicao, posicao, trecho)

    def mover_card(self, id_: str, lado: str, indice: int) -> Passo:
        """Muda a ordem ou o lado. `indice` é a posição final, contada sem o card que está sendo movido."""
        origem, antigo, card = self._estado.localizar(id_)
        self._indice(indice, len(self._estado.lado(lado)) - (lado == origem))
        if (lado, indice) == (origem, antigo):
            return ()
        return self._registrar((RemoveCard(origem, antigo, card), InsereCard(lado, indice, card)))

    def apagar_card(self, id_: str) -> Passo:
        return self._registrar((RemoveCard(*self._estado.localizar(id_)),))

    def definir_cores_card(self, id_: str, perfil: str, cores: Cores | None) -> Passo:
        """As cores do card em um perfil; `None` volta a seguir o perfil. Um trecho tirado do card vira um card
        sem cores próprias; o card movido inteiro mantém as dele."""
        if not isinstance(perfil, str) or not perfil:
            raise ErroOperacao("Perfil inválido")
        if cores is not None and not isinstance(cores, Cores):
            raise ErroOperacao("Cores inválidas")
        antes = self._estado.localizar(id_)[2].cores_em(perfil)
        if antes == cores:
            return ()
        return self._registrar((TrocaCoresCard(id_, perfil, antes, cores),))

    # ------------------------------------------------------------------ histórico
    def desfazer(self) -> Passo:
        if not self._feitos:
            return ()
        passo = self._feitos[-1]
        inverso = inverter(passo)
        self._estado = _aplicar(self._estado, inverso)   # se falhar, as pilhas continuam intactas
        self._desfeitos.append(self._feitos.pop())
        self._digitando = False
        self._avisar()
        return inverso

    def refazer(self) -> Passo:
        if not self._desfeitos:
            return ()
        passo = self._desfeitos[-1]
        self._estado = _aplicar(self._estado, passo)
        self._feitos.append(self._desfeitos.pop())
        self._digitando = False
        self._avisar()
        return passo

    # ------------------------------------------------------------------ interno
    def _registrar(self, passo: Passo, *, digitacao: bool = False) -> Passo:
        novo = _aplicar(self._estado, passo)             # daqui para baixo, nada pode falhar
        junto = _juntar(self._feitos[-1], passo) if digitacao and self._digitando and self._feitos else None
        self._estado = novo
        if junto is not None:
            self._feitos[-1] = junto
        else:
            self._feitos.append(passo)
        self._desfeitos.clear()
        self._digitando = digitacao
        self._avisar()
        return passo

    def _avisar(self) -> None:
        if self.ao_mudar is not None:
            self.ao_mudar()

    def _trecho(self, inicio: int, fim: int) -> str:
        return self._fatia(self._estado.texto, inicio, fim)

    @staticmethod
    def _fatia(texto: str, inicio: int, fim: int) -> str:
        # Sem esta checagem, o Python aceitaria posições negativas ou além do fim e mudaria o trecho errado.
        if type(inicio) is not int or type(fim) is not int or not 0 <= inicio <= fim <= len(texto):
            raise ErroOperacao(f"Trecho fora do texto: {inicio!r} a {fim!r}")
        return texto[inicio:fim]

    @staticmethod
    def _indice(indice: int, limite: int) -> None:
        if type(indice) is not int or not 0 <= indice <= limite:
            raise ErroOperacao(f"Posição de card inválida: {indice!r}")

    @staticmethod
    def _conteudo(texto: str) -> str:
        texto = normalizar(texto)
        if not texto.strip():
            raise ErroOperacao("O card precisa ter algum texto")
        return texto

    def _insercao(self, lado: str, indice: int, texto: str) -> InsereCard:
        self._indice(indice, len(self._estado.lado(lado)))
        return InsereCard(lado, indice, Card(self._novo_id(), self._conteudo(texto)))


def _card_valido(card: Card) -> Card:
    perfis = [p for p, _c in card.cores]
    if perfis != sorted(set(perfis)) or not all(isinstance(c, Cores) for _p, c in card.cores):
        raise ErroOperacao(f"Cores inválidas no card {card.id!r}")
    return replace(card, texto=normalizar(card.texto))


def _juntar(anterior: Passo, atual: Passo) -> Passo | None:
    """Um só passo para digitação ou exclusão contínua; None se não forem contínuas. Uma quebra de linha
    sempre começa outro passo."""
    if len(anterior) != 1 or len(atual) != 1:
        return None
    a, b = anterior[0], atual[0]
    if isinstance(a, TrocaCard) and isinstance(b, TrocaCard):
        if a.id != b.id:
            return None
    elif not isinstance(a, TrocaTexto) or not isinstance(b, TrocaTexto):
        return None
    if "\n" in b.inserido:
        return None
    if a.inserido and b.inserido and not b.removido and b.inicio == a.inicio + len(a.inserido):
        return (replace(a, inserido=a.inserido + b.inserido),)
    if not a.inserido and not b.inserido:
        if b.inicio + len(b.removido) == a.inicio:       # Backspace
            return (replace(b, removido=b.removido + a.removido),)
        if b.inicio == a.inicio:                         # Delete
            return (replace(a, removido=a.removido + b.removido),)
    return None
