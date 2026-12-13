"""Testes 1 a 4 "sem interface" de docs/PROTOTIPO.md."""

import itertools
import random
from collections import Counter

import pytest

from evr import documento as d
from evr.documento import Card, Documento, ErroOperacao, Estado, EstadoInconsistente

INICIAL = Estado("abc def\nghi", (Card("e1", "E1"), Card("e2", "E2")), (Card("d1", "D1"),))


def novo(estado: Estado = INICIAL) -> Documento:
    contador = itertools.count(1)
    return Documento(estado, novo_id=lambda: f"n{next(contador)}")


def foto(doc: Documento):
    """Tudo o que uma operação recusada não pode alterar."""
    return doc.estado, tuple(doc._feitos), tuple(doc._desfeitos), doc._digitando


def caracteres(estado: Estado) -> Counter:
    return Counter(estado.texto + "".join(c.texto for c in estado.esquerda + estado.direita))


# ====================================================================== 1. cada operação, desfazer e refazer

OPERACOES = {
    "inserir texto": (lambda x: x.substituir(3, 3, "X"),
                      Estado("abcX def\nghi", INICIAL.esquerda, INICIAL.direita)),
    "substituir texto": (lambda x: x.substituir(0, 3, "XY"),
                         Estado("XY def\nghi", INICIAL.esquerda, INICIAL.direita)),
    "remover texto": (lambda x: x.substituir(3, 7, ""),
                      Estado("abc\nghi", INICIAL.esquerda, INICIAL.direita)),
    "mover texto para card": (lambda x: x.mover_para_card(3, 8, "esquerda", 1),
                              Estado("abcghi", (Card("e1", "E1"), Card("n1", " def\n"), Card("e2", "E2")),
                                     INICIAL.direita)),
    "copiar texto para card": (lambda x: x.copiar_para_card(0, 3, "direita", 0),
                               Estado(INICIAL.texto, INICIAL.esquerda, (Card("n1", "abc"), Card("d1", "D1")))),
    "mover card para texto": (lambda x: x.mover_para_texto("e1", 4),
                              Estado("abc E1def\nghi", (Card("e2", "E2"),), INICIAL.direita)),
    "copiar card para texto": (lambda x: x.copiar_para_texto("d1", 11),
                               Estado("abc def\nghiD1", INICIAL.esquerda, INICIAL.direita)),
    "criar card": (lambda x: x.criar_card("direita", 1, " N\n"),
                   Estado(INICIAL.texto, INICIAL.esquerda, (Card("d1", "D1"), Card("n1", " N\n")))),
    "editar card": (lambda x: x.editar_card("e2", 1, 2, "🎬X"),
                    Estado(INICIAL.texto, (Card("e1", "E1"), Card("e2", "E🎬X")), INICIAL.direita)),
    "esvaziar card": (lambda x: x.editar_card("d1", 0, 2, ""),
                      Estado(INICIAL.texto, INICIAL.esquerda, (Card("d1", ""),))),
    "trecho do card vira outro card": (lambda x: x.extrair_para_card("e1", 1, 2, "esquerda", 1),
                                       Estado(INICIAL.texto, (Card("e1", "E"), Card("n1", "1"), Card("e2", "E2")),
                                              INICIAL.direita)),
    "trecho do card vai para o outro lado": (lambda x: x.extrair_para_card("e1", 0, 1, "direita", 0),
                                             Estado(INICIAL.texto, (Card("e1", "1"), Card("e2", "E2")),
                                                    (Card("n1", "E"), Card("d1", "D1")))),
    "copiar trecho do card": (lambda x: x.copiar_do_card("e1", 0, 1, "direita", 1),
                              Estado(INICIAL.texto, INICIAL.esquerda, (Card("d1", "D1"), Card("n1", "E")))),
    "trecho do card vai para o texto": (lambda x: x.mover_trecho_para_texto("e1", 1, 2, 3),
                                        Estado("abc1 def\nghi", (Card("e1", "E"), Card("e2", "E2")),
                                               INICIAL.direita)),
    "copiar trecho do card para o texto": (lambda x: x.copiar_trecho_para_texto("e1", 0, 1, 0),
                                           Estado("Eabc def\nghi", INICIAL.esquerda, INICIAL.direita)),
    "mudar ordem": (lambda x: x.mover_card("e1", "esquerda", 1),
                    Estado(INICIAL.texto, (Card("e2", "E2"), Card("e1", "E1")), INICIAL.direita)),
    "mudar lado": (lambda x: x.mover_card("e1", "direita", 1),
                   Estado(INICIAL.texto, (Card("e2", "E2"),), (Card("d1", "D1"), Card("e1", "E1")))),
    "apagar card": (lambda x: x.apagar_card("e1"),
                    Estado(INICIAL.texto, (Card("e2", "E2"),), INICIAL.direita)),
}


@pytest.mark.parametrize("nome", OPERACOES)
def test_operacao_e_um_passo_que_desfaz_e_refaz(nome):
    operar, esperado = OPERACOES[nome]
    doc = novo()
    passo = operar(doc)
    assert passo and doc.estado == esperado
    assert (doc.total_desfazer, doc.total_refazer) == (1, 0)
    assert doc.desfazer() == d.inverter(passo)
    assert doc.estado == INICIAL
    assert (doc.total_desfazer, doc.total_refazer) == (0, 1)
    assert doc.refazer() == passo
    assert doc.estado == esperado
    assert (doc.total_desfazer, doc.total_refazer) == (1, 0)


@pytest.mark.parametrize("trecho", ["🎬", "é", " x ", "\n\nx\n\n", ":::", "::: ID\nx", "\\# x"])
def test_ida_e_volta_entre_texto_e_card_preserva_o_trecho(trecho):
    texto = f"🎬A{trecho}B"
    doc = novo(Estado(texto))
    doc.mover_para_card(2, 2 + len(trecho), "direita", 0)
    assert doc.estado == Estado("🎬AB", (), (Card("n1", trecho),))
    doc.mover_para_texto("n1", 2)
    assert doc.estado == Estado(texto)
    doc.desfazer()
    assert doc.estado.direita == (Card("n1", trecho),)
    doc.desfazer()
    assert doc.estado == Estado(texto)


def test_quebras_de_linha_sao_normalizadas_em_toda_entrada():
    bruto, limpo = "a\r\nb\rc d e", "a\nb\nc\nd\ne"
    doc = novo(Estado(bruto, (Card("e1", bruto),)))
    assert doc.estado == Estado(limpo, (Card("e1", limpo),))
    doc.substituir(0, len(limpo), "x" + bruto)
    doc.criar_card("direita", 0, bruto)
    doc.editar_card("e1", 0, len(limpo), "x" + bruto)
    assert doc.estado == Estado("x" + limpo, (Card("e1", "x" + limpo),), (Card("n1", limpo),))


def test_estado_inicial_recusa_ids_repetidos():
    with pytest.raises(ErroOperacao):
        Documento(Estado("", (Card("x", "A"),), (Card("x", "B"),)))


# ====================================================================== agrupamento da digitação

def test_digitacao_continua_e_um_so_passo_mesmo_ao_substituir_uma_selecao():
    doc = novo(Estado("abc"))
    doc.substituir(0, 3, "x", digitacao=True)
    doc.substituir(1, 1, "y", digitacao=True)
    assert (doc.estado.texto, doc.total_desfazer) == ("xy", 1)
    doc.desfazer()
    assert doc.estado.texto == "abc"
    doc.refazer()
    assert doc.estado.texto == "xy"


@pytest.mark.parametrize("trocas", [[(2, 3), (1, 2)], [(1, 2), (1, 2)]], ids=["backspace", "delete"])
def test_exclusao_continua_e_um_so_passo(trocas):
    doc = novo(Estado("abcd"))
    for inicio, fim in trocas:
        doc.substituir(inicio, fim, "", digitacao=True)
    assert (doc.estado.texto, doc.total_desfazer) == ("ad", 1)
    doc.desfazer()
    assert doc.estado.texto == "abcd"


def _digitar(doc, posicao, texto):
    doc.substituir(posicao, posicao, texto, digitacao=True)


SEPARADORES = {
    "pausa": lambda x: (_digitar(x, 0, "a"), x.encerrar_digitacao(), _digitar(x, 1, "b")),
    "outra posição": lambda x: (_digitar(x, 0, "a"), _digitar(x, 0, "b")),
    "quebra de linha": lambda x: (_digitar(x, 0, "a"), _digitar(x, 1, "\n")),
    "colagem antes": lambda x: (x.substituir(0, 0, "a"), _digitar(x, 1, "b")),
    "colagem depois": lambda x: (_digitar(x, 0, "a"), x.substituir(1, 1, "b")),
    "digitar e apagar": lambda x: (_digitar(x, 0, "a"), x.substituir(0, 1, "", digitacao=True)),
    "apagar e digitar": lambda x: (x.substituir(0, 1, "", digitacao=True), _digitar(x, 0, "b")),
}


@pytest.mark.parametrize("nome", SEPARADORES)
def test_digitacao_separada_vira_dois_passos(nome):
    doc = novo()
    SEPARADORES[nome](doc)
    assert doc.total_desfazer == 2
    doc.desfazer()
    doc.desfazer()
    assert doc.estado == INICIAL


def test_digitar_logo_apos_mover_desfaz_so_a_digitacao():
    doc = novo()
    doc.mover_para_texto("e1", 0)
    movido = doc.estado
    _digitar(doc, 2, "x")
    _digitar(doc, 3, "y")
    doc.desfazer()
    assert doc.estado == movido
    doc.desfazer()
    assert doc.estado == INICIAL


@pytest.mark.parametrize("refazer", [False, True])
def test_digitar_apos_desfazer_ou_refazer_comeca_outro_passo(refazer):
    doc = novo(Estado())
    _digitar(doc, 0, "a")
    doc.encerrar_digitacao()
    _digitar(doc, 1, "b")
    doc.desfazer()
    if refazer:
        doc.refazer()
    antes, total = doc.estado, doc.total_desfazer
    _digitar(doc, len(antes.texto), "c")
    assert doc.total_desfazer == total + 1
    doc.desfazer()
    assert doc.estado == antes


@pytest.mark.parametrize("lado, indice, esperado", [
    ("esquerda", 2, (["e2", "e1"], ["d1"])), ("direita", 1, (["e2"], ["d1", "e1"]))])
def test_extrair_o_texto_inteiro_move_o_proprio_card(lado, indice, esperado):
    doc = novo()
    doc.extrair_para_card("e1", 0, 2, lado, indice)
    assert ([c.id for c in doc.estado.esquerda], [c.id for c in doc.estado.direita]) == esperado
    assert caracteres(doc.estado) == caracteres(INICIAL) and doc.total_desfazer == 1
    doc.desfazer()
    assert doc.estado == INICIAL


def test_levar_o_texto_inteiro_do_card_nao_deixa_card_vazio():
    doc = novo()
    doc.mover_trecho_para_texto("d1", 0, 2, 0)
    assert doc.estado == Estado("D1" + INICIAL.texto, INICIAL.esquerda)
    doc.desfazer()
    assert doc.estado == INICIAL


def _digitar_no_card(doc, id_, posicao, texto):
    doc.editar_card(id_, posicao, posicao, texto, digitacao=True)


def test_digitacao_e_exclusao_continuas_no_card_sao_um_passo_cada():
    doc = novo()
    _digitar_no_card(doc, "e1", 2, "a")
    _digitar_no_card(doc, "e1", 3, "b")
    assert (doc.estado.esquerda[0].texto, doc.total_desfazer) == ("E1ab", 1)
    for inicio in (3, 2):                                # Backspace
        doc.editar_card("e1", inicio, inicio + 1, "", digitacao=True)
    for _ in range(2):                                   # Delete, depois de mover o cursor
        doc.encerrar_digitacao() if doc.total_desfazer == 2 else None
        doc.editar_card("e1", 0, 1, "", digitacao=True)
    assert (doc.estado.esquerda[0].texto, doc.total_desfazer) == ("", 3)
    for esperado in ("E1", "E1ab", "E1"):
        doc.desfazer()
        assert doc.estado.esquerda[0].texto == esperado
    assert doc.estado == INICIAL


@pytest.mark.parametrize("primeiro, segundo", [
    (lambda x: _digitar_no_card(x, "e1", 2, "a"), lambda x: _digitar_no_card(x, "e2", 3, "b")),
    (lambda x: _digitar_no_card(x, "e1", 2, "a"), lambda x: _digitar(x, 3, "b")),
    (lambda x: _digitar(x, 2, "a"), lambda x: _digitar_no_card(x, "e1", 2, "b")),
], ids=["outro card", "card e roteiro", "roteiro e card"])
def test_digitacao_em_textos_diferentes_nunca_se_junta(primeiro, segundo):
    doc = novo(Estado("abc", (Card("e1", "E1"), Card("e2", "E22"))))
    antes = doc.estado
    primeiro(doc)
    meio = doc.estado
    segundo(doc)
    assert doc.total_desfazer == 2
    doc.desfazer()
    assert doc.estado == meio
    doc.desfazer()
    assert doc.estado == antes


def test_card_editado_e_movido_desfaz_na_ordem():
    doc = novo()
    _digitar_no_card(doc, "e1", 2, "x")
    doc.mover_card("e1", "direita", 0)
    _digitar_no_card(doc, "e1", 3, "y")                  # mover entre as duas edições separa os passos
    doc.mover_para_texto("e1", 0)
    assert doc.estado.texto.startswith("E1xy") and doc.total_desfazer == 4
    while doc.desfazer():
        pass
    assert doc.estado == INICIAL


def test_historico_de_um_card_enorme_guarda_so_o_que_mudou():
    doc = novo(Estado("", (Card("e1", "palavra " * 50_000),)))
    for i in range(50):
        doc.editar_card("e1", i, i, "a")
    assert sum(len(m.removido) + len(m.inserido) for passo in doc._feitos for m in passo) == 50


# ====================================================================== 2. operações aleatórias

PEDACOS = ["a", " ", "\n", "\n\n", "🎬", "é", " ", ":::", "::: ID\n", "# Cards", "\\", "palavra "]


class Referencia:
    """Outra implementação, simples e separada, para conferir o resultado de cada operação."""

    def __init__(self, estado: Estado):
        self.texto = list(estado.texto)
        self.lados = {n: [(c.id, c.texto) for c in getattr(estado, n)] for n in d.LADOS}

    def tirar(self, id_):
        for cards in self.lados.values():
            for card in cards:
                if card[0] == id_:
                    cards.remove(card)
                    return card

    def estado(self) -> Estado:
        return Estado("".join(self.texto), *(tuple(Card(*c) for c in self.lados[n]) for n in d.LADOS))


def operacao_aleatoria(rnd: random.Random, doc: Documento) -> tuple[str, Estado]:
    """Faz uma operação válida que muda o documento. Devolve o nome dela e o estado esperado."""
    while True:
        antes, ref = doc.estado, Referencia(doc.estado)
        ids = [c.id for c in antes.esquerda + antes.direita]
        n = len(antes.texto)
        ini = rnd.randint(0, n)
        fim = min(n, ini + rnd.randint(0, 40))
        lado = rnd.choice(d.LADOS)
        indice = rnd.randint(0, len(antes.lado(lado)))
        conteudo = "".join(rnd.choices(PEDACOS, k=rnd.randint(1, 5)))
        id_ = rnd.choice(ids) if ids else None
        op = rnd.choice(["substituir", "mover_para_card", "copiar_para_card", "criar_card", "mover_para_texto",
                         "copiar_para_texto", "editar_card", "mover_card", "apagar_card", "extrair_para_card",
                         "mover_trecho_para_texto"])
        # Limita o tamanho para que as 10 mil operações continuem rápidas.
        if n > 2000 and op in ("copiar_para_texto", "mover_para_texto", "mover_trecho_para_texto"):
            op, conteudo, ini, fim = "substituir", "", 0, n // 2
        if len(ids) > 40 and op in ("criar_card", "copiar_para_card", "extrair_para_card"):
            op = "apagar_card"

        if op == "substituir":
            passo = doc.substituir(ini, fim, conteudo)
            ref.texto[ini:fim] = conteudo
        elif op in ("mover_para_card", "copiar_para_card"):
            trecho = antes.texto[ini:fim]
            if not trecho.strip():
                continue
            passo = getattr(doc, op)(ini, fim, lado, indice)
            if op == "mover_para_card":
                del ref.texto[ini:fim]
            ref.lados[lado].insert(indice, (passo[-1].card.id, trecho))
        elif op == "criar_card":
            if not conteudo.strip():
                continue
            passo = doc.criar_card(lado, indice, conteudo)
            ref.lados[lado].insert(indice, (passo[-1].card.id, conteudo))
        elif id_ is None:
            continue
        elif op in ("mover_para_texto", "copiar_para_texto"):
            passo = getattr(doc, op)(id_, ini)
            ref.texto[ini:ini] = antes.localizar(id_)[2].texto
            if op == "mover_para_texto":
                ref.tirar(id_)
        elif op == "editar_card":
            atual = antes.localizar(id_)[2].texto
            a, b = sorted(rnd.choices(range(len(atual) + 1), k=2))
            if len(atual) > 300:
                a, b, conteudo = 0, len(atual) // 2, ""
            passo = doc.editar_card(id_, a, b, conteudo)
            editado = atual[:a] + conteudo + atual[b:]
            ref.lados = {k: [(i, editado if i == id_ else t) for i, t in v] for k, v in ref.lados.items()}
        elif op in ("extrair_para_card", "mover_trecho_para_texto"):
            atual = antes.localizar(id_)[2].texto
            a, b = sorted(rnd.choices(range(len(atual) + 1), k=2))
            trecho, sobra = atual[a:b], atual[:a] + atual[b:]
            if not trecho.strip() or not sobra:          # o texto inteiro tem testes próprios
                continue
            ref.lados = {k: [(i, sobra if i == id_ else t) for i, t in v] for k, v in ref.lados.items()}
            if op == "extrair_para_card":
                passo = doc.extrair_para_card(id_, a, b, lado, indice)
                ref.lados[lado].insert(indice, (passo[-1].card.id, trecho))
            else:
                passo = doc.mover_trecho_para_texto(id_, a, b, ini)
                ref.texto[ini:ini] = trecho
        elif op == "mover_card":
            card = ref.tirar(id_)
            indice = rnd.randint(0, len(ref.lados[lado]))
            passo = doc.mover_card(id_, lado, indice)
            ref.lados[lado].insert(indice, card)
        else:
            passo = doc.apagar_card(id_)
            ref.tirar(id_)

        assert bool(passo) == (ref.estado() != antes), op
        if passo:
            if op in ("mover_para_card", "mover_para_texto", "mover_card", "extrair_para_card",
                      "mover_trecho_para_texto"):
                assert caracteres(doc.estado) == caracteres(antes), op
            return op, ref.estado()


@pytest.mark.parametrize("semente", range(5))
def test_dez_mil_operacoes_desfeitas_e_refeitas(semente):
    rnd, doc = random.Random(semente), novo()
    estados, usadas = [doc.estado], Counter()
    for i in range(10_000):
        op, esperado = operacao_aleatoria(rnd, doc)
        assert doc.estado == esperado, (semente, i, op)
        assert doc.total_desfazer == i + 1, (semente, i, op)
        estados.append(doc.estado)
        usadas[op] += 1
    assert len(usadas) == 11                             # todos os tipos de operação foram testados
    for i in reversed(range(10_000)):
        assert doc.desfazer()
        assert doc.estado == estados[i], (semente, i)
    assert doc.estado == INICIAL and doc.desfazer() == ()
    for i in range(1, 10_001):
        assert doc.refazer()
        assert doc.estado == estados[i], (semente, i)
    assert doc.refazer() == ()


@pytest.mark.parametrize("semente", range(100, 105))
def test_dez_mil_acoes_misturando_digitacao_desfazer_e_refazer(semente):
    rnd, doc = random.Random(semente), novo()
    estados = [doc.estado]                               # estados[n] = estado com n passos para desfazer
    for i in range(10_000):
        sorteio, total, refazer = rnd.random(), doc.total_desfazer, doc.total_refazer
        if sorteio < 0.25:
            assert bool(doc.desfazer()) == (total > 0)
        elif sorteio < 0.40:
            assert bool(doc.refazer()) == (refazer > 0)
        elif sorteio < 0.45:
            doc.encerrar_digitacao()
        else:
            cards = doc.estado.esquerda + doc.estado.direita
            if sorteio < 0.55 and cards:
                card = rnd.choice(cards[:2])
                n = len(card.texto)
                inicio = rnd.choice([n, rnd.randint(0, n)])
                if n > 300:
                    passo = doc.editar_card(card.id, 0, n, "", digitacao=True)
                elif rnd.random() < 0.3 and inicio:
                    passo = doc.editar_card(card.id, inicio - 1, inicio, "", digitacao=True)
                else:
                    passo = doc.editar_card(card.id, inicio, inicio, rnd.choice(PEDACOS), digitacao=True)
                assert passo and doc.total_desfazer in (total, total + 1)
            elif sorteio < 0.75:
                _digitar(doc, rnd.choice([len(doc.estado.texto), rnd.randint(0, len(doc.estado.texto))]),
                         rnd.choice(PEDACOS))
                assert doc.total_desfazer in (total, total + 1)
            else:
                operacao_aleatoria(rnd, doc)
                assert doc.total_desfazer == total + 1
            assert doc.total_refazer == 0
            del estados[doc.total_desfazer:]
            estados.append(doc.estado)
        assert doc.estado == estados[doc.total_desfazer], (semente, i)
        assert doc.total_desfazer + doc.total_refazer == len(estados) - 1, (semente, i)
    while doc.desfazer():
        assert doc.estado == estados[doc.total_desfazer], semente
    assert doc.estado == INICIAL
    while doc.refazer():
        assert doc.estado == estados[doc.total_desfazer], semente
    assert doc.estado == estados[-1]


# ====================================================================== 3. mudança nova depois de desfazer

def test_mudanca_nova_descarta_so_o_caminho_de_refazer():
    doc = novo()
    doc.mover_para_card(0, 3, "direita", 0)
    primeiro = doc.estado
    doc.apagar_card("e1")
    doc.desfazer()
    doc.criar_card("esquerda", 0, "NOVO")
    com_novo = doc.estado
    assert doc.total_refazer == 0
    assert doc.refazer() == () and doc.estado == com_novo
    doc.desfazer()
    assert doc.estado == primeiro
    doc.desfazer()
    assert doc.estado == INICIAL


# ====================================================================== 4. recusas não alteram nada

INVALIDAS = {
    "início negativo": lambda x: x.substituir(-1, 2, "x"),
    "fim além do texto": lambda x: x.substituir(0, 999, "x"),
    "trecho invertido": lambda x: x.substituir(3, 1, "x"),
    "posição que não é inteira": lambda x: x.substituir(True, 2, "x"),
    "conteúdo que não é texto": lambda x: x.substituir(0, 1, None),
    "unicode inválido": lambda x: x.substituir(0, 1, "\ud83c", digitacao=True),
    "caractere que o Qt altera": lambda x: x.criar_card("direita", 0, "a\ufdd0b"),
    "mover trecho vazio": lambda x: x.mover_para_card(2, 2, "direita", 0),
    "mover só espaços": lambda x: x.mover_para_card(4, 5, "direita", 0),
    "mover para lado desconhecido": lambda x: x.mover_para_card(0, 2, "centro", 0),
    "mover para índice negativo": lambda x: x.mover_para_card(0, 2, "direita", -1),
    "mover para índice além do fim": lambda x: x.mover_para_card(0, 2, "direita", 2),
    "copiar trecho fora do texto": lambda x: x.copiar_para_card(0, 999, "direita", 0),
    "levar card inexistente ao texto": lambda x: x.mover_para_texto("nenhum", 0),
    "levar card para fora do texto": lambda x: x.mover_para_texto("e1", 999),
    "levar card para posição negativa": lambda x: x.mover_para_texto("e1", -1),
    "copiar card para fora do texto": lambda x: x.copiar_para_texto("e1", 999),
    "criar card vazio": lambda x: x.criar_card("direita", 0, " \n"),
    "editar card fora do texto": lambda x: x.editar_card("e1", 0, 999, "x"),
    "editar card em posição negativa": lambda x: x.editar_card("e1", -1, 1, "x"),
    "editar card com unicode inválido": lambda x: x.editar_card("e1", 0, 1, "\ud83c", digitacao=True),
    "extrair nada": lambda x: x.extrair_para_card("e1", 1, 1, "direita", 0),
    "extrair fora do card": lambda x: x.extrair_para_card("e1", 0, 999, "direita", 0),
    "extrair para lado desconhecido": lambda x: x.extrair_para_card("e1", 0, 1, "centro", 0),
    "extrair para índice inválido": lambda x: x.extrair_para_card("e1", 0, 2, "direita", 9),
    "extrair de card inexistente": lambda x: x.extrair_para_card("nenhum", 0, 1, "direita", 0),
    "levar trecho para fora do texto": lambda x: x.mover_trecho_para_texto("e1", 0, 1, 999),
    "editar card inexistente": lambda x: x.editar_card("nenhum", 0, 0, "x"),
    "reordenar além do fim": lambda x: x.mover_card("e1", "esquerda", 2),
    "mudar para lado desconhecido": lambda x: x.mover_card("e1", "centro", 0),
    "apagar card inexistente": lambda x: x.apagar_card("nenhum"),
}

SEM_EFEITO = {
    "texto igual": lambda x: x.substituir(0, 1, x.estado.texto[0]),
    "card igual": lambda x: x.editar_card("e1", 0, 2, "E1"),
    "mesmo lugar": lambda x: x.mover_card("e1", "esquerda", 0),
    "extrair tudo antes do próprio card": lambda x: x.extrair_para_card("e1", 0, 2, "esquerda", 0),
    "extrair tudo depois do próprio card": lambda x: x.extrair_para_card("e1", 0, 2, "esquerda", 1),
    "levar nada ao texto": lambda x: x.mover_trecho_para_texto("e1", 1, 1, 0),
}


def _com_desfazer_e_refazer() -> Documento:
    doc = novo()
    _digitar(doc, 3, "X")
    doc.apagar_card("d1")
    doc.desfazer()
    return doc


def _digitando() -> Documento:
    doc = novo()
    _digitar(doc, 3, "X")
    return doc


@pytest.mark.parametrize("preparar", [_com_desfazer_e_refazer, _digitando])
@pytest.mark.parametrize("nome", INVALIDAS)
def test_operacao_invalida_nao_altera_nada(nome, preparar):
    doc = preparar()
    antes = foto(doc)
    with pytest.raises(ErroOperacao):
        INVALIDAS[nome](doc)
    assert foto(doc) == antes


@pytest.mark.parametrize("preparar", [_com_desfazer_e_refazer, _digitando])
@pytest.mark.parametrize("nome", SEM_EFEITO)
def test_operacao_sem_efeito_nao_cria_passo_nem_apaga_o_refazer(nome, preparar):
    doc = preparar()
    antes = foto(doc)
    assert SEM_EFEITO[nome](doc) == ()
    assert foto(doc) == antes


def test_id_repetido_no_meio_do_movimento_nao_tira_o_texto():
    """O texto é tirado antes de o card entrar; se o card falhar, o texto precisa continuar no lugar."""
    doc = Documento(INICIAL, novo_id=lambda: "e1")
    antes = foto(doc)
    with pytest.raises(EstadoInconsistente):
        doc.mover_para_card(0, 3, "direita", 0)
    assert foto(doc) == antes


@pytest.mark.parametrize("acao", ["desfazer", "refazer"])
def test_falha_no_meio_de_desfazer_ou_refazer_nao_altera_nada(acao, monkeypatch):
    doc = novo()
    doc.mover_para_card(0, 3, "direita", 0)
    if acao == "refazer":
        doc.desfazer()
    antes = foto(doc)
    # Desfazer tira o card e devolve o texto; refazer tira o texto e cria o card. Falha sempre na segunda mudança.
    classe = d.TrocaTexto if acao == "desfazer" else d.InsereCard

    def falhar(*_):
        raise EstadoInconsistente("falha simulada")

    monkeypatch.setattr(classe, "aplicar", falhar)
    with pytest.raises(EstadoInconsistente):
        getattr(doc, acao)()
    assert foto(doc) == antes
    monkeypatch.undo()
    assert getattr(doc, acao)()


# ====================================================================== cores dos cards

from evr.aparencia import Cores  # noqa: E402
from evr.documento import TrocaCoresCard  # noqa: E402

LARANJA = Cores("#000000", "#ff8800", True)
BRANCO = Cores("#ffffff", "#000000")


def test_cores_do_card_por_perfil_desfazer_e_refazer():
    doc = Documento(Estado("x", (Card("e1", "A"),)))
    inicial = doc.estado
    doc.definir_cores_card("e1", "escuro", LARANJA)
    doc.definir_cores_card("e1", "claro", BRANCO)
    card = doc.estado.localizar("e1")[2]
    assert card.cores == (("claro", BRANCO), ("escuro", LARANJA))
    assert card.cores_em("escuro") == LARANJA and card.cores_em("outro") is None
    doc.definir_cores_card("e1", "escuro", None)
    assert doc.estado.localizar("e1")[2].cores == (("claro", BRANCO),)
    assert doc.total_desfazer == 3
    for _ in range(3):
        doc.desfazer()
    assert doc.estado == inicial
    for _ in range(3):
        doc.refazer()
    assert doc.estado.localizar("e1")[2].cores == (("claro", BRANCO),)


def test_cores_iguais_nao_criam_passo():
    doc = Documento(Estado("", (Card("e1", "A"),)))
    assert doc.definir_cores_card("e1", "escuro", None) == ()
    doc.definir_cores_card("e1", "escuro", LARANJA)
    assert doc.definir_cores_card("e1", "escuro", LARANJA) == ()
    assert doc.total_desfazer == 1


@pytest.mark.parametrize("args", [("x", "escuro", LARANJA), ("e1", "", LARANJA), ("e1", None, LARANJA),
                                  ("e1", "escuro", "#000000")])
def test_cores_invalidas_nao_mudam_nada(args):
    doc = Documento(Estado("", (Card("e1", "A"),)))
    with pytest.raises(ErroOperacao):
        doc.definir_cores_card(*args)
    assert doc.estado == Estado("", (Card("e1", "A"),)) and doc.total_desfazer == 0


def test_cores_acompanham_o_card_e_nao_o_trecho():
    doc = Documento(Estado("", (Card("e1", "ABC", (("escuro", LARANJA),)),)), novo_id=iter("nm").__next__)
    doc.editar_card("e1", 3, 3, "D")
    doc.mover_card("e1", "direita", 0)
    assert doc.estado.localizar("e1")[2] == Card("e1", "ABCD", (("escuro", LARANJA),))
    doc.extrair_para_card("e1", 0, 1, "esquerda", 0)
    assert doc.estado.localizar("n")[2].cores == ()          # o trecho tirado começa sem cores próprias
    doc.mover_para_texto("e1", 0)
    doc.desfazer()                                           # o card volta com as cores
    assert doc.estado.localizar("e1")[2].cores == (("escuro", LARANJA),)


def test_cores_mudadas_fora_de_ordem_sao_inconsistentes():
    estado = Estado("", (Card("e1", "A"),))
    with pytest.raises(EstadoInconsistente):
        TrocaCoresCard("e1", "escuro", LARANJA, None).aplicar(estado)


def test_documento_recusa_cores_malformadas():
    with pytest.raises(ErroOperacao):
        Documento(Estado("", (Card("e1", "A", (("escuro", LARANJA), ("claro", BRANCO))),)))
    with pytest.raises(ErroOperacao):
        Documento(Estado("", (Card("e1", "A", (("escuro", "#000000"),)),)))
