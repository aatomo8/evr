"""Testes "com interface" de docs/PROTOTIPO.md, com teclado, acentos e arraste simulados.

Não substituem o teste manual com teclado, método de entrada e mouse de verdade.
"""

import os
import random

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPoint, QPointF, QRect, QSize, Qt  # noqa: E402
from PySide6.QtGui import (QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent, QInputMethodEvent,  # noqa: E402
                           QTextCursor)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from evr import janela as j  # noqa: E402
from evr.arquivo import abrir as abrir_arquivo  # noqa: E402
from evr.arquivo import salvar  # noqa: E402
from evr.arrastar import ALTURA_IMAGEM, LARGURA_IMAGEM  # noqa: E402
from evr.documento import Card, Documento, Estado, TrocaTexto  # noqa: E402
from test_arquivo import DIFICEIS  # noqa: E402

# Para criar eventos de arraste simulados, o PySide6 só oferece construtores marcados como obsoletos.
pytestmark = pytest.mark.filterwarnings("ignore:Function. 'QDrag:DeprecationWarning")

CTRL, SHIFT, ALT = Qt.ControlModifier, Qt.ShiftModifier, Qt.AltModifier
INICIAL = Estado("abc def\nghi", (Card("e1", "E1"), Card("e2", "E2")), (Card("d1", "D1"),))


@pytest.fixture(scope="session")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    j.visual.carregar_fontes()
    return app


@pytest.fixture
def abrir(app):
    janelas = []

    def criar(estado: Estado = INICIAL, preferencias=None) -> j.Janela:
        janela = j.Janela(Documento(estado), preferencias)
        janelas.append(janela)
        janela.show()
        janela.activateWindow()
        QTest.qWaitForWindowActive(janela)
        janela.veio.setFocus()
        app.processEvents()
        conferir(janela)
        return janela

    yield criar
    for janela in janelas:
        janela.close()
        janela.deleteLater()
    app.processEvents()


def conferir(janela: j.Janela, durante_arraste: bool = False) -> None:
    """A tela, os cards e o documento mostram a mesma coisa."""
    estado = janela.documento.estado
    assert janela.veio.texto() == estado.texto == janela.veio.espelho
    assert janela.veio.formatos_da_tela(0, len(estado.texto)) == estado.formatos == janela.veio.espelho_formatos
    for lado in j.LADOS:
        vivo = getattr(janela, lado)
        assert [(r.property("id_card"), r.texto) for r in vivo.recortes] == [(c.id, c.texto) for c in estado.lado(lado)]
        assert all(r.campo.texto() == r.campo.espelho == r.texto for r in vivo.recortes)
        assert [r.campo.formatos_da_tela(0, len(r.texto)) for r in vivo.recortes] == \
            [c.formatos for c in estado.lado(lado)] == [r.campo.espelho_formatos for r in vivo.recortes]
        assert [vivo.itens.indexOf(r) for r in vivo.recortes] == list(range(len(vivo.recortes)))
        # Uma coluna sem cards desaparece, exceto durante um arraste.
        assert vivo.isVisible() == (durante_arraste or bool(estado.lado(lado)))


def selecionar(janela: j.Janela, inicio: int, fim: int | None = None) -> None:
    """Posições do documento."""
    texto, cursor = janela.veio.espelho, janela.veio.textCursor()
    cursor.setPosition(j.tamanho_qt(texto[:inicio]))
    cursor.setPosition(j.tamanho_qt(texto[:inicio if fim is None else fim]), QTextCursor.KeepAnchor)
    janela.veio.setTextCursor(cursor)
    janela.veio.setFocus()


def tecla(janela: j.Janela, codigo, modificadores=Qt.NoModifier) -> None:
    QTest.keyClick(QApplication.focusWidget() or janela, codigo, modificadores)
    QApplication.processEvents()


def digitar(janela: j.Janela, texto: str) -> None:
    QTest.keyClicks(janela.veio, texto)
    QApplication.processEvents()


def compor(janela: j.Janela, provisorio: str = "", confirmado: str = "") -> None:
    evento = QInputMethodEvent(provisorio, [])
    if confirmado:
        evento.setCommitString(confirmado)
    QApplication.sendEvent(janela.veio, evento)


def focar_card(janela: j.Janela, id_: str) -> None:
    janela._focar(id_)
    QApplication.processEvents()
    assert janela._card_em_foco() == id_


# ====================================================================== diferença e posições

@pytest.mark.parametrize("semente", range(3))
def test_diferenca_reconstroi_o_texto_e_respeita_o_cursor(semente):
    rnd = random.Random(semente)
    for _ in range(3_000):
        antes = "".join(rnd.choices("ab\n🎬", k=rnd.randint(0, 12)))
        inicio = rnd.randint(0, len(antes))
        fim = rnd.randint(inicio, len(antes))
        novo = "".join(rnd.choices("ab🎬", k=rnd.randint(0, 3)))
        depois = antes[:inicio] + novo + antes[fim:]
        a, b, trecho = j.diferenca(antes, depois, inicio + len(novo))
        assert antes[:a] + trecho + antes[b:] == depois
        if inicio == fim:                                # inserção: exatamente onde a pessoa digitou
            assert (a, b, trecho) == (inicio, fim, novo) or not novo
        elif not novo:                                   # exclusão: idem
            assert (a, b) == (inicio, fim)


def test_diferenca_usa_a_selecao_so_quando_o_resto_nao_mudou():
    assert j.diferenca("abbc", "abc", 2) == (2, 3, "")
    assert j.diferenca("abbc", "abc", 2, (1, 3)) == (1, 3, "b")
    assert j.diferenca("abbc", "xabbc", 1, (1, 3)) == (0, 0, "x")


def test_posicoes_com_emoji():
    texto = "a🎬b"
    assert [j.tamanho_qt(texto[:i]) for i in range(4)] == [0, 1, 3, 4]
    assert [j.posicao_documento(texto, i) for i in (0, 1, 3, 4)] == [0, 1, 2, 3]


# ====================================================================== 1. digitar, colar, recortar e acentos

def test_digitar_e_um_passo_mesmo_com_letras_repetidas(abrir):
    janela = abrir(Estado("aaa"))
    selecionar(janela, 1)
    digitar(janela, "aaba")
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("aaabaaa", 1)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == "aaa"


@pytest.mark.parametrize("escrito", ["bx", "b", "bb", "xb"])
def test_digitar_sobre_a_selecao_e_um_so_passo_mesmo_com_letras_iguais(abrir, escrito):
    janela = abrir(Estado("abbbc"))
    selecionar(janela, 4)
    tecla(janela, Qt.Key_Backspace)                      # exclusão vizinha: não pode se juntar à próxima ação
    selecionar(janela, 1, 3)
    digitar(janela, escrito)
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == (f"a{escrito}c", 2)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == "abbc"


def test_apagar_uma_selecao_nao_se_junta_a_exclusao_anterior(abrir):
    janela = abrir(Estado("abcd"))
    selecionar(janela, 4)
    tecla(janela, Qt.Key_Backspace)
    selecionar(janela, 1, 3)
    tecla(janela, Qt.Key_Backspace)
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("a", 2)


def test_alt_com_acao_desativada_nao_altera_o_texto(abrir):
    janela = abrir()
    selecionar(janela, 3)
    for codigo in (Qt.Key_1, Qt.Key_2, Qt.Key_Return, Qt.Key_Delete):
        tecla(janela, codigo, ALT)
    conferir(janela)
    assert janela.documento.estado == INICIAL


def test_backspace_e_delete_continuos_sao_um_passo_cada(abrir):
    janela = abrir(Estado("aaaaaa"))
    selecionar(janela, 3)
    tecla(janela, Qt.Key_Backspace)
    tecla(janela, Qt.Key_Backspace)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("aaaa", 1)
    tecla(janela, Qt.Key_Right)
    tecla(janela, Qt.Key_Delete)
    tecla(janela, Qt.Key_Delete)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("aa", 2)
    conferir(janela)


@pytest.mark.parametrize("separar", [
    lambda jan: (tecla(jan, Qt.Key_Left), tecla(jan, Qt.Key_Right)),
    lambda jan: QTest.mouseClick(jan.veio.viewport(), Qt.LeftButton, Qt.NoModifier,
                                 jan.veio.cursorRect().center()),
    lambda jan: QTest.qWait(j.PAUSA_MS + 200),
], ids=["cursor vai e volta", "clique no mesmo lugar", "pausa"])
def test_cursor_clique_e_pausa_comecam_outro_passo(abrir, separar):
    janela = abrir(Estado())
    digitar(janela, "ab")
    separar(janela)
    selecionar(janela, 2)
    digitar(janela, "cd")
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("abcd", 2)


@pytest.mark.parametrize("modificador", [Qt.NoModifier, SHIFT])
def test_enter_e_shift_enter_criam_a_mesma_quebra(abrir, modificador):
    janela = abrir(Estado("ab"))
    selecionar(janela, 1)
    tecla(janela, Qt.Key_Return, modificador)
    conferir(janela)
    assert janela.documento.estado.texto == "a\nb"
    assert " " not in janela.veio.document().toRawText()


def test_copiar_recortar_e_colar_preservam_o_texto(abrir):
    trecho = " 🎬 é\n\nfim "
    janela = abrir(Estado(f"A{trecho}B"))
    selecionar(janela, 1, 1 + len(trecho))
    tecla(janela, Qt.Key_X, CTRL)
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("AB", 1)
    selecionar(janela, 0, 1)
    tecla(janela, Qt.Key_V, CTRL)                        # substitui a seleção em um só passo
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == (f"{trecho}B", 2)
    tecla(janela, Qt.Key_Z, CTRL)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == f"A{trecho}B"


def test_colar_usa_so_o_texto_e_avisa_quando_recusa(abrir):
    janela = abrir(Estado("ab"))
    dados = QMimeData()
    dados.setHtml("<b>negrito</b>")
    dados.setText("x\r\ny")
    selecionar(janela, 1)
    janela.veio.insertFromMimeData(dados)
    conferir(janela)
    assert janela.documento.estado.texto == "ax\nyb"
    antes = janela.documento.estado
    dados.setText("p﷐q")
    janela.veio.insertFromMimeData(dados)
    conferir(janela)
    assert janela.documento.estado == antes and "Nada foi colado" in janela.mensagem


def test_acento_so_entra_no_historico_quando_confirmado(abrir):
    janela = abrir(Estado("ab"))
    selecionar(janela, 1)
    digitar(janela, "x")
    compor(janela, "´")
    assert janela.veio.compondo
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("axb", 1)
    compor(janela, confirmado="á")
    digitar(janela, "y")
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("axáyb", 1)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == "ab"


def test_acento_sobre_uma_selecao_e_um_so_passo(abrir):
    janela = abrir(Estado("abc"))
    selecionar(janela, 0, 2)
    compor(janela, "´")
    assert janela.documento.estado.texto == "abc"
    compor(janela, confirmado="é")
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("éc", 1)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == "abc"


def test_acento_cancelado_deixa_a_tela_igual_ao_documento(abrir):
    janela = abrir(Estado("abc"))
    selecionar(janela, 1)
    compor(janela, "´")
    compor(janela)
    conferir(janela)
    assert (janela.documento.estado.texto, janela.documento.total_desfazer) == ("abc", 0)
    selecionar(janela, 0, 2)
    compor(janela, "´")
    compor(janela)                                       # o Qt apagou a seleção: isso precisa poder ser desfeito
    conferir(janela)
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado.texto == "abc"


@pytest.mark.parametrize("acao", ["desfazer", "refazer", "guardar"])
def test_nada_muda_durante_a_composicao(abrir, acao):
    janela = abrir()
    selecionar(janela, 0)
    digitar(janela, "x")
    if acao == "refazer":
        janela.desfazer()
    antes = janela.documento.estado, janela.documento.total_desfazer, janela.documento.total_refazer
    compor(janela, "´")
    {"desfazer": janela.desfazer, "refazer": janela.refazer, "guardar": lambda: janela._guardar("direita")}[acao]()
    assert janela.veio.compondo and "Termine o acento" in janela.mensagem
    assert (janela.documento.estado, janela.documento.total_desfazer, janela.documento.total_refazer) == antes
    compor(janela, confirmado="á")
    conferir(janela)
    assert "á" in janela.documento.estado.texto


def test_sair_do_texto_durante_a_composicao_nao_perde_a_sincronia(abrir):
    janela = abrir()
    selecionar(janela, 0)
    compor(janela, "´")
    janela._focar("e1")
    QApplication.processEvents()
    if janela.veio.compondo:                             # alguns sistemas mantêm o acento até ele terminar
        compor(janela)
    conferir(janela)
    selecionar(janela, 0)
    digitar(janela, "x")
    conferir(janela)
    assert janela.documento.estado.texto.startswith("x")


@pytest.mark.parametrize("nome", DIFICEIS)
def test_texto_dificil_passa_pela_tela_sem_mudar(abrir, nome):
    texto = DIFICEIS[nome]
    janela = abrir(Estado(texto, (Card("c", texto or "x"),)))
    for posicao in (0, len(texto)):
        focar_card(janela, "c")
        selecionar(janela, posicao)
        janela._focar("c")
        janela._para_texto(copiar=True)
        conferir(janela)
    while janela.documento.total_desfazer:
        janela.desfazer()
        conferir(janela)
    assert janela.documento.estado.texto == texto
    while janela.documento.total_refazer:
        janela.refazer()
        conferir(janela)


# ====================================================================== 2 e 4. mover

@pytest.mark.parametrize("como", ["atalho", "botão da seleção", "menu"])
@pytest.mark.parametrize("lado", ["esquerda", "direita"])
def test_guardar_um_trecho_e_um_so_passo(abrir, lado, como):
    janela = abrir()
    indice = j.LADOS.index(lado)
    selecionar(janela, 3, 8)
    if como == "atalho":
        tecla(janela, (Qt.Key_1, Qt.Key_2)[indice], ALT)
    elif como == "menu":
        janela.acoes_lado[indice].trigger()
    else:
        QTest.mouseClick(janela.veio.barra.findChild(QPushButton, f"guardar_{lado}"), Qt.LeftButton)
    conferir(janela)
    assert janela.documento.estado.texto == "abcghi"
    assert janela.documento.estado.lado(lado)[0].texto == " def\n"
    assert janela.documento.total_desfazer == 1
    assert janela.veio.hasFocus() and janela.veio.posicao() == 3
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado == INICIAL


def test_copiar_um_trecho_mantem_o_texto(abrir):
    janela = abrir()
    selecionar(janela, 0, 3)
    tecla(janela, Qt.Key_2, ALT | SHIFT)
    conferir(janela)
    assert janela.documento.estado.texto == INICIAL.texto
    assert janela.documento.estado.direita[0].texto == "abc"


@pytest.mark.parametrize("copiar", [False, True])
def test_levar_o_card_ao_cursor_e_desfazer_depois_de_digitar(abrir, copiar):
    janela = abrir()
    selecionar(janela, 4)
    focar_card(janela, "e1")
    tecla(janela, Qt.Key_Return, ALT | SHIFT if copiar else ALT)
    conferir(janela)
    movido = janela.documento.estado
    assert movido.texto == "abc E1def\nghi"
    assert ("e1" in [c.id for c in movido.esquerda]) == copiar
    assert janela.veio.hasFocus() and janela.veio.posicao() == 6
    digitar(janela, "xy")
    tecla(janela, Qt.Key_Z, CTRL)                        # só a digitação
    conferir(janela)
    assert janela.documento.estado == movido
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado == INICIAL


def test_mudar_de_ordem_de_lado_e_apagar_mantem_o_foco(abrir):
    janela = abrir()
    focar_card(janela, "e1")
    tecla(janela, Qt.Key_Down, ALT)
    assert [c.id for c in janela.documento.estado.esquerda] == ["e2", "e1"]
    tecla(janela, Qt.Key_Down, ALT)                      # já é o último: nada muda
    assert janela.documento.total_desfazer == 1
    tecla(janela, Qt.Key_Up, ALT)
    tecla(janela, Qt.Key_2, ALT)
    conferir(janela)
    assert janela.documento.estado.direita[0].id == "e1" and janela._card_em_foco() == "e1"
    tecla(janela, Qt.Key_Delete, ALT)
    conferir(janela)
    assert janela.veio.hasFocus()
    for _ in range(4):
        tecla(janela, Qt.Key_Z, CTRL)
        conferir(janela)
    assert janela.documento.estado == INICIAL


def test_so_espacos_ou_nada_selecionado_nao_muda_nada(abrir):
    janela = abrir()
    selecionar(janela, 3)
    assert not janela.acoes_lado[0].isEnabled()
    tecla(janela, Qt.Key_1, ALT)
    selecionar(janela, 3, 4)
    tecla(janela, Qt.Key_1, ALT)
    conferir(janela)
    assert janela.documento.estado == INICIAL and janela.documento.total_desfazer == 0


# ====================================================================== 5 e 6. desfazer, refazer e cursor

@pytest.mark.parametrize("foco", ["texto", "card"])
@pytest.mark.parametrize("como", ["atalho", "menu"])
def test_desfazer_e_refazer_com_foco_no_texto_ou_no_card(abrir, foco, como):
    janela = abrir()
    selecionar(janela, 0, 3)
    janela._guardar("direita")
    depois = janela.documento.estado
    for teclas in ((Qt.Key_Z, CTRL | SHIFT), (Qt.Key_Y, CTRL)):
        if foco == "card":
            focar_card(janela, "e1")
        tecla(janela, Qt.Key_Z, CTRL) if como == "atalho" else janela.acao_desfazer.trigger()
        conferir(janela)
        assert janela.documento.estado == INICIAL
        tecla(janela, *teclas) if como == "atalho" else janela.acao_refazer.trigger()
        conferir(janela)
        assert janela.documento.estado == depois


def test_cursor_fica_no_fim_da_mudanca_mesmo_com_emoji(abrir):
    janela = abrir(Estado("🎬ab🎬cd"))
    selecionar(janela, 1, 4)
    janela._guardar("direita")
    assert janela.veio.posicao() == 1
    selecionar(janela, 3)
    janela.desfazer()
    conferir(janela)
    assert janela.veio.posicao() == 4
    janela.refazer()
    assert janela.veio.posicao() == 1


def test_menu_habilita_so_o_que_pode_ser_feito(abrir):
    janela = abrir()
    assert not janela.acao_desfazer.isEnabled() and not janela.acao_refazer.isEnabled()
    digitar(janela, "x")
    assert janela.acao_desfazer.isEnabled()
    janela.desfazer()
    assert not janela.acao_desfazer.isEnabled() and janela.acao_refazer.isEnabled()
    focar_card(janela, "e1")
    assert all(a.isEnabled() for a in janela.acoes_card + janela.acoes_lado)
    assert not any(a.isEnabled() for a in janela.acoes_copiar_lado)


def test_tela_diferente_do_documento_e_restaurada(abrir):
    janela = abrir()
    janela.veio._aplicando = True                        # simula uma mudança que não chegou ao documento
    janela.veio.textCursor().insertText("PERDIDO")
    janela.veio._aplicando = False
    selecionar(janela, 0, 3)
    janela._guardar("direita")
    conferir(janela)
    assert "PERDIDO" not in janela.veio.texto()


def test_trocar_o_tema_nao_muda_o_documento(abrir):
    janela = abrir()
    digitar(janela, "x")
    antes = janela.documento.estado, janela.documento.total_desfazer
    janela.acoes_tema["claro"].trigger()
    conferir(janela)
    selecionar(janela, 0, 3)
    assert (janela.documento.estado, janela.documento.total_desfazer) == antes
    janela._guardar("direita")
    assert janela.direita.recortes[0].tema is j.visual.CLARO


class SistemaFalso:
    def __init__(self, cor):
        self.cor = cor

    def colorScheme(self):
        return self.cor


def simular_sistema(monkeypatch, cor) -> None:
    real = j.visual.QGuiApplication

    class Falso:
        styleHints = staticmethod(lambda: SistemaFalso(cor))

    monkeypatch.setattr(j.visual, "QGuiApplication", Falso if cor is not None else real)


def marcadas(janela: j.Janela) -> list[str]:
    return [nome for nome, acao in janela.acoes_tema.items() if acao.isChecked()]


def test_abre_no_escuro_com_as_tres_opcoes_no_submenu(abrir):
    janela = abrir()
    assert janela.tema is j.visual.ESCURO and marcadas(janela) == ["escuro"]
    exibir = next(a.menu() for a in janela.layout().menuBar().actions() if a.text() == "E&xibir")
    cor = next(a.menu() for a in exibir.actions() if a.menu())
    assert cor.title() == "&Cor do tema"
    assert [a.text().replace("&", "") for a in cor.actions()] == [
        "Claro", "Sistema", "Escuro", "", "Próximo perfil", "Editar cores do perfil…", "Novo perfil…", "Excluir perfil"]
    assert not janela.acao_excluir_perfil.isEnabled()


@pytest.mark.parametrize("cor, esperado", [
    (Qt.ColorScheme.Light, "CLARO"), (Qt.ColorScheme.Dark, "ESCURO"), (Qt.ColorScheme.Unknown, "ESCURO")])
def test_cada_opcao_de_tema(abrir, monkeypatch, cor, esperado):
    janela = abrir()
    simular_sistema(monkeypatch, cor)
    for escolha, tema in (("claro", "CLARO"), ("sistema", esperado), ("escuro", "ESCURO"), ("sistema", esperado)):
        janela.acoes_tema[escolha].trigger()
        assert janela.tema is getattr(j.visual, tema) and marcadas(janela) == [escolha]
        assert janela.divisor.tema is janela.veio.tema is janela.tema
        assert all(r.tema is janela.tema for r in janela.esquerda.recortes + janela.direita.recortes)
    conferir(janela)


def test_mudanca_do_sistema_so_vale_na_opcao_sistema(abrir, monkeypatch, app):
    janela = abrir()
    avisar = app.styleHints().colorSchemeChanged.emit
    for escolha, com_claro in (("escuro", "ESCURO"), ("claro", "CLARO"), ("sistema", "CLARO")):
        janela.acoes_tema[escolha].trigger()
        for cor, tema in ((Qt.ColorScheme.Light, com_claro),
                          (Qt.ColorScheme.Dark, "ESCURO" if escolha == "sistema" else com_claro)):
            simular_sistema(monkeypatch, cor)
            avisar(cor)
            assert janela.tema is getattr(j.visual, tema), (escolha, cor)
            assert marcadas(janela) == [escolha]


# ====================================================================== editar o texto dos cards

def campo(janela: j.Janela, id_: str) -> j.CampoEditavel:
    return (janela.esquerda.recorte(id_) or janela.direita.recorte(id_)).campo


def selecionar_no_card(janela: j.Janela, id_: str, inicio: int, fim: int | None = None) -> j.CampoEditavel:
    editor = campo(janela, id_)
    cursor = editor.textCursor()
    cursor.setPosition(j.tamanho_qt(editor.espelho[:inicio]))
    cursor.setPosition(j.tamanho_qt(editor.espelho[:inicio if fim is None else fim]), QTextCursor.KeepAnchor)
    editor.setTextCursor(cursor)
    focar_card(janela, id_)
    return editor


def texto_do_card(janela: j.Janela, id_: str) -> str:
    return janela.documento.estado.localizar(id_)[2].texto


def compor_em(editor, provisorio: str = "", confirmado: str = "") -> None:
    evento = QInputMethodEvent(provisorio, [])
    if confirmado:
        evento.setCommitString(confirmado)
    QApplication.sendEvent(editor, evento)


def test_digitar_no_card_e_um_passo_e_mantem_foco_e_cursor(abrir):
    janela = abrir(Estado("x", (Card("c", "aa🎬aa"),)))
    editor = selecionar_no_card(janela, "c", 4)
    QTest.keyClicks(editor, "aba")
    conferir(janela)
    assert (texto_do_card(janela, "c"), janela.documento.total_desfazer) == ("aa🎬aabaa", 1)
    assert campo(janela, "c") is editor and editor.hasFocus() and editor.posicao() == 7
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert texto_do_card(janela, "c") == "aa🎬aa" and editor.hasFocus() and editor.posicao() == 4
    tecla(janela, Qt.Key_Y, CTRL)
    conferir(janela)
    assert texto_do_card(janela, "c") == "aa🎬aabaa"


def test_roteiro_e_cards_tem_um_so_historico(abrir):
    janela = abrir()
    estados = [janela.documento.estado]
    selecionar(janela, 0)
    digitar(janela, "a")
    estados.append(janela.documento.estado)
    QTest.keyClicks(selecionar_no_card(janela, "e1", 2), "b")
    estados.append(janela.documento.estado)
    QTest.keyClicks(selecionar_no_card(janela, "d1", 2), "c")
    estados.append(janela.documento.estado)
    focar_card(janela, "e1")
    tecla(janela, Qt.Key_2, ALT)
    estados.append(janela.documento.estado)
    QTest.keyClicks(selecionar_no_card(janela, "e1", 3), "d")
    estados.append(janela.documento.estado)
    assert janela.documento.total_desfazer == 5
    for estado in reversed(estados[:-1]):
        tecla(janela, Qt.Key_Z, CTRL)
        conferir(janela)
        assert janela.documento.estado == estado
    for estado in estados[1:]:
        tecla(janela, Qt.Key_Z, CTRL | SHIFT)
        conferir(janela)
        assert janela.documento.estado == estado


def test_card_esvaziado_continua_existindo(abrir):
    janela = abrir()
    selecionar_no_card(janela, "d1", 0, 2)
    tecla(janela, Qt.Key_Backspace)
    conferir(janela)
    assert texto_do_card(janela, "d1") == "" and janela._card_em_foco() == "d1"
    QTest.keyClicks(campo(janela, "d1"), "novo")
    conferir(janela)
    assert (texto_do_card(janela, "d1"), janela.documento.total_desfazer) == ("novo", 2)
    tecla(janela, Qt.Key_Z, CTRL)
    tecla(janela, Qt.Key_Z, CTRL)
    conferir(janela)
    assert janela.documento.estado == INICIAL


def test_acento_no_card_sobre_selecao_e_um_passo_e_bloqueia_as_acoes(abrir):
    janela = abrir(Estado("abc", (Card("c", "xyz"),)))
    editor = selecionar_no_card(janela, "c", 0, 2)
    compor_em(editor, "´")
    assert texto_do_card(janela, "c") == "xyz"
    janela._fazer_arrasto = lambda _drag: pytest.fail("o arraste não devia começar")
    for acao in (janela.desfazer, janela._apagar, lambda: janela._para_lado("direita"),
                 lambda: janela._para_texto(copiar=False)):
        acao()
        assert editor.compondo and "Termine o acento" in janela.mensagem
    janela._arrastar_card("c")
    assert not janela.recebendo and janela.documento.total_desfazer == 0
    compor_em(editor, confirmado="é")
    conferir(janela)
    assert (texto_do_card(janela, "c"), janela.documento.total_desfazer) == ("éz", 1)
    janela.desfazer()
    conferir(janela)
    assert texto_do_card(janela, "c") == "xyz"


@pytest.mark.parametrize("nome", DIFICEIS)
def test_texto_dificil_no_card_passa_pela_tela_sem_mudar(abrir, nome):
    texto = DIFICEIS[nome]
    janela = abrir(Estado("x", (Card("c", texto), Card("outro", "ab"))))
    conferir(janela)
    janela._executar(lambda: janela.documento.editar_card("outro", 1, 1, texto))
    conferir(janela)
    assert texto_do_card(janela, "outro") == f"a{texto}b"
    janela._executar(lambda: janela.documento.editar_card("outro", 0, 1, ""))
    conferir(janela)
    while janela.documento.total_desfazer:
        janela.desfazer()
        conferir(janela)


def test_recortar_do_card_e_colar_no_roteiro_e_em_outro_card(abrir):
    trecho = "\u00a0🎬 e\u0301\n"
    janela = abrir(Estado("ab", (Card("c", f"A{trecho}B"), Card("d", "xy"))))
    selecionar_no_card(janela, "c", 1, 1 + len(trecho))
    tecla(janela, Qt.Key_X, CTRL)
    assert texto_do_card(janela, "c") == "AB"
    selecionar_no_card(janela, "d", 1)
    tecla(janela, Qt.Key_V, CTRL)
    assert texto_do_card(janela, "d") == f"x{trecho}y"
    selecionar(janela, 1)
    tecla(janela, Qt.Key_V, CTRL)
    conferir(janela)
    assert janela.documento.estado.texto == f"a{trecho}b" and janela.documento.total_desfazer == 3


def test_atalhos_do_card_funcionam_durante_a_edicao_sem_digitar_nada(abrir):
    janela = abrir()
    QTest.keyClicks(selecionar_no_card(janela, "e1", 2), "x")
    tecla(janela, Qt.Key_Down, ALT)
    tecla(janela, Qt.Key_2, ALT)
    tecla(janela, Qt.Key_2, ALT)                         # já está na direita
    conferir(janela)
    assert texto_do_card(janela, "e1") == "E1x" and janela._card_em_foco() == "e1"
    selecionar(janela, 0)
    focar_card(janela, "e1")
    tecla(janela, Qt.Key_Return, ALT)
    conferir(janela)
    assert janela.documento.estado.texto == "E1x" + INICIAL.texto


def test_tab_sai_do_card_sem_digitar(abrir):
    janela = abrir()
    selecionar_no_card(janela, "e1", 2)
    tecla(janela, Qt.Key_Tab)
    conferir(janela)
    assert janela._card_em_foco() != "e1" and janela.documento.total_desfazer == 0


@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL, ALT])
def test_puxar_a_selecao_do_card_comeca_o_nosso_arraste(abrir, monkeypatch, modificador):
    janela = abrir(Estado("x", (Card("c", "palavra " * 5),)))
    editor, vezes = selecionar_no_card(janela, "c", 0, 12), []
    editor.ao_arrastar = lambda: vezes.append(editor.trecho())
    monkeypatch.setattr(editor, "createMimeDataFromSelection", lambda: pytest.fail("arraste do Qt"))
    vp, ponto = editor.viewport(), QPoint(20, 8)
    QTest.mousePress(vp, Qt.LeftButton, modificador, ponto)
    for x in (40, 80, 120):
        QTest.mouseMove(vp, QPoint(x, 8))
    QTest.mouseRelease(vp, Qt.LeftButton, modificador, QPoint(120, 8))
    conferir(janela)
    assert vezes == [(0, 12)] and janela.documento.total_desfazer == 0


def tudo_visivel(editor: j.CampoEditavel) -> bool:
    return editor.verticalScrollBar().maximum() == 0 and editor.verticalScrollBar().value() == 0


def test_card_cresce_ate_nove_linhas_e_depois_rola(abrir):
    janela = abrir(Estado("x", (Card("c", "1"),)))
    editor, recorte = selecionar_no_card(janela, "c", 1), janela.esquerda.recortes[0]
    alturas = [recorte.height()]
    for linha in range(2, 13):
        tecla(janela, Qt.Key_Return)                     # inclui o card que termina em uma linha vazia
        if linha <= 9:
            assert tudo_visivel(editor), linha
        QTest.keyClicks(editor, str(linha))
        QApplication.processEvents()
        alturas.append(recorte.height())
        assert editor.viewport().rect().intersects(editor.cursorRect()), linha
        if linha <= 9:
            assert tudo_visivel(editor) and not recorte.botao.isVisible(), linha
            assert alturas[-1] > alturas[-2]
        else:
            assert editor.verticalScrollBar().maximum() > 0 and recorte.botao.isVisible()
    conferir(janela)
    assert alturas[9] == alturas[10] == alturas[11]
    while janela.documento.total_desfazer:
        janela.desfazer()
    QApplication.processEvents()
    conferir(janela)
    assert recorte.height() == alturas[0] and not recorte.botao.isVisible()


def cursor_na_tela(janela: j.Janela, id_: str) -> bool:
    editor, lista = campo(janela, id_), janela.esquerda.rolagem.viewport()
    return lista.rect().contains(editor.viewport().mapTo(lista, editor.cursorRect().center()))


def test_o_cursor_continua_na_tela_ao_escrever_e_ao_desfazer(abrir):
    janela = abrir(Estado("x", tuple(Card(f"c{i}", "linha\n" * 3 + "fim") for i in range(12))))
    barra = janela.esquerda.rolagem.verticalScrollBar()
    barra.setValue(barra.maximum())
    editor = selecionar_no_card(janela, "c11", len("linha\n" * 3 + "fim"))
    for _ in range(4):
        tecla(janela, Qt.Key_Return)
        QTest.keyClicks(editor, "x")
        QApplication.processEvents()
        assert cursor_na_tela(janela, "c11")
    janela.veio.setFocus()
    barra.setValue(0)
    janela.desfazer()
    QApplication.processEvents()
    assert cursor_na_tela(janela, "c11") and janela.veio.hasFocus()


def test_editar_um_card_ampliado_mantem_o_tamanho(abrir):
    janela = abrir(Estado("x", (Card("c", "linha\n" * 200),)))
    recorte = janela.esquerda.recortes[0]
    recorte.botao.click()
    QApplication.processEvents()
    altura = recorte.height()
    QTest.keyClicks(selecionar_no_card(janela, "c", 3), "abc")
    QApplication.processEvents()
    conferir(janela)
    assert recorte.height() == altura and recorte.botao.text() == "Reduzir"


def test_tela_do_card_diferente_do_documento_e_restaurada(abrir):
    janela = abrir()
    editor = selecionar_no_card(janela, "e1", 2)
    editor._aplicando = True                             # simula uma mudança que não chegou ao documento
    editor.textCursor().insertText("PERDIDO")
    editor._aplicando = False
    tecla(janela, Qt.Key_Down, ALT)                      # continua na mesma coluna: o campo é o mesmo
    conferir(janela)
    assert campo(janela, "e1") is editor and texto_do_card(janela, "e1") == "E1"


# ====================================================================== tirar um trecho do card

COM_TRECHO = Estado("abc def", (Card("c", "🎬um dois três"), Card("e", "E")), (Card("d", "D"),))


def arrastar_trecho_do_card(janela: j.Janela, durante, inicio: int = 4, fim: int = 9, id_: str = "c") -> None:
    editor = selecionar_no_card(janela, id_, inicio, fim)
    arrastar_com(janela, lambda: editor.ao_arrastar(), durante)


@pytest.mark.parametrize("lado, indice", [("esquerda", 0), ("esquerda", 1), ("esquerda", 2), ("direita", 0),
                                          ("direita", 1)])
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_um_trecho_para_fora_do_card_cria_outro(abrir, lado, indice, modificador):
    janela = abrir(COM_TRECHO)

    def durante(dados):
        coluna = getattr(janela, lado)
        QApplication.processEvents()
        ponto = ponto_na_coluna(janela, lado, indice)
        if lado == "esquerda" and indice < 2:            # no vão entre os cards, fora do card de origem
            ponto.setY(ponto.y() + (-2 if indice == 0 else -6))
        assert passar(coluna, ponto, dados, modificador) and coluna.alvo
        assert soltar(coluna, ponto, dados, modificador) == (Qt.CopyAction if modificador else Qt.MoveAction)

    arrastar_trecho_do_card(janela, durante)
    estado = janela.documento.estado
    assert estado.lado(lado)[indice].texto == "dois "
    assert texto_do_card(janela, "c") == ("🎬um dois três" if modificador else "🎬um três")
    assert janela.documento.total_desfazer == 1 and janela._card_em_foco() == estado.lado(lado)[indice].id
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado == COM_TRECHO
    janela.refazer()
    conferir(janela)
    assert janela.documento.estado == estado


@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_soltar_no_proprio_card_nao_faz_nada_mas_o_arraste_continua(abrir, modificador):
    janela = abrir(COM_TRECHO)

    def durante(dados):
        coluna, recorte = janela.esquerda, janela.esquerda.recorte("c")
        dentro = recorte.mapTo(coluna, recorte.rect().center())
        entrar = QDragEnterEvent(dentro, ACOES, dados, Qt.LeftButton, modificador)
        QApplication.sendEvent(coluna, entrar)
        assert entrar.isAccepted() and not coluna.alvo   # senão, o Qt não enviaria os movimentos seguintes
        assert not passar(coluna, dentro, dados, modificador) and not coluna.marca.isVisible()
        assert soltar(coluna, dentro, dados, modificador) == Qt.IgnoreAction
        fora = ponto_na_coluna(janela, "esquerda", 2)
        assert passar(coluna, fora, dados, modificador) and coluna.alvo
        assert not passar(coluna, dentro, dados, modificador) and not coluna.alvo

    arrastar_trecho_do_card(janela, durante)
    assert janela.documento.estado == COM_TRECHO and janela.documento.total_desfazer == 0


@pytest.mark.parametrize("posicao", [0, 3, 7])
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_um_trecho_do_card_para_o_roteiro(abrir, posicao, modificador):
    janela = abrir(COM_TRECHO)
    arrastar_trecho_do_card(janela, ate_o_texto(janela, posicao, modificador))
    assert janela.documento.estado.texto == COM_TRECHO.texto[:posicao] + "dois " + COM_TRECHO.texto[posicao:]
    assert texto_do_card(janela, "c") == ("🎬um dois três" if modificador else "🎬um três")
    assert janela.veio.hasFocus() and janela.veio.posicao() == posicao + 5
    assert janela.documento.total_desfazer == 1
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado == COM_TRECHO


def test_arrastar_o_texto_inteiro_move_o_card_e_nao_deixa_outro_vazio(abrir):
    janela = abrir(COM_TRECHO)
    total = len(COM_TRECHO.esquerda[0].texto)
    arrastar_trecho_do_card(janela, ate_a_coluna(janela, "direita", 1), 0, total)
    assert [c.id for c in janela.documento.estado.direita] == ["d", "c"]
    arrastar_trecho_do_card(janela, ate_o_texto(janela, 0), 0, total)
    assert [c.id for c in janela.documento.estado.direita] == ["d"]
    assert janela.documento.estado.texto == "🎬um dois três" + COM_TRECHO.texto


def test_so_espacos_do_card_nao_viram_outro(abrir):
    janela = abrir(COM_TRECHO)
    arrastar_trecho_do_card(janela, ate_a_coluna(janela, "direita", 0), 3, 4)
    assert janela.documento.estado == COM_TRECHO and "algum texto" in janela.mensagem


@pytest.mark.parametrize("codigo, modificadores, esquerda, direita, texto", [
    (Qt.Key_1, ALT, ["🎬um três", "dois ", "E"], ["D"], "abc def"),
    (Qt.Key_2, ALT, ["🎬um três", "E"], ["dois ", "D"], "abc def"),
    (Qt.Key_1, ALT | SHIFT, ["🎬um dois três", "dois ", "E"], ["D"], "abc def"),
    (Qt.Key_2, ALT | SHIFT, ["🎬um dois três", "E"], ["dois ", "D"], "abc def"),
    (Qt.Key_Return, ALT, ["🎬um três", "E"], ["D"], "abcdois  def"),
    (Qt.Key_Return, ALT | SHIFT, ["🎬um dois três", "E"], ["D"], "abcdois  def"),
])
def test_com_um_trecho_selecionado_o_teclado_age_so_nele(abrir, codigo, modificadores, esquerda, direita, texto):
    janela = abrir(COM_TRECHO)
    selecionar(janela, 3)
    selecionar_no_card(janela, "c", 4, 9)
    assert all(a.isEnabled() for a in janela.acoes_copiar_lado)
    tecla(janela, codigo, modificadores)
    conferir(janela)
    estado = janela.documento.estado
    assert ([c.texto for c in estado.esquerda], [c.texto for c in estado.direita], estado.texto) \
        == (esquerda, direita, texto)
    assert janela.documento.total_desfazer == 1
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado == COM_TRECHO


# ====================================================================== sem Markdown: as marcas são texto comum

MARCAS = ["# Título", "## Cards", "# Cards", "* item", "- item", "1. item", "> citação", "**forte** e _leve_",
          "`código`", "[texto](endereço)", "---", "::: ID", ":::", "<!-- nota -->", "+++", "\\# Cards"]


def sem_formatacao(editor) -> bool:
    """Nenhum parágrafo virou título, lista ou citação, e todas as letras têm o mesmo formato."""
    bloco, letras = editor.document().begin(), set()
    while bloco.isValid():
        formato = bloco.blockFormat()
        if bloco.textList() or formato.headingLevel() or formato.indent() or formato.hasProperty(
                j.QTextBlockFormat.Property.BlockQuoteLevel):
            return False
        it = bloco.begin()
        while not it.atEnd():
            f = it.fragment().charFormat()
            letras.add((f.fontWeight(), f.fontItalic(), f.fontPointSize(), f.isAnchor()))
            it += 1
        bloco = bloco.next()
    return len(letras) <= 1


@pytest.mark.parametrize("marca", MARCAS)
@pytest.mark.parametrize("onde", ["roteiro", "card"])
@pytest.mark.parametrize("como", ["digitar", "colar"])
def test_marcas_de_markdown_sao_texto_comum_e_voltam_identicas(abrir, tmp_path, marca, onde, como):
    janela = abrir(Estado("", (Card("c", ""),)))
    editor = janela.veio if onde == "roteiro" else selecionar_no_card(janela, "c", 0)
    texto = f"{marca}\nfim"
    if como == "digitar":
        for i, linha in enumerate(texto.split("\n")):
            if i:
                tecla(janela, Qt.Key_Return)
            # Texto confirmado de uma vez: o QtTest não envia letras acentuadas como teclas.
            compor_em(editor, confirmado=linha[:-1])
            QTest.keyClicks(editor, linha[-1])
    else:
        dados = QMimeData()
        dados.setData("text/markdown", texto.encode())
        dados.setHtml("<h1>Título</h1><ul><li><b>item</b></li></ul>")
        dados.setText(texto)
        editor.insertFromMimeData(dados)
    conferir(janela)
    assert editor.espelho == texto and sem_formatacao(editor)
    salvar(tmp_path / "roteiro.md", janela.documento.estado)
    reaberto = abrir_arquivo(tmp_path / "roteiro.md")
    assert reaberto == janela.documento.estado
    outra = abrir(reaberto)
    assert sem_formatacao(outra.veio) and sem_formatacao(campo(outra, "c"))


# ====================================================================== divisão da tela

SO_TEXTO = Estado("abc def")
SO_ESQUERDA = Estado("abc def", (Card("e1", "E1"),))
SO_DIREITA = Estado("abc def", (), (Card("d1", "D1"),))


def larguras(janela: j.Janela) -> list[int]:
    QApplication.processEvents()
    return janela.divisor.sizes()


def arrastar(janela: j.Janela, indice: int, deslocamento: int) -> None:
    alca = janela.divisor.handle(indice)
    inicio = alca.rect().center()
    QTest.mousePress(alca, Qt.LeftButton, Qt.NoModifier, inicio)
    destino = alca.mapToGlobal(inicio) + QPoint(deslocamento, 0)
    for _ in range(3):                                   # a alça anda: a posição é recalculada a cada passo
        QTest.mouseMove(alca, alca.mapFromGlobal(destino))
        QApplication.processEvents()
    QTest.mouseRelease(alca, Qt.LeftButton, Qt.NoModifier, alca.mapFromGlobal(destino))
    QApplication.processEvents()


def test_sem_cards_o_veio_ocupa_a_largura_toda(abrir):
    janela = abrir(SO_TEXTO)
    assert larguras(janela)[::2] == [0, 0]
    assert janela.veio.width() == janela.divisor.width()


@pytest.mark.parametrize("estado, oculto", [(SO_ESQUERDA, 2), (SO_DIREITA, 0)])
def test_so_aparece_a_coluna_que_tem_cards(abrir, estado, oculto):
    janela = abrir(estado)
    tamanhos = larguras(janela)
    assert tamanhos[oculto] == 0 and not janela.divisor.handle(1 + oculto // 2).isVisible()
    assert abs(tamanhos[2 - oculto] - sum(tamanhos) / 3) <= 2


def test_com_as_duas_colunas_sao_tres_partes_iguais(abrir):
    tamanhos = larguras(abrir())
    assert max(tamanhos) - min(tamanhos) <= 2


def test_colunas_aparecem_e_somem_com_os_cards_e_o_historico(abrir):
    janela = abrir(SO_TEXTO)
    selecionar(janela, 0, 3)
    janela._guardar("direita")
    conferir(janela)
    com_direita = larguras(janela)
    selecionar(janela, 0, 4)
    janela._guardar("esquerda")
    conferir(janela)
    assert min(larguras(janela)) > 0
    for esperado in (com_direita, [0, janela.divisor.width(), 0]):
        janela.desfazer()
        conferir(janela)
        assert larguras(janela) == esperado
    janela.refazer()
    conferir(janela)
    assert larguras(janela) == com_direita


@pytest.mark.parametrize("indice, deslocamento", [(1, -90), (1, 60), (2, 90), (2, -60)])
def test_arrastar_uma_divisoria_move_a_outra_espelhada(abrir, indice, deslocamento):
    janela = abrir()
    antes = larguras(janela)
    arrastar(janela, indice, deslocamento)
    depois = larguras(janela)
    assert abs(depois[0] - depois[2]) <= 2
    esperado = antes[0] + (deslocamento if indice == 1 else -deslocamento)
    assert abs(depois[0] - esperado) <= 4 and sum(depois) == sum(antes)


@pytest.mark.parametrize("estado, indice, coluna, sinal", [(SO_ESQUERDA, 1, 0, 1), (SO_DIREITA, 2, 2, -1)])
def test_redimensiona_com_uma_so_coluna(abrir, estado, indice, coluna, sinal):
    janela = abrir(estado)
    antes = larguras(janela)
    arrastar(janela, indice, sinal * -80)
    assert abs(larguras(janela)[coluna] - (antes[coluna] - 80)) <= 4


def test_proporcao_se_mantem_ao_mudar_a_janela_e_ao_sumir_e_voltar(abrir):
    janela = abrir(SO_ESQUERDA)
    arrastar(janela, 1, -100)
    tamanhos = larguras(janela)
    proporcao = tamanhos[0] / sum(tamanhos)
    janela.resize(janela.width() + 300, janela.height())
    maior = larguras(janela)
    assert sum(maior) > sum(tamanhos) and abs(maior[0] / sum(maior) - proporcao) < 0.01
    focar_card(janela, "e1")
    janela._apagar()
    conferir(janela)
    assert janela.veio.hasFocus() and larguras(janela) == [0, janela.divisor.width(), 0]
    janela.desfazer()
    assert larguras(janela) == maior


def test_duplo_clique_na_divisoria_volta_ao_padrao(abrir):
    janela = abrir()
    padrao = larguras(janela)
    arrastar(janela, 1, -120)
    assert larguras(janela) != padrao
    QTest.mouseDClick(janela.divisor.handle(2), Qt.LeftButton)
    assert larguras(janela) == padrao and janela.largura_central is None


@pytest.mark.parametrize("estado", [INICIAL, SO_ESQUERDA])
@pytest.mark.parametrize("deslocamento", [-2000, 2000])
def test_arrastar_ate_o_limite_mantem_tudo_usavel_e_volta_na_hora(abrir, estado, deslocamento):
    janela = abrir(estado)
    arrastar(janela, 1, deslocamento)
    limite = larguras(janela)
    assert limite[0] >= j.visual.MINIMO_LADO and limite[1] >= j.visual.MINIMO_VEIO
    volta = 50 if deslocamento < 0 else -50
    arrastar(janela, 1, volta)
    assert abs(larguras(janela)[0] - (limite[0] + volta)) <= 6


# ====================================================================== 3. arrastar e soltar

ACOES = Qt.MoveAction | Qt.CopyAction


def ponto_no_texto(janela: j.Janela, posicao: int) -> QPoint:
    cursor = QTextCursor(janela.veio.document())
    cursor.setPosition(j.tamanho_qt(janela.veio.espelho[:posicao]))
    return janela.veio.cursorRect(cursor).center()


def ponto_na_coluna(janela: j.Janela, lado: str, indice: int, sem: str | None = None) -> QPoint:
    """Um ponto que corresponde ao `indice`, contado sem o card `sem`."""
    coluna = getattr(janela, lado)
    outros = [r for r in coluna.recortes if r.property("id_card") != sem]
    if not outros:
        return coluna.rect().center()
    if indice < len(outros):
        y = outros[indice].y() + 1
    else:
        y = outros[-1].geometry().bottom() - 1
    return coluna.rolagem.widget().mapTo(coluna, QPoint(30, y))


def passar(alvo, ponto: QPoint, dados: QMimeData, modificadores=Qt.NoModifier) -> bool:
    entrar = QDragEnterEvent(ponto, ACOES, dados, Qt.LeftButton, modificadores)
    QApplication.sendEvent(alvo, entrar)
    if not entrar.isAccepted():
        return False
    mover = QDragMoveEvent(ponto, ACOES, dados, Qt.LeftButton, modificadores)
    QApplication.sendEvent(alvo, mover)
    return mover.isAccepted()


def soltar(alvo, ponto: QPoint, dados: QMimeData, modificadores=Qt.NoModifier) -> Qt.DropAction:
    evento = QDropEvent(QPointF(ponto), ACOES, dados, Qt.LeftButton, modificadores)
    QApplication.sendEvent(alvo, evento)
    return evento.dropAction() if evento.isAccepted() else Qt.IgnoreAction


def arrastar_com(janela: j.Janela, comecar, durante) -> None:
    """Troca só o laço do Qt: `durante` recebe os dados enquanto o arraste acontece."""
    vezes = []

    def fazer(drag):
        vezes.append(1)
        assert janela.esquerda.isVisible() and janela.direita.isVisible()
        # O texto puro vai junto (para soltar num arquivo de apoio ou em outro programa); HTML, não.
        assert drag.mimeData().text() == janela._arrasto.texto and not drag.mimeData().hasHtml()
        QApplication.processEvents()                     # o texto se reorganiza quando as colunas aparecem
        assert not janela.veio.barra.isVisible()
        antes = janela.documento.estado
        durante(drag.mimeData())
        assert janela.documento.estado is antes          # soltar só anota: nada muda dentro do arraste
        conferir(janela, durante_arraste=True)

    janela._fazer_arrasto = fazer
    comecar()
    for _ in range(3):
        QApplication.processEvents()
    assert vezes == [1]
    assert janela._arrasto is None and not janela.recebendo
    assert not (janela.veio.lupa.isVisible() or janela.esquerda.alvo or janela.direita.alvo)
    assert janela.veio._marca is None
    conferir(janela)


def ate_o_texto(janela: j.Janela, posicao: int, modificadores=Qt.NoModifier):
    def durante(dados):
        alvo = janela.veio.viewport()
        ponto = ponto_no_texto(janela, posicao)
        assert passar(alvo, ponto, dados, modificadores)
        assert janela.veio.lupa.isVisible() and janela.veio._marca == j.tamanho_qt(janela.veio.espelho[:posicao])
        esperado = Qt.CopyAction if modificadores else Qt.MoveAction
        assert soltar(alvo, ponto, dados, modificadores) == esperado
    return durante


def ate_a_coluna(janela: j.Janela, lado: str, indice: int, modificadores=Qt.NoModifier, sem: str | None = None):
    def durante(dados):
        coluna = getattr(janela, lado)
        QApplication.processEvents()
        ponto = ponto_na_coluna(janela, lado, indice, sem)
        assert passar(coluna, ponto, dados, modificadores) and coluna.alvo
        assert coluna.marca.isVisible() == any(r.property("id_card") != sem for r in coluna.recortes)
        assert soltar(coluna, ponto, dados, modificadores) != Qt.IgnoreAction
    return durante


@pytest.mark.parametrize("lado, indice", [("esquerda", 0), ("esquerda", 1), ("esquerda", 2), ("direita", 1)])
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_trecho_para_a_coluna(abrir, lado, indice, modificador):
    janela = abrir()
    selecionar(janela, 3, 8)
    arrastar_com(janela, janela._arrastar_trecho, ate_a_coluna(janela, lado, indice, modificador))
    estado = janela.documento.estado
    assert estado.texto == (INICIAL.texto if modificador else "abcghi")
    assert estado.lado(lado)[indice].texto == " def\n"
    assert janela.documento.total_desfazer == 1
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado == INICIAL


@pytest.mark.parametrize("lado", j.LADOS)
def test_coluna_vazia_aparece_no_arraste_e_recebe_o_primeiro_card(abrir, lado):
    janela = abrir(SO_TEXTO)
    selecionar(janela, 0, 3)
    arrastar_com(janela, janela._arrastar_trecho, ate_a_coluna(janela, lado, 0))
    assert [c.texto for c in janela.documento.estado.lado(lado)] == ["abc"]


def test_mesmo_resultado_pelo_teclado_e_pelo_arraste(abrir):
    pelo_teclado, pelo_mouse = abrir(), abrir()
    pelo_teclado.activateWindow()
    selecionar(pelo_teclado, 3, 8)
    pelo_teclado._para_lado("direita")
    selecionar(pelo_mouse, 3, 8)
    arrastar_com(pelo_mouse, pelo_mouse._arrastar_trecho, ate_a_coluna(pelo_mouse, "direita", 0))
    a, b = pelo_teclado.documento, pelo_mouse.documento
    assert (a.estado.texto, [c.texto for c in a.estado.direita]) == (b.estado.texto, [c.texto for c in b.estado.direita])
    assert a.total_desfazer == b.total_desfazer == 1


@pytest.mark.parametrize("posicao", [0, 4, 11])
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_card_para_o_texto(abrir, posicao, modificador):
    janela = abrir()
    arrastar_com(janela, lambda: janela._arrastar_card("e1"), ate_o_texto(janela, posicao, modificador))
    estado = janela.documento.estado
    assert estado.texto == INICIAL.texto[:posicao] + "E1" + INICIAL.texto[posicao:]
    assert ("e1" in [c.id for c in estado.esquerda]) == bool(modificador)
    assert janela.veio.hasFocus() and janela.veio.posicao() == posicao + 2
    digitar(janela, "x")
    janela.desfazer()
    assert janela.documento.estado == estado
    janela.desfazer()
    conferir(janela)
    assert janela.documento.estado == INICIAL


@pytest.mark.parametrize("lado, indice, esperado", [
    ("esquerda", 0, (["e1", "e2"], ["d1"])), ("esquerda", 1, (["e2", "e1"], ["d1"])),
    ("direita", 0, (["e2"], ["e1", "d1"])), ("direita", 1, (["e2"], ["d1", "e1"]))])
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_card_entre_colunas_sempre_move(abrir, lado, indice, esperado, modificador):
    janela = abrir()
    arrastar_com(janela, lambda: janela._arrastar_card("e1"), ate_a_coluna(janela, lado, indice, modificador, "e1"))
    estado = janela.documento.estado
    assert ([c.id for c in estado.esquerda], [c.id for c in estado.direita]) == esperado
    assert janela.documento.total_desfazer == int(estado != INICIAL)


@pytest.mark.parametrize("destino", range(0, 12))
@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL])
def test_arrastar_dentro_do_texto_e_uma_so_mudanca(abrir, destino, modificador):
    texto = "🎬abXYcd\nef🎬"
    inicio, fim, trecho = 3, 5, "XY"
    janela = abrir(Estado(texto))
    selecionar(janela, inicio, fim)
    arrastar_com(janela, janela._arrastar_trecho, ate_o_texto(janela, destino, modificador))
    if modificador:
        esperado, cursor = texto[:destino] + trecho + texto[destino:], destino + 2
    elif destino < inicio:
        esperado, cursor = texto[:destino] + trecho + texto[destino:inicio] + texto[fim:], destino + 2
    elif destino > fim:
        esperado, cursor = texto[:inicio] + texto[fim:destino] + trecho + texto[destino:], destino
    else:
        esperado, cursor = texto, None
    assert janela.documento.estado.texto == esperado
    assert janela.documento.total_desfazer == int(esperado != texto)
    if cursor is not None:
        assert janela.veio.posicao() == cursor
        janela.desfazer()
        conferir(janela)
        assert janela.documento.estado.texto == texto


def sair(janela, dados):
    for alvo, ponto in ((janela.veio.viewport(), ponto_no_texto(janela, 1)),
                        (janela.direita, janela.direita.rect().center())):
        assert passar(alvo, ponto, dados)
        QApplication.sendEvent(alvo, QDragLeaveEvent())


@pytest.mark.parametrize("estado", [INICIAL, SO_TEXTO])
def test_cancelar_o_arraste_nao_muda_nada(abrir, estado):
    janela = abrir(estado)
    digitar(janela, "x")
    janela.desfazer()
    selecionar(janela, 0, 3)
    antes = janela.documento.estado, janela.documento.total_desfazer, janela.documento.total_refazer
    tamanhos = larguras(janela)
    arrastar_com(janela, janela._arrastar_trecho, lambda dados: sair(janela, dados))
    assert (janela.documento.estado, janela.documento.total_desfazer, janela.documento.total_refazer) == antes
    assert larguras(janela) == tamanhos and janela.veio.trecho() == (0, 3) and janela.veio.barra.isVisible()


@pytest.mark.parametrize("onde", ["texto", "coluna"])
def test_cancelar_sem_aviso_de_saida_limpa_as_marcas(abrir, onde):
    """Ao cancelar com Esc, nem todo sistema avisa que o arraste saiu. `arrastar_com` confere se tudo sumiu."""
    janela = abrir()

    def durante(dados):
        if onde == "texto":
            assert passar(janela.veio.viewport(), ponto_no_texto(janela, 3), dados) and janela.veio.lupa.isVisible()
        else:
            assert passar(janela.direita, janela.direita.rect().center(), dados) and janela.direita.alvo

    arrastar_com(janela, lambda: janela._arrastar_card("e1"), durante)
    assert not janela.direita.marca.isVisible() and janela.documento.estado == INICIAL


@pytest.mark.parametrize("linha", [0, 1, 12])
def test_a_imagem_arrastada_nao_cobre_a_lupa(abrir, linha):
    janela = abrir(Estado("\n".join(["abc def ghi"] * 20), INICIAL.esquerda))

    def durante(dados):
        ponto = ponto_no_texto(janela, 12 * linha + 4)
        assert passar(janela.veio.viewport(), ponto, dados)
        canto = janela.veio.viewport().mapTo(janela.veio, ponto) + QPoint(1, 1) * j.DESLOCAMENTO_IMAGEM
        arrastada = QRect(canto, QSize(LARGURA_IMAGEM, ALTURA_IMAGEM))
        assert not arrastada.intersects(janela.veio.lupa.geometry())
        assert janela.veio.rect().contains(janela.veio.lupa.geometry().center())

    arrastar_com(janela, lambda: janela._arrastar_card("e1"), durante)


def test_soltar_so_espacos_avisa_e_nao_muda_nada(abrir):
    janela = abrir(Estado("abc def"))
    selecionar(janela, 3, 4)
    arrastar_com(janela, janela._arrastar_trecho, ate_a_coluna(janela, "direita", 0))
    assert janela.documento.estado == Estado("abc def") and "algum texto" in janela.mensagem


def test_de_fora_durante_um_arraste_ou_de_outra_janela_e_recusado(abrir):
    janela = abrir()
    texto, outro = QMimeData(), j.Arrasto(INICIAL, "x").dados()        # `outro`: outra janela ou um arraste antigo
    texto.setText("DE FORA")

    def durante(_dados):
        for dados in (texto, outro):
            for alvo in (janela.veio.viewport(), janela.esquerda):
                assert not passar(alvo, QPoint(40, 60), dados)
                assert soltar(alvo, QPoint(40, 60), dados) == Qt.IgnoreAction

    assert not passar(janela.veio.viewport(), QPoint(40, 60), outro)   # também sem um arraste em andamento
    arrastar_com(janela, lambda: janela._arrastar_card("e1"), durante)
    assert janela.documento.estado == INICIAL


def _de_fora(texto: str) -> QMimeData:
    dados = QMimeData()
    dados.setText(texto)
    return dados


@pytest.mark.parametrize("modificador, acao", [(Qt.NoModifier, Qt.MoveAction), (CTRL, Qt.CopyAction)])
def test_texto_de_fora_entra_no_roteiro(abrir, modificador, acao):
    """De um arquivo de apoio ou de outro programa: mover é o padrão (a origem apaga), Ctrl copia."""
    janela = abrir()
    ponto = ponto_no_texto(janela, 4)
    dados = _de_fora("NOVO\r\n")
    assert passar(janela.veio.viewport(), ponto, dados, modificador)
    assert soltar(janela.veio.viewport(), ponto, dados, modificador) == acao
    assert janela.documento.estado.texto == "abc NOVO\ndef\nghi"        # com as regras de colar
    assert janela.documento.total_desfazer == 1
    conferir(janela)


def test_texto_de_fora_vira_card(abrir):
    janela = abrir()
    ponto = ponto_na_coluna(janela, "direita", 1)
    dados = _de_fora("CARD NOVO")
    assert passar(janela.direita, ponto, dados)
    assert soltar(janela.direita, ponto, dados) == Qt.MoveAction
    assert [c.texto for c in janela.documento.estado.lado("direita")] == ["D1", "CARD NOVO"]
    conferir(janela)


def test_origem_que_so_copia_nunca_recebe_mover(abrir):
    janela = abrir()
    dados = _de_fora("x")                                # guardado: o evento do Qt não segura o QMimeData
    ponto = ponto_no_texto(janela, 0)
    for evento in (QDragEnterEvent(ponto, Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier),
                   QDragMoveEvent(ponto, Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier)):
        QApplication.sendEvent(janela.veio.viewport(), evento)
        assert evento.dropAction() == Qt.CopyAction           # o cursor já mostra cópia
    evento = QDropEvent(QPointF(ponto), Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(janela.veio.viewport(), evento)
    assert evento.isAccepted() and evento.dropAction() == Qt.CopyAction
    assert janela.documento.estado.texto == "x" + INICIAL.texto


def test_texto_de_fora_invalido_avisa_e_nao_muda(abrir):
    janela = abrir()
    ponto, dados = ponto_no_texto(janela, 0), _de_fora("p\ufdd0q")
    assert passar(janela.veio.viewport(), ponto, dados)
    soltar(janela.veio.viewport(), ponto, dados)
    assert janela.documento.estado == INICIAL and "Nada foi solto" in janela.mensagem


@pytest.mark.parametrize("aviso, sai", [("movendo", True), ("copiando", False), (None, False), ("outro", False)])
@pytest.mark.parametrize("origem", ["trecho", "card"])
def test_arrastar_para_fora_da_mesa(abrir, aviso, sai, origem):
    """Um arquivo de apoio que aceita o arraste avisa (`recebido_fora`); movendo, o que foi levado sai da mesa.
    Sem aviso (outro programa), copiando, ou com o aviso de outro arraste, nada sai."""
    janela = abrir()
    levado = []

    def fazer(drag):
        levado.append(drag.mimeData().text())
        if aviso == "outro":
            janela.recebido_fora(j.Arrasto(INICIAL, "x").dados(), True)
        elif aviso is not None:
            janela.recebido_fora(drag.mimeData(), aviso == "movendo")

    janela._fazer_arrasto = fazer
    if origem == "trecho":
        selecionar(janela, 3, 8)
        janela._arrastar_trecho()
    else:
        janela._arrastar_card("e1")
    for _ in range(3):
        QApplication.processEvents()
    estado = janela.documento.estado
    if origem == "trecho":
        assert levado == [" def\n"] and estado.texto == ("abcghi" if sai else INICIAL.texto)
    else:
        assert levado == ["E1"] and [c.id for c in estado.lado("esquerda")] == (["e2"] if sai else ["e1", "e2"])
    assert janela.documento.total_desfazer == int(sai)
    conferir(janela)


def test_mudanca_durante_o_arraste_cancela_o_movimento(abrir):
    janela = abrir()

    def fazer(drag):
        ate_a_coluna(janela, "direita", 0, sem="e1")(drag.mimeData())
        janela.documento.apagar_card("e2")

    janela._fazer_arrasto = fazer
    janela._arrastar_card("e1")
    QApplication.processEvents()
    assert [c.id for c in janela.documento.estado.esquerda] == ["e1"]
    assert janela.documento.total_desfazer == 1 and "mudou durante" in janela.mensagem


def test_nao_arrasta_durante_a_composicao(abrir):
    janela = abrir()
    janela._fazer_arrasto = lambda _drag: pytest.fail("o arraste não devia começar")
    compor(janela, "´")
    janela._arrastar_card("e1")
    assert not janela.recebendo
    compor(janela)
    conferir(janela)


# ---------------------------------------------------------------------- início do arraste com o mouse

@pytest.mark.parametrize("modificador", [Qt.NoModifier, CTRL, ALT, Qt.MetaModifier, Qt.KeypadModifier, CTRL | ALT,
                                         SHIFT | ALT, CTRL | SHIFT])
def test_puxar_a_selecao_comeca_o_nosso_arraste_com_qualquer_tecla(abrir, monkeypatch, modificador):
    """O arraste do Qt levaria o texto para outros programas e poderia apagá-lo daqui."""
    janela, vezes = abrir(), []
    monkeypatch.setattr(janela.veio, "createMimeDataFromSelection", lambda: pytest.fail("arraste do Qt"))
    janela.veio.ao_arrastar = lambda: vezes.append(janela.veio.trecho())
    selecionar(janela, 0, 7)
    vp, ponto = janela.veio.viewport(), ponto_no_texto(janela, 3)
    QTest.mousePress(vp, Qt.LeftButton, modificador, ponto)
    QTest.mouseMove(vp, ponto + QPoint(2, 0))
    assert vezes == []
    QTest.mouseMove(vp, ponto + QPoint(40, 0))
    QTest.mouseMove(vp, ponto + QPoint(60, 0))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ponto + QPoint(60, 0))
    assert vezes == [(0, 7)]


def test_shift_e_clique_na_selecao_ajusta_a_selecao(abrir):
    janela = abrir()
    janela.veio.ao_arrastar = lambda: pytest.fail("Shift não arrasta")
    selecionar(janela, 0, 7)
    QTest.mouseClick(janela.veio.viewport(), Qt.LeftButton, SHIFT, ponto_no_texto(janela, 3))
    assert janela.veio.trecho() == (0, 3)


def test_clicar_na_selecao_sem_puxar_so_move_o_cursor(abrir):
    janela = abrir()
    janela.veio.ao_arrastar = lambda: pytest.fail("um clique não é um arraste")
    selecionar(janela, 0, 7)
    QTest.mouseClick(janela.veio.viewport(), Qt.LeftButton, Qt.NoModifier, ponto_no_texto(janela, 3))
    assert janela.veio.trecho() == (3, 3) and not janela.veio.barra.isVisible()


def test_puxar_fora_da_selecao_seleciona_texto(abrir):
    janela = abrir(Estado("abcdefghij" * 3))
    janela.veio.ao_arrastar = lambda: pytest.fail("fora da seleção não é um arraste")
    selecionar(janela, 20, 25)
    vp = janela.veio.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, ponto_no_texto(janela, 2))
    QTest.mouseMove(vp, ponto_no_texto(janela, 9))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ponto_no_texto(janela, 9))
    assert janela.veio.trecho() == (2, 9)


def test_clique_triplo_ainda_seleciona_o_paragrafo(abrir):
    janela = abrir(Estado("abc def\nghi"))
    vp, ponto = janela.veio.viewport(), ponto_no_texto(janela, 1)
    QTest.qWait(QApplication.doubleClickInterval() + 50)
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, ponto)
    QTest.mouseDClick(vp, Qt.LeftButton, Qt.NoModifier, ponto)
    assert janela.veio.textCursor().selectedText().strip() == "abc"
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, ponto)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, ponto)
    assert janela.veio.trecho() == (0, 8)                # o Qt inclui a quebra de linha


def test_a_faixa_arrasta_o_card_e_o_texto_continua_selecionavel(abrir):
    janela, vezes = abrir(Estado("x", (Card("c", "palavra " * 5),))), []
    janela.esquerda.ao_arrastar = vezes.append
    recorte = janela.esquerda.recortes[0]
    inicio = QPoint(12, 25)
    assert recorte.childAt(inicio) is None
    QTest.mousePress(recorte, Qt.LeftButton, Qt.NoModifier, inicio)
    QTest.mouseMove(recorte, inicio + QPoint(50, 0))
    QTest.mouseMove(recorte, inicio + QPoint(90, 0))
    QTest.mouseRelease(recorte, Qt.LeftButton)
    assert vezes == ["c"] and janela._card_em_foco() == "c"
    vp = recorte.campo.viewport()
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(1, 8))
    QTest.mouseMove(vp, QPoint(60, 8))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(60, 8))
    assert vezes == ["c"] and recorte.campo.textCursor().hasSelection()


# ---------------------------------------------------------------------- rolagem e ponto da leitura

def test_perto_da_borda_o_texto_e_a_coluna_rolam_com_o_mouse_parado(abrir):
    janela = abrir(Estado("linha\n" * 200, tuple(Card(f"c{i}", "x") for i in range(60))))

    def durante(dados):
        for alvo, altura, barra in (
                (janela.veio.viewport(), janela.veio.viewport().height(), janela.veio.verticalScrollBar()),
                (janela.esquerda, janela.esquerda.height(), janela.esquerda.rolagem.verticalScrollBar())):
            for y, desce in ((altura - 5, True), (5, False)):
                antes = barra.value()
                assert passar(alvo, QPoint(40, y), dados)
                QTest.qWait(250)
                assert barra.value() > antes if desce else barra.value() < antes
            assert passar(alvo, QPoint(40, altura // 2), dados)
            antes = barra.value()
            QTest.qWait(100)
            assert barra.value() == antes                # no meio, não rola
            passar(alvo, QPoint(40, altura - 5), dados)
            QApplication.sendEvent(alvo, QDragLeaveEvent())
            antes = barra.value()
            QTest.qWait(100)
            assert barra.value() == antes                # ao sair, para

    arrastar_com(janela, lambda: janela._arrastar_card("c0"), durante)


@pytest.mark.parametrize("paragrafos", [60, 625])
def test_colunas_que_aparecem_e_somem_nao_tiram_o_leitor_do_lugar(abrir, paragrafos):
    janela = abrir(Estado("\n".join(f"{i} " + "palavra " * 80 for i in range(paragrafos))))
    janela.resize(1600, 800)
    QApplication.processEvents()
    barra = janela.veio.verticalScrollBar()
    # O meio pelo texto, e não pela barra: num documento grande o Qt faz o layout aos poucos, e o máximo da barra
    # muda até terminar (numa máquina lenta, "metade do máximo" caía além do layout feito, no fim do texto).
    janela.veio.posicionar(len(janela.documento.estado.texto) // 2)
    QApplication.processEvents()

    def no_topo() -> int:
        return janela.veio.cursorForPosition(QPoint(0, 0)).position()

    inicial = no_topo()
    for _ in range(6):
        for recebendo in (True, False):
            janela.recebendo = recebendo
            janela._mostrar_lados()
            QApplication.processEvents()
            assert abs(no_topo() - inicial) < 250, (     # no máximo, cerca de uma linha em tela larga
                f"topo {no_topo()} (era {inicial}); barra {barra.value()}/{barra.maximum()}; "
                f"documento {janela.veio.document().size().height():.0f}; janela {janela.width()}; "
                f"veio {janela.veio.viewport().width()}; recebendo {recebendo}")
    assert abs(no_topo() - inicial) < 20                 # sem ir subindo ou descendo aos poucos


# ====================================================================== ações aleatórias na janela

@pytest.mark.parametrize("semente", range(4))
def test_acoes_aleatorias_mantem_tela_e_documento_iguais(abrir, semente):
    rnd, janela = random.Random(semente), abrir(Estado("🎬 aa\n\nbb é  cc", INICIAL.esquerda, INICIAL.direita))
    doc, inicial = janela.documento, janela.documento.estado
    estados = [inicial]                                  # estados[n] = estado com n passos para desfazer

    def digitar_algo():
        selecionar(janela, *sorted(rnd.choices(range(len(doc.estado.texto) + 1), k=2)))
        digitar(janela, rnd.choice(["a", "aa", "b c", " "]))

    def continuar():
        janela.veio.setFocus()
        digitar(janela, rnd.choice("ab "))

    def tecla_de_edicao():
        janela.veio.setFocus()
        tecla(janela, rnd.choice([Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Return, Qt.Key_Left, Qt.Key_Right]),
              rnd.choice([Qt.NoModifier, SHIFT]))

    def acento():
        selecionar(janela, *sorted(rnd.choices(range(len(doc.estado.texto) + 1), k=2)))
        compor(janela, "´")
        compor(janela, confirmado=rnd.choice(["á", "🎬", ""]))

    def colar():
        selecionar(janela, rnd.randint(0, len(doc.estado.texto)))
        QApplication.clipboard().setText(rnd.choice(["🎬\n", "x y", "\n\n", "::: ID\nz", "﻿x"]))
        tecla(janela, Qt.Key_V, CTRL)

    def guardar():
        selecionar(janela, *sorted(rnd.choices(range(len(doc.estado.texto) + 1), k=2)))
        janela._guardar(rnd.choice(j.LADOS), copiar=rnd.random() < 0.3)

    def com_card():
        cards = doc.estado.esquerda + doc.estado.direita
        if cards:
            selecionar(janela, rnd.randint(0, len(doc.estado.texto)))
            focar_card(janela, rnd.choice(cards).id)
            tecla(janela, *rnd.choice([(Qt.Key_Return, ALT), (Qt.Key_Return, ALT | SHIFT), (Qt.Key_Up, ALT),
                                       (Qt.Key_Down, ALT), (Qt.Key_1, ALT), (Qt.Key_2, ALT), (Qt.Key_Delete, ALT)]))

    def editar_card():
        cards = doc.estado.esquerda + doc.estado.direita
        if not cards:
            return
        card = rnd.choice(cards)
        editor = selecionar_no_card(janela, card.id, *sorted(rnd.choices(range(len(card.texto) + 1), k=2)))
        acao = rnd.randrange(4)
        if acao == 0:
            QTest.keyClicks(editor, rnd.choice(["a", "aa", "b c"]))
        elif acao == 1:
            tecla(janela, rnd.choice([Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Return, Qt.Key_Left]),
                  rnd.choice([Qt.NoModifier, SHIFT]))
        elif acao == 2:
            compor_em(editor, "´")
            compor_em(editor, confirmado=rnd.choice(["á", "🎬", ""]))
        else:
            QApplication.clipboard().setText(rnd.choice(["🎬\n", "x\u00a0y", ":::", "\ufeffx"]))
            tecla(janela, Qt.Key_V, CTRL)

    def continuar_no_card():
        if janela._card_em_foco():
            QTest.keyClicks(QApplication.focusWidget(), rnd.choice("ab "))

    def arrastar_algo():
        janela.veio.verticalScrollBar().setValue(0)
        cards, n = doc.estado.esquerda + doc.estado.direita, len(doc.estado.texto)
        card = rnd.choice(cards).id if cards and rnd.random() < 0.6 else None
        if card is not None and rnd.random() < 0.5:
            n = len(texto_do_card(janela, card))
            inicio, fim = sorted(rnd.choices(range(n + 1), k=2))
            if inicio == fim:
                return
            editor = selecionar_no_card(janela, card, inicio, fim)
            comecar = editor.ao_arrastar
        elif card is not None:
            def comecar():
                janela._arrastar_card(card)
        else:
            comecar = janela._arrastar_trecho
            inicio, fim = sorted(rnd.choices(range(n + 1), k=2))
            selecionar(janela, inicio, fim)
            if inicio == fim:
                return

        def durante(dados):
            modificador = rnd.choice([Qt.NoModifier, CTRL])
            alvo = rnd.choice([janela.veio.viewport(), janela.esquerda, janela.direita])
            ponto = QPoint(rnd.randrange(alvo.width()), rnd.randrange(alvo.height()))
            aceito = passar(alvo, ponto, dados, modificador)
            assert aceito or (janela._arrasto.card_do_trecho and not alvo.alvo)
            if rnd.random() < 0.8:
                soltar(alvo, ponto, dados, modificador)
            else:
                QApplication.sendEvent(alvo, QDragLeaveEvent())

        arrastar_com(janela, comecar, durante)

    def formatar_algo():
        if rnd.random() < 0.5:
            janela.veio.setFocus()
            selecionar(janela, *sorted(rnd.choices(range(len(doc.estado.texto) + 1), k=2)))
        else:
            cards = doc.estado.esquerda + doc.estado.direita
            if not cards:
                return
            card = rnd.choice(cards)
            selecionar_no_card(janela, card.id, *sorted(rnd.choices(range(len(card.texto) + 1), k=2)))
        tecla(janela, *rnd.choice([(Qt.Key_B, CTRL), (Qt.Key_I, CTRL), (Qt.Key_U, CTRL), (Qt.Key_H, CTRL | SHIFT),
                                   (Qt.Key_Space, CTRL)]))

    acoes = [formatar_algo, formatar_algo, digitar_algo, continuar, continuar, tecla_de_edicao, tecla_de_edicao, acento,
             colar, guardar, com_card,
             arrastar_algo, arrastar_algo, arrastar_algo, editar_card, editar_card, editar_card, continuar_no_card,
             continuar_no_card]
    for i in range(600):
        sorteio = rnd.random()
        if sorteio < 0.18:
            tecla(janela, Qt.Key_Z, CTRL)
            nome = "desfazer"
        elif sorteio < 0.28:
            tecla(janela, Qt.Key_Z, CTRL | SHIFT)
            nome = "refazer"
        else:
            acao = rnd.choice(acoes)
            nome, antes = acao.__name__, doc.estado
            n0, ultimo = doc.total_desfazer, doc._feitos[-1] if doc._feitos else None
            acao()
            if n0 and len(doc._feitos) >= n0 and doc._feitos[n0 - 1] is not ultimo:
                # Sair da linha editada a apara, e o acabamento entra no passo dessa edição: o estado anotado
                # para ele mudou. Desfazer até antes dele continua conferido.
                estados[n0] = None
            if doc.estado is not antes:                  # digitar "aa" sobre "aa" cria um passo sem mudar o texto
                assert doc.total_refazer == 0, (semente, i, nome)
                del estados[doc.total_desfazer:]
                # Uma ação pode criar mais de um passo (ex.: digitar várias letras após uma seleção).
                estados += [None] * (doc.total_desfazer - len(estados)) + [doc.estado]
        conferir(janela)
        esperado = estados[doc.total_desfazer]
        assert esperado is None or doc.estado == esperado, (semente, i, nome)
    while doc.total_desfazer:
        janela.desfazer()
        conferir(janela)
    assert doc.estado == inicial
    while doc.total_refazer:
        janela.refazer()
        conferir(janela)
    assert doc.estado == estados[-1]


def test_aplicar_usa_posicoes_do_documento(abrir):
    janela = abrir(Estado("🎬🎬ab"))
    janela.veio.aplicar(TrocaTexto(2, "a", "﻿é🎬"))
    assert janela.veio.texto() == janela.veio.espelho == "🎬🎬﻿é🎬b"


# ====================================================================== perfis e cores dos cards

from evr.aparencia import Cores, Preferencias  # noqa: E402
from evr import cores_dialogo  # noqa: E402

LARANJA = Cores("#000000", "#ff8800", True)
BRANCO = Cores("#ffffff", "#000000")


def responder(janela, *respostas):
    """Troca o diálogo por respostas prontas, na ordem; anota os pedidos."""
    pedidos, fila = [], list(respostas)

    def pedir(_pai, titulo, cores, **opcoes):
        pedidos.append((titulo, cores, opcoes))
        return fila.pop(0)

    janela.pedir_cores = pedir
    return pedidos


def peso(widget) -> int:
    return j._peso(widget.font())


def focar_card(janela, id_):
    (janela.esquerda.recorte(id_) or janela.direita.recorte(id_)).campo.setFocus()
    QApplication.processEvents()


def recorte(janela, id_):
    return janela.esquerda.recorte(id_) or janela.direita.recorte(id_)


def test_novo_perfil_vira_o_atual_e_muda_a_tela_toda(abrir):
    janela = abrir()
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, LARANJA, "Noite & dia"))
    janela.acao_novo_perfil.trigger()
    perfil = janela.perfil
    assert perfil.nome == "Noite & dia" and janela.preferencias.escolha == perfil.id
    assert janela.acoes_tema[perfil.id].isChecked() and janela.acoes_tema[perfil.id].text() == "Noite && dia"
    assert janela.tema.pagina == "#000000" and janela.tema.tinta == "#ff8800"
    assert "#ff8800" in janela.styleSheet()
    assert peso(janela.veio) == j.PESO_NEGRITO
    assert all(r.tema is janela.tema and peso(r.campo) == j.PESO_NEGRITO
               for r in janela.esquerda.recortes + janela.direita.recortes)
    assert janela.acao_excluir_perfil.isEnabled()
    janela.acoes_tema["escuro"].trigger()
    assert janela.tema is j.visual.ESCURO and peso(janela.veio) == j.PESO_NORMAL
    assert all(peso(r.campo) == j.PESO_NORMAL for r in janela.esquerda.recortes)
    conferir(janela)


def test_negrito_nao_muda_o_texto_nem_o_historico(abrir):
    janela = abrir()
    antes = janela.documento.estado, janela.documento.total_desfazer
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, Cores("#1d322b", "#e2ece7", True), "Escuro"))
    janela.acao_editar_perfil.trigger()
    assert janela.tema is j.visual.ESCURO                   # mesmas cores: continua o tema desenhado à mão
    assert peso(janela.veio) == j.PESO_NEGRITO
    assert (janela.documento.estado, janela.documento.total_desfazer) == antes
    conferir(janela)


def test_cancelar_os_dialogos_nao_muda_nada(abrir):
    janela = abrir()
    responder(janela, None, None, None)
    perfis = janela.preferencias.perfis
    janela.acao_novo_perfil.trigger()
    janela.acao_editar_perfil.trigger()
    focar_card(janela, "e1")
    janela._cores_do_card()
    assert janela.preferencias.perfis == perfis and janela.documento.total_desfazer == 0
    assert janela.tema is j.visual.ESCURO


def test_restaurar_perfil_embutido_pede_confirmacao(abrir):
    janela = abrir()
    perguntas = []
    respostas = [False, True]
    janela.confirmar = lambda titulo, _texto: perguntas.append(titulo) or respostas.pop(0)
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, BRANCO, "Escuro"),
              cores_dialogo.Resposta(cores_dialogo.EXTRA, BRANCO, "Escuro"),
              cores_dialogo.Resposta(cores_dialogo.EXTRA, BRANCO, "Escuro"))
    janela.acao_editar_perfil.trigger()
    assert janela.tema.pagina == "#ffffff"
    janela.acao_editar_perfil.trigger()                  # "Não": os ajustes ficam
    assert janela.tema.pagina == "#ffffff" and perguntas == ["Restaurar padrão"]
    janela.acao_editar_perfil.trigger()
    assert janela.tema is j.visual.ESCURO


def test_cores_do_card_por_perfil_em_um_passo(abrir):
    janela = abrir()
    focar_card(janela, "e1")
    pedidos = responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, LARANJA))
    janela.acoes_card[-1].trigger()
    assert pedidos[0][1] == j.ap.PADRAO["escuro"].cores          # começa pelas cores do perfil
    assert janela.documento.estado.localizar("e1")[2].cores == (("escuro", LARANJA),)
    assert janela.documento.total_desfazer == 1
    r = recorte(janela, "e1")
    assert r.tema.papeis[""] == "#000000" and r.tema.tinta == "#ff8800" and "#ff8800" in r.campo.styleSheet()
    assert peso(r.campo) == j.PESO_NEGRITO and peso(recorte(janela, "e2").campo) == j.PESO_NORMAL
    assert recorte(janela, "e2").tema is janela.tema
    assert r.campo.hasFocus()
    # Em outro perfil, o card segue o perfil; ao voltar, as cores dele reaparecem.
    janela.acoes_tema["claro"].trigger()
    assert recorte(janela, "e1").tema is j.visual.CLARO and recorte(janela, "e1").campo.styleSheet() == ""
    janela.acoes_tema["escuro"].trigger()
    assert recorte(janela, "e1").tema.papeis[""] == "#000000"
    janela.desfazer()
    assert janela.documento.estado == INICIAL and recorte(janela, "e1").tema is janela.tema
    assert peso(recorte(janela, "e1").campo) == j.PESO_NORMAL
    janela.refazer()
    assert recorte(janela, "e1").tema.tinta == "#ff8800"
    conferir(janela)


def test_seguir_o_perfil_remove_as_cores_do_card(abrir):
    estado = Estado("x", (Card("e1", "A", (("claro", BRANCO), ("escuro", LARANJA))),))
    janela = abrir(estado)
    focar_card(janela, "e1")
    pedidos = responder(janela, cores_dialogo.Resposta(cores_dialogo.EXTRA, BRANCO))
    janela._cores_do_card()
    assert pedidos[0][1] == LARANJA and pedidos[0][2]["extra"] == "Seguir o perfil"
    assert janela.documento.estado.localizar("e1")[2].cores == (("claro", BRANCO),)
    assert recorte(janela, "e1").tema is janela.tema


def test_cores_do_card_so_com_um_card_em_foco(abrir):
    janela = abrir()
    janela.veio.setFocus()
    QApplication.processEvents()
    assert not janela.acoes_card[-1].isEnabled()
    responder(janela)                                        # qualquer pedido falharia: a fila está vazia
    janela._cores_do_card()
    focar_card(janela, "d1")
    assert janela.acoes_card[-1].isEnabled()


def test_card_movido_mantem_as_cores_e_trecho_tirado_nao(abrir):
    janela = abrir(Estado("x", (Card("e1", "ABC", (("escuro", LARANJA),)),)))
    janela._executar(lambda: janela.documento.mover_card("e1", "direita", 0))
    assert janela.direita.recorte("e1").tema.tinta == "#ff8800"
    janela._executar(lambda: janela.documento.extrair_para_card("e1", 0, 1, "esquerda", 0))
    assert janela.esquerda.recortes[0].tema is janela.tema
    conferir(janela)


def test_proximo_perfil_alterna_sem_passar_por_sistema(abrir):
    janela = abrir()
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, LARANJA, "Outro"))
    janela.acao_novo_perfil.trigger()
    vistos = []
    for _ in range(3):
        janela.acao_proximo_perfil.trigger()
        vistos.append(janela.perfil.nome)
    assert vistos == ["Escuro", "Claro", "Outro"]
    janela.acoes_tema["sistema"].trigger()
    janela.acao_proximo_perfil.trigger()
    assert janela.preferencias.escolha != "sistema"


def test_excluir_perfil_pede_confirmacao(abrir):
    janela = abrir()
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, LARANJA, "Outro"))
    janela.acao_novo_perfil.trigger()
    id_ = janela.perfil.id
    janela.confirmar = lambda *_: False
    janela.acao_excluir_perfil.trigger()
    assert janela.perfil.id == id_
    janela.confirmar = lambda *_: True
    janela.acao_excluir_perfil.trigger()
    assert janela.perfil.id == "escuro" and id_ not in janela.acoes_tema
    assert janela.tema is j.visual.ESCURO and not janela.acao_excluir_perfil.isEnabled()


def test_perfis_e_escolha_sao_lembrados(abrir, tmp_path):
    caminho = tmp_path / "perfis.json"
    janela = abrir(preferencias=Preferencias(caminho))
    responder(janela, cores_dialogo.Resposta(cores_dialogo.OK, LARANJA, "Outro"))
    janela.acao_novo_perfil.trigger()
    outra = abrir(preferencias=Preferencias(caminho))
    assert outra.perfil.nome == "Outro" and outra.tema.tinta == "#ff8800"
    assert peso(outra.veio) == j.PESO_NEGRITO


def test_preferencias_ilegiveis_avisam(abrir, tmp_path):
    caminho = tmp_path / "perfis.json"
    caminho.write_text("{", encoding="utf-8")
    janela = abrir(preferencias=Preferencias(caminho))
    assert "não puderam ser lidas" in janela.mensagem and janela.tema is j.visual.ESCURO


def test_dialogo_de_cores(app):
    dialogo = cores_dialogo.DialogoCores(None, "Título", BRANCO, nome="", extra="Seguir o perfil")
    ok = dialogo.botoes.button(cores_dialogo.QDialogButtonBox.Ok)
    assert not ok.isEnabled()                               # o perfil precisa de nome
    dialogo.campo_nome.setText("Nome")
    assert ok.isEnabled() and "21,0:1" in dialogo.contraste.text()
    dialogo.escolher_cor = lambda atual, _titulo: "#FFEE00" if atual == "#000000" else None
    dialogo.botao_texto.click()
    assert dialogo.cores() == Cores("#ffffff", "#ffee00") and "Pouco contraste" in dialogo.contraste.text()
    dialogo.botao_fundo.click()                             # cancelado: nada muda
    dialogo.negrito.setChecked(True)
    ok.click()
    assert dialogo.resposta() == cores_dialogo.Resposta(cores_dialogo.OK, Cores("#ffffff", "#ffee00", True), "Nome")
    dialogo.deleteLater()


def test_dialogo_de_card_sem_nome_e_botao_extra(app):
    dialogo = cores_dialogo.DialogoCores(None, "Título", LARANJA, extra="Seguir o perfil")
    assert dialogo.botoes.button(cores_dialogo.QDialogButtonBox.Ok).isEnabled()
    dialogo.botao_extra.click()
    assert dialogo.resposta() == cores_dialogo.Resposta(cores_dialogo.EXTRA, LARANJA, None)
    dialogo.deleteLater()


# ====================================================================== números das linhas

@pytest.mark.parametrize("linhas, esperado", [
    ([""], [None]), (["a"], [1]), (["a", "", "b", "  \t", "c"], [1, None, 2, None, 3]),
    (["", "", "x"], [None, None, 1]), ([" ", "y"], [None, 1])])
def test_numerar_so_as_linhas_escritas(linhas, esperado):
    assert j.numerar_linhas(linhas) == esperado


def test_numeros_acompanham_o_texto_e_nao_entram_nele(abrir):
    janela = abrir(Estado("um\n\ndois"))
    assert janela.veio.numeros() == [1, None, 2]
    janela.veio.setFocus()
    cursor = janela.veio.textCursor()
    cursor.setPosition(3)                                     # na linha vazia
    janela.veio.setTextCursor(cursor)
    digitar(janela, "x")
    assert janela.veio.numeros() == [1, 2, 3]
    assert janela.documento.estado.texto == "um\nx\ndois"     # os números são só de exibição
    janela.veio.grab()                                        # desenhar não falha
    conferir(janela)


def test_numeros_podem_ser_escondidos(abrir):
    janela = abrir()
    assert janela.acao_numeros.isChecked() and janela.veio.mostrar_numeros
    janela.acao_numeros.trigger()
    assert not janela.veio.mostrar_numeros
    janela.veio.grab()
    janela.acao_numeros.trigger()
    assert janela.veio.mostrar_numeros


# ====================================================================== situação no canto do menu

def test_situacao_fica_no_canto_do_menu_e_nao_no_rodape(abrir):
    janela = abrir()
    barra = janela.layout().menuBar()
    assert barra.cornerWidget(Qt.TopRightCorner) is janela.canto
    assert janela.canto.isAncestorOf(janela.aviso) and janela.canto.isAncestorOf(janela.titulo)
    # O rodapé só tem a barra de edição, que pode ser escondida, e a de localizar, que só aparece durante a busca;
    # a situação nunca vai para ele.
    assert janela.layout().count() == 3 and janela.layout().itemAt(2).widget() is janela.barra_edicao
    assert janela.layout().itemAt(1).widget() is janela.barra_localizar and janela.barra_localizar.isHidden()
    assert not janela.barra_edicao.isAncestorOf(janela.aviso)
    assert janela.aviso.text() == janela.mensagem == janela.AVISO


def test_aviso_longo_e_encurtado_com_o_texto_inteiro_na_dica(abrir):
    janela = abrir()
    longo = "início " + "x" * 400 + " fim"
    janela._avisar(longo)
    assert janela.mensagem == longo and janela.aviso.toolTip() == longo
    assert janela.aviso.text() != longo and janela.aviso.text().startswith("início") \
        and janela.aviso.text().endswith("fim")
    janela._avisar("curto")
    assert janela.aviso.text() == "curto" and janela.aviso.toolTip() == ""


def test_alerta_so_no_aviso_padrao_marcado(abrir):
    janela = abrir()
    janela.AVISO, janela.AVISO_ALERTA = "parado", True
    janela._avisar("parado")
    assert janela.aviso.property("alerta")
    janela._avisar("outra mensagem")
    assert not janela.aviso.property("alerta")


# ====================================================================== barra de edição

def aplicar_barra(janela):
    """Os pedidos da barra esperam a roda parar; nos testes, aplica na hora."""
    janela._espera_fonte.stop()
    janela._aplicar_texto_pendente()
    QApplication.processEvents()


def test_barra_muda_tamanho_peso_e_espaco_do_roteiro_e_dos_cards(abrir):
    janela = abrir(preferencias=Preferencias())
    barra = janela.barra_edicao
    assert barra.tamanho.text() == "14 pt" and barra.peso.text() == "Normal" and barra.espaco.text() == "Letras normais"
    barra.tamanho.acoes[20].trigger()
    assert barra.tamanho.text() == "20 pt" and janela.veio.font().pointSizeF() == 14   # ainda esperando
    aplicar_barra(janela)
    assert janela.veio.font().pointSizeF() == 20 and janela.preferencias.texto.tamanho == 20
    card = janela.esquerda.recortes[0].campo
    assert card.font().pointSizeF() == j.tamanho_do_card(janela.preferencias.texto) == 15.5
    barra.peso.acoes[300].trigger()
    barra.espaco.acoes[4].trigger()
    aplicar_barra(janela)
    assert peso(janela.veio) == 300 and peso(card) == 300
    assert janela.veio.font().letterSpacing() == 104 and card.font().letterSpacing() == 104


def test_roda_do_mouse_passa_para_o_vizinho_e_para_nos_extremos(abrir):
    janela = abrir(preferencias=Preferencias())
    barra = janela.barra_edicao
    for _ in range(3):
        barra.tamanho.passo.emit(1)                       # o mesmo sinal que a roda emite
    assert barra.tamanho.text() == "18 pt"                # 15, 16 e 18: os tamanhos da lista
    for _ in range(30):
        barra.peso.passo.emit(1)
    aplicar_barra(janela)
    assert janela.preferencias.texto.tamanho == 18 and janela.preferencias.texto.peso == 600


def test_atalhos_do_tamanho(abrir):
    janela = abrir(preferencias=Preferencias())
    janela.acao_aumentar.trigger()
    janela.acao_aumentar.trigger()
    janela.acao_diminuir.trigger()
    aplicar_barra(janela)
    assert janela.preferencias.texto.tamanho == 15
    janela.acao_tamanho_padrao.trigger()
    aplicar_barra(janela)
    assert janela.veio.font().pointSizeF() == 14


def test_negrito_da_barra_e_o_do_perfil_e_engrossa_o_peso(abrir):
    janela = abrir(preferencias=Preferencias())
    barra = janela.barra_edicao
    barra.peso.acoes[300].trigger()
    aplicar_barra(janela)
    barra.negrito.click()
    assert janela.perfil.cores.negrito and barra.negrito.isChecked()
    assert peso(janela.veio) == 600                       # fina + negrito: mais fina que o negrito comum
    janela.proximo_perfil()                               # o Claro tem o próprio negrito, desligado
    assert not barra.negrito.isChecked() and peso(janela.veio) == 300 and barra.perfil.text() == "Claro"


def test_contagem_de_palavras_do_roteiro_e_da_selecao(abrir):
    janela = abrir(Estado("um dois  três\n\nquatro", (Card("e1", "palavras do card não contam"),)),
                   preferencias=Preferencias())
    assert janela.barra_edicao.palavras.text() == "4 palavras · ~0:02 de fala"   # a 150 por minuto
    cursor = janela.veio.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(8, cursor.MoveMode.KeepAnchor)
    janela.veio.setTextCursor(cursor)
    janela._contar_palavras()
    assert janela.barra_edicao.palavras.text() == "2 palavras selecionadas de 4 · ~0:01"


def test_barra_pode_ser_escondida_e_a_escolha_fica_gravada(abrir, tmp_path):
    caminho = tmp_path / "perfis.json"
    janela = abrir(preferencias=Preferencias(caminho))
    janela.acao_barra.trigger()
    assert janela.barra_edicao.isHidden()
    janela.barra_edicao.tamanho.acoes[18].trigger()
    aplicar_barra(janela)
    lidas = Preferencias(caminho)
    assert not lidas.barra_edicao and lidas.texto.tamanho == 18
    outra = abrir(preferencias=lidas)
    assert outra.barra_edicao.isHidden() and outra.veio.font().pointSizeF() == 18


# ====================================================================== texto aparado

def teclar(editor, *teclas):
    for tecla in teclas:
        if isinstance(tecla, str):
            QTest.keyClicks(editor, tecla)
        else:
            QTest.keyClick(editor, tecla)
    QApplication.processEvents()


def test_varios_enters_viram_uma_linha_vazia(abrir):
    janela = abrir(Estado("um"))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    teclar(janela.veio, Qt.Key_Return, Qt.Key_Return, Qt.Key_Return, Qt.Key_Return, "dois")
    assert janela.documento.estado.texto == "um\n\ndois"
    assert janela.veio.numeros() == [1, None, 2]
    conferir(janela)


def test_enter_apara_os_espacos_e_um_ctrl_z_desfaz_tudo(abrir):
    janela = abrir(Estado("um"))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    teclar(janela.veio, "   ")
    janela.documento.encerrar_digitacao()
    teclar(janela.veio, Qt.Key_Return)
    assert janela.documento.estado.texto == "um\n"
    janela.desfazer()
    assert janela.documento.estado.texto == "um   "     # o Enter e o acabamento saem juntos
    conferir(janela)


def test_abrir_espaco_entre_dois_paragrafos(abrir):
    janela = abrir(Estado("A\n\nB"))
    janela.veio.posicionar(1)
    teclar(janela.veio, Qt.Key_Return, Qt.Key_Return, "C")
    assert janela.documento.estado.texto == "A\n\nC\n\nB"
    teclar(janela.veio, Qt.Key_Return, Qt.Key_Return)   # a linha do cursor separa enquanto se está nela
    assert janela.documento.estado.texto == "A\n\nC\n\n\n\nB"
    teclar(janela.veio, Qt.Key_Down, Qt.Key_Down)        # ao sair dela, as vazias em volta são juntadas
    assert janela.documento.estado.texto == "A\n\nC\n\nB"
    assert janela.veio.textCursor().block().text() == "B"
    total = janela.documento.total_desfazer
    janela.desfazer()                                    # o último Enter e o acabamento saem juntos
    assert janela.documento.estado.texto == "A\n\nC\n\n\nB" and janela.documento.total_desfazer == total - 1
    conferir(janela)


def test_enter_no_comeco_do_texto_abre_a_linha_so_enquanto_o_cursor_esta_nela(abrir):
    """Mudou em 10/12: antes não abria nada, e não havia como escrever uma nova linha 1."""
    janela = abrir(Estado("A"))
    teclar(janela.veio, Qt.Key_Return)
    assert janela.documento.estado.texto == "\nA" and janela.veio.posicao() == 0
    teclar(janela.veio, Qt.Key_Down)
    assert janela.documento.estado.texto == "A"
    conferir(janela)


def test_apagar_um_paragrafo_junta_as_vazias(abrir):
    janela = abrir(Estado("A\n\nX\n\nB"))
    cursor = janela.veio.textCursor()
    cursor.setPosition(2)
    cursor.setPosition(4, QTextCursor.MoveMode.KeepAnchor)   # "X" e a quebra depois dele
    janela.veio.setTextCursor(cursor)
    teclar(janela.veio, Qt.Key_Delete)
    assert janela.documento.estado.texto == "A\n\n\nB"        # o cursor ainda está na linha
    teclar(janela.veio, Qt.Key_Up)
    assert janela.documento.estado.texto == "A\n\nB"
    conferir(janela)


def test_espaco_no_fim_sai_quando_o_cursor_sai_e_andar_nao_mexe_em_texto_antigo(abrir):
    antigo = "velho  \n\n\n\nX\n"
    janela = abrir(Estado(antigo + "A\nB"))
    janela.veio.posicionar(len(antigo + "A"))
    teclar(janela.veio, " ")
    assert janela.documento.estado.texto == antigo + "A \nB"      # o espaço antes da próxima palavra fica
    teclar(janela.veio, Qt.Key_Down)
    assert janela.documento.estado.texto == antigo + "A\nB"
    for _ in range(6):
        teclar(janela.veio, Qt.Key_Up)                   # passar pelas vazias antigas não muda nada
    assert janela.documento.estado.texto == antigo + "A\nB"
    conferir(janela)


def test_acabamento_ao_sair_do_editor(abrir):
    janela = abrir(Estado("A", INICIAL.esquerda))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    teclar(janela.veio, Qt.Key_Return, Qt.Key_Return)
    assert janela.documento.estado.texto == "A\n\n"
    focar_card(janela, "e1")
    QTest.qWait(10)
    assert janela.documento.estado.texto == "A"          # sem o cursor, as vazias do fim saem
    conferir(janela)


def test_colar_texto_baguncado(abrir):
    janela = abrir(Estado("A"))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    dados = QMimeData()
    dados.setText("  \n\n\nB  \n\n\n\nC\t\n\n")
    janela.veio.insertFromMimeData(dados)
    QApplication.processEvents()
    assert janela.documento.estado.texto == "A\n\nB\n\nC\n\n"     # fica a linha do cursor, para seguir
    janela.desfazer()
    assert janela.documento.estado.texto == "A"
    conferir(janela)


def test_card_tambem_e_aparado(abrir):
    janela = abrir()
    campo = janela.esquerda.recortes[0].campo
    campo.setFocus()
    campo.moveCursor(QTextCursor.MoveOperation.End)
    teclar(campo, "  ", Qt.Key_Return, Qt.Key_Return, Qt.Key_Return, "x")
    assert janela.documento.estado.esquerda[0].texto == "E1\n\nx"
    conferir(janela)


def test_comando_apara_o_texto_existente_em_um_passo(abrir):
    janela = abrir(Estado("\n\nA  \n\n\n\nB\n\n"))
    janela.acao_aparar.trigger()
    assert janela.documento.estado.texto == "A\n\nB"
    conferir(janela)
    janela.acao_aparar.trigger()
    assert janela.mensagem == "O texto já está aparado."
    janela.desfazer()
    assert janela.documento.estado.texto == "\n\nA  \n\n\n\nB\n\n"
    conferir(janela)


def test_enter_em_linha_vazia_cria_a_linha_e_mantem_o_formato(abrir):
    """No Qt 6.12, o Enter numa linha vazia com formato de parágrafo só zerava o formato dela."""
    janela = abrir(Estado("A\nB"))
    janela.veio.posicionar(1)
    teclar(janela.veio, Qt.Key_Return, Qt.Key_Return)
    assert janela.documento.estado.texto == "A\n\n\nB"            # a linha do cursor separa: ainda vale
    bloco = janela.veio.document().firstBlock()
    margens = set()
    while bloco.isValid():
        margens.add(bloco.blockFormat().bottomMargin())
        bloco = bloco.next()
    assert margens == {16}
    conferir(janela)


# ====================================================================== tempo de fala

def test_duracao_de_cada_sequencia_e_tempo_na_barra(abrir):
    prefs = Preferencias()
    janela = abrir(Estado(" ".join(["p"] * 30) + "\n" + " ".join(["p"] * 45) + "\n\n" + " ".join(["p"] * 150)),
                   preferencias=prefs)
    assert janela.veio.duracoes() == [30, None, None, 60]           # em segundos, a 150 palavras por minuto
    assert janela.barra_edicao.palavras.text() == "225 palavras · ~1:30 de fala"
    janela.barra_edicao.fala.acoes[100].trigger()
    assert prefs.fala_ppm == 100 and janela.barra_edicao.fala.text() == "100 ppm"
    assert janela.veio.duracoes() == [45, None, None, 90]
    assert janela.barra_edicao.palavras.text() == "225 palavras · ~2:15 de fala"
    janela.veio.grab()                                   # pinta a margem sem erro
    margem = lambda: janela.veio.document().rootFrame().frameFormat().rightMargin()   # noqa: E731
    assert margem() == j.MARGEM_DURACAO
    total = janela.documento.total_desfazer
    janela.acao_duracao.trigger()
    assert janela.veio.fala_ppm is None and not prefs.duracao_na_margem and margem() == j.visual.MARGEM_PAGINA
    assert janela.documento.total_desfazer == total     # mudar a margem não é uma edição
    janela.veio.grab()
    conferir(janela)


def test_duracao_acompanha_a_edicao_e_a_roda_muda_a_velocidade(abrir):
    janela = abrir(Estado("um dois"), preferencias=Preferencias())
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    teclar(janela.veio, " tres", Qt.Key_Return, Qt.Key_Return, "quatro")
    assert janela.veio.duracoes() == [pytest.approx(1.2), None, pytest.approx(0.4)]   # 3 e 1 palavras a 150 ppm
    janela.barra_edicao.fala.passo.emit(1)
    janela.barra_edicao.fala.passo.emit(1)
    assert janela.preferencias.fala_ppm == 170
    for _ in range(20):
        janela.barra_edicao.fala.passo.emit(1)
    assert janela.preferencias.fala_ppm == 200


def test_velocidade_gravada_e_valor_estranho_volta_ao_padrao(tmp_path):
    import json
    from evr.tempo_fala import VELOCIDADE_PADRAO
    caminho = tmp_path / "perfis.json"
    prefs = Preferencias(caminho)
    prefs.definir_fala(120)
    prefs.mostrar_duracao_na_margem(False)
    lidas = Preferencias(caminho)
    assert lidas.fala_ppm == 120 and not lidas.duracao_na_margem
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados["exibicao"]["fala_ppm"] = 999
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    assert Preferencias(caminho).fala_ppm == VELOCIDADE_PADRAO


# ====================================================================== formatação de trechos

from evr import formato as fmt  # noqa: E402


def test_negrito_na_selecao_um_passo_e_desfazer(abrir):
    janela = abrir(Estado("um dois tres"))
    selecionar(janela, 3, 7)
    tecla(janela, Qt.Key_B, CTRL)
    assert janela.documento.estado.formatos == ((3, 7, fmt.NEGRITO),)
    assert janela.veio.barra.botoes_estilo[fmt.NEGRITO].isChecked() and janela.acoes_estilo[fmt.NEGRITO].isChecked()
    assert janela.veio.trecho() == (3, 7)                # a seleção continua
    conferir(janela)
    tecla(janela, Qt.Key_B, CTRL)                        # tudo já em negrito: desliga, como no Word
    assert janela.documento.estado.formatos == ()
    janela.desfazer()
    assert janela.documento.estado.formatos == ((3, 7, fmt.NEGRITO),)
    conferir(janela)


def test_botoes_da_caixa_e_limpar(abrir):
    janela = abrir(Estado("um dois tres"))
    selecionar(janela, 0, 7)
    for estilo in (fmt.ITALICO, fmt.SUBLINHADO, fmt.MARCA):
        QTest.mouseClick(janela.veio.barra.botoes_estilo[estilo], Qt.LeftButton)
    assert janela.documento.estado.formatos == ((0, 7, fmt.ITALICO), (0, 7, fmt.SUBLINHADO), (0, 7, fmt.MARCA))
    conferir(janela)
    tecla(janela, Qt.Key_Space, CTRL)
    assert janela.documento.estado.formatos == ()
    conferir(janela)


def test_digitar_depois_do_negrito_continua_em_negrito(abrir):
    janela = abrir(Estado("ab", formatos=((0, 2, fmt.NEGRITO),)))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    teclar(janela.veio, "cd")
    assert janela.documento.estado.formatos == ((0, 4, fmt.NEGRITO),)
    conferir(janela)


def test_ctrl_b_sem_selecao_vale_para_o_que_se_digita(abrir):
    janela = abrir(Estado("ab"))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    tecla(janela, Qt.Key_B, CTRL)
    teclar(janela.veio, "xy")
    tecla(janela, Qt.Key_B, CTRL)
    teclar(janela.veio, "z")
    assert janela.documento.estado.texto == "abxyz" and janela.documento.estado.formatos == ((2, 4, fmt.NEGRITO),)
    conferir(janela)


def test_formatacao_no_card_e_ao_guardar_e_voltar(abrir):
    janela = abrir(Estado("um dois tres", formatos=((3, 7, fmt.NEGRITO),)))
    selecionar(janela, 3, 7)
    janela._guardar("esquerda")
    card = janela.documento.estado.esquerda[0]
    assert card.formatos == ((0, 4, fmt.NEGRITO),)
    conferir(janela)
    selecionar_no_card(janela, card.id, 0, 2)
    tecla(janela, Qt.Key_I, CTRL)
    assert janela.documento.estado.esquerda[0].formatos == ((0, 4, fmt.NEGRITO), (0, 2, fmt.ITALICO))
    conferir(janela)
    janela.desfazer()
    janela.desfazer()
    assert janela.documento.estado.formatos == ((3, 7, fmt.NEGRITO),)
    conferir(janela)


def test_aparar_mantem_a_formatacao(abrir):
    janela = abrir(Estado("ab", formatos=((0, 2, fmt.NEGRITO),)))
    janela.veio.moveCursor(QTextCursor.MoveOperation.End)
    tecla(janela, Qt.Key_B, CTRL)                        # sai do negrito antes dos espaços
    teclar(janela.veio, "  ", Qt.Key_Return, "c")
    assert janela.documento.estado.texto == "ab\nc"
    assert janela.documento.estado.formatos == ((0, 2, fmt.NEGRITO),)
    conferir(janela)


def test_formatacao_vem_do_documento_ao_abrir_e_negrito_engrossa_o_peso(abrir):
    janela = abrir(Estado("um dois", formatos=((3, 7, fmt.NEGRITO), (0, 2, fmt.MARCA))), preferencias=Preferencias())
    conferir(janela)
    cursor = janela.veio.textCursor()
    cursor.setPosition(5)
    assert j._peso(cursor.charFormat().font()) == 700
    janela.definir_negrito(True)                         # o negrito do perfil: o trecho fica ainda mais grosso
    cursor = janela.veio.textCursor()
    cursor.setPosition(5)
    assert cursor.charFormat().fontWeight() == 900
    conferir(janela)


# ====================================================================== BarraFormato

def _mouse(veio, tipo, ponto, botoes):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    vp = veio.viewport()
    botao = Qt.LeftButton if tipo != QEvent.MouseMove else Qt.NoButton
    QApplication.sendEvent(vp, QMouseEvent(tipo, QPointF(ponto), QPointF(vp.mapToGlobal(ponto)), botao, botoes,
                                           Qt.NoModifier))
    QApplication.processEvents()


def _ponto(veio, posicao):
    cursor = QTextCursor(veio.document())
    cursor.setPosition(posicao)
    return veio.cursorRect(cursor)


@pytest.mark.parametrize("sobe", [True, False])
def test_barra_formato_espera_soltar_e_o_proximo_movimento(abrir, sobe):
    from PySide6.QtCore import QEvent
    linha = "linha com algum texto para selecionar\n"
    janela = abrir(Estado(linha * 12))
    veio, barra = janela.veio, janela.veio.barra
    assert barra.objectName() == "barra_formato" and barra.accessibleName() == "BarraFormato"
    inicio, fim = len(linha) * 5 + 2, len(linha) * 5 + 20         # uma linha só, como na maioria das vezes
    _mouse(veio, QEvent.MouseButtonPress, _ponto(veio, inicio).center(), Qt.LeftButton)
    _mouse(veio, QEvent.MouseMove, _ponto(veio, fim).center(), Qt.LeftButton)
    assert veio.textCursor().hasSelection() and not barra.isVisible()   # botão apertado: ainda não
    soltou = _ponto(veio, fim).center()
    _mouse(veio, QEvent.MouseButtonRelease, soltou, Qt.NoButton)
    assert not barra.isVisible()                                         # espera o próximo movimento
    _mouse(veio, QEvent.MouseMove, soltou + QPoint(30, -12 if sobe else 12), Qt.NoButton)
    assert barra.isVisible()
    rect = _ponto(veio, inicio)
    if sobe:
        assert barra.geometry().bottom() < rect.top()
    else:
        assert barra.y() > rect.bottom()
    # Centrada no mouse, sem sair da página (com fontes mais largas, como no Windows, ela encosta na margem).
    largura = barra.width()
    esperado = max(4, min(soltou.x() + 30 - largura // 2, veio.viewport().width() - largura - 12))
    assert abs(barra.x() - esperado) <= 1
    assert "rgba(" in janela.styleSheet() and ", 217)" in janela.styleSheet()   # fundo com 85% de opacidade


def test_barra_formato_aparece_se_o_mouse_ficar_parado(abrir):
    from PySide6.QtCore import QEvent
    janela = abrir(Estado("um texto qualquer para selecionar"))
    veio = janela.veio
    _mouse(veio, QEvent.MouseButtonPress, _ponto(veio, 2).center(), Qt.LeftButton)
    _mouse(veio, QEvent.MouseMove, _ponto(veio, 12).center(), Qt.LeftButton)
    _mouse(veio, QEvent.MouseButtonRelease, _ponto(veio, 12).center(), Qt.NoButton)
    assert not veio.barra.isVisible()
    QTest.qWait(j.visual.ESPERA_BARRA_MS + 150)
    assert veio.barra.isVisible()


def test_barra_formato_pelo_teclado_segue_a_direcao_da_selecao(abrir):
    linha = "linha com algum texto para selecionar\n"
    janela = abrir(Estado(linha * 12))
    veio, barra = janela.veio, janela.veio.barra
    veio.posicionar(len(linha) * 5 + 3)
    tecla(janela, Qt.Key_Down, SHIFT)
    assert barra.isVisible() and barra.y() > _ponto(veio, veio.posicao()).bottom()
    veio.posicionar(len(linha) * 5 + 3)
    tecla(janela, Qt.Key_Up, SHIFT)
    assert barra.isVisible() and barra.geometry().bottom() < _ponto(veio, veio.posicao()).top()


# ====================================================================== mostrar espaços

def _mostra_espacos(editor) -> bool:
    editor.viewport().grab()                             # desenha (pontos, setas e ¶) sem erro
    return editor.mostrar_espacos


def test_mostrar_espacos_comeca_desligado_e_vale_para_roteiro_e_cards(abrir, tmp_path):
    caminho = tmp_path / "perfis.json"
    janela = abrir(Estado("a b\tc 🎬 d\n\nfim", INICIAL.esquerda), preferencias=Preferencias(caminho))
    barra = janela.barra_edicao
    assert not barra.espacos.isChecked() and not janela.acao_espacos.isChecked() and not _mostra_espacos(janela.veio)
    barra.espacos.click()
    assert janela.acao_espacos.isChecked() and _mostra_espacos(janela.veio)
    assert all(_mostra_espacos(r.campo) for r in janela.esquerda.recortes)
    selecionar(janela, 0, 1)
    janela._guardar("direita")                           # um card que nasce depois também mostra
    assert _mostra_espacos(janela.direita.recortes[0].campo)
    assert janela.documento.estado.texto == " b\tc 🎬 d\n\nfim"     # só a tela muda
    conferir(janela)
    assert Preferencias(caminho).mostrar_espacos
    janela.acao_espacos.trigger()                        # pelo menu Exibir
    assert not barra.espacos.isChecked() and not _mostra_espacos(janela.veio)
    assert not Preferencias(caminho).mostrar_espacos


# ====================================================================== marcações, escaleta, exportar e localizar

def test_nao_falado_sem_selecao_marca_a_linha_e_sai_do_tempo(abrir):
    janela = abrir(Estado("um dois tres\ncorta para a tela\nquatro"), preferencias=Preferencias())
    selecionar(janela, 15)                               # cursor na segunda linha
    janela.acoes_marcacao[fmt.NOTA].trigger()
    assert janela.documento.estado.formatos == ((13, 30, fmt.NOTA),)
    janela._contar_palavras()
    assert janela.barra_edicao.palavras.text().startswith("4 palavras")
    assert janela.veio.duracoes() == [pytest.approx(1.6), None, None]   # 4 palavras a 150 ppm, uma sequência
    janela.acoes_marcacao[fmt.NOTA].trigger()            # de novo: desmarca
    assert janela.documento.estado.formatos == ()
    janela.desfazer()
    assert janela.documento.estado.formatos == ((13, 30, fmt.NOTA),)
    conferir(janela)


def test_nao_falado_com_selecao_marca_so_o_trecho(abrir):
    janela = abrir(Estado("fala (pausa) fala"))
    selecionar(janela, 5, 12)
    janela.marcar(fmt.NOTA)
    assert janela.documento.estado.formatos == ((5, 12, fmt.NOTA),)
    conferir(janela)


def test_titulo_de_secao_vale_para_as_linhas_inteiras(abrir):
    janela = abrir(Estado("Abertura\nfala\nBloco dois\nfala"))
    selecionar(janela, 2, 4)                             # parte da primeira linha
    janela.marcar(fmt.SECAO)
    assert janela.documento.estado.formatos == ((0, 8, fmt.SECAO),)
    selecionar(janela, 14, 18)                           # parte de "Bloco dois"
    janela.marcar(fmt.SECAO)
    assert janela.documento.estado.formatos == ((0, 8, fmt.SECAO), (14, 24, fmt.SECAO))
    selecionar(janela, 9, 14)                            # "fala\n": termina logo depois da quebra, não leva a seguinte
    janela.marcar(fmt.SECAO)
    assert janela.documento.estado.formatos == ((0, 8, fmt.SECAO), (9, 13, fmt.SECAO), (14, 24, fmt.SECAO))
    conferir(janela)


def test_marcar_linha_vazia_avisa_e_nao_muda_nada(abrir):
    janela = abrir(Estado("a\n\nb"))
    selecionar(janela, 2)
    janela.marcar(fmt.SECAO)
    assert janela.documento.estado.formatos == () and "vazia" in janela.mensagem


def test_marcacoes_no_card_e_ao_guardar(abrir):
    janela = abrir(Estado("fala nota", formatos=((5, 9, fmt.NOTA),)))
    selecionar(janela, 0, 9)
    janela._para_lado("esquerda")
    card = janela.documento.estado.esquerda[0]
    assert card.formatos == ((5, 9, fmt.NOTA),)
    conferir(janela)


def test_inserir_tempo_fixo_no_cursor(abrir):
    janela = abrir(Estado("Intervalo\nfala"), preferencias=Preferencias())
    janela.pedir_tempo = lambda _pai: "5:00"
    selecionar(janela, 9)                                # fim de "Intervalo"
    janela.inserir_tempo_fixo()
    estado = janela.documento.estado
    assert estado.texto == "Intervalo +5:00\nfala" and estado.formatos == ((10, 15, fmt.NOTA),)
    janela._contar_palavras()
    assert janela.barra_edicao.palavras.text() == "2 palavras · ~5:01 de fala"   # "Intervalo" ainda é falado
    janela.pedir_tempo = lambda _pai: "abc"
    janela.inserir_tempo_fixo()
    assert janela.documento.estado == estado and "inválido" in janela.mensagem
    janela.pedir_tempo = lambda _pai: None               # desistiu
    janela.inserir_tempo_fixo()
    assert janela.documento.estado == estado
    janela.desfazer()
    assert janela.documento.estado.texto == "Intervalo\nfala"
    conferir(janela)


def test_escaleta_leva_o_cursor_a_secao(abrir):
    janela = abrir(Estado("intro\nAbertura\nfala\nFim", formatos=((6, 14, fmt.SECAO), (20, 23, fmt.SECAO))),
                   preferencias=Preferencias())
    recebido = []

    def falso(_pai, linhas, ppm):
        recebido.append(([l.titulo for l in linhas], ppm))
        return 3

    janela.mostrar_dialogo_escaleta = falso
    janela.mostrar_escaleta()
    assert recebido == [([None, "Abertura", None, "Fim"], 150)]
    assert janela.veio.posicao() == 20 and janela.veio.hasFocus()


def test_dialogo_da_escaleta_copia_capitulos_e_escaleta(app):
    from evr import escaleta as esc
    from evr import escaleta_dialogo
    from PySide6.QtCore import QTime
    texto = "Abertura\n" + " ".join(["p"] * 150) + "\nIntervalo +5:00\nFim"
    i, f = texto.index("Intervalo"), texto.index("Fim")
    formatos = ((0, 8, fmt.SECAO), (i, i + 15, fmt.SECAO), (f, f + 3, fmt.SECAO))
    dialogo = escaleta_dialogo.DialogoEscaleta(None, esc.analisar(texto, formatos), 150)
    assert dialogo.lista.topLevelItemCount() == 3 and dialogo.lista.isColumnHidden(1)
    dialogo.copiar_capitulos.click()
    assert QApplication.clipboard().text() == "0:00 Abertura\n1:00 Intervalo\n6:00 Fim\n"
    dialogo.usar_horario.setChecked(True)
    dialogo.horario.setTime(QTime(20, 0))
    assert dialogo.lista.topLevelItem(2).text(1) == "20:06"
    dialogo.copiar_escaleta.click()
    assert QApplication.clipboard().text().splitlines()[1] == "1:00\t20:01\tIntervalo\t~5:00"
    dialogo.lista.setCurrentItem(dialogo.lista.topLevelItem(1))
    dialogo.ir.click()
    assert dialogo.escolhida == 2
    vazio = escaleta_dialogo.DialogoEscaleta(None, esc.analisar("só fala", ()), 150)
    assert not vazio.copiar_capitulos.isEnabled() and not vazio.vazio.isHidden()
    for d in (dialogo, vazio):
        d.deleteLater()


def test_exportar_fala(abrir, tmp_path):
    janela = abrir(Estado("Abertura\nOlá (sorri) gente", (Card("e1", "card fora"),),
                          formatos=((13, 20, fmt.NOTA), (0, 8, fmt.SECAO))))
    janela.pedir_destino_fala = lambda _pai, _sugestao: str(tmp_path / "saida")
    janela.exportar_fala()
    assert (tmp_path / "saida.txt").read_text(encoding="utf-8") == "Olá gente\n"
    janela.pedir_destino_fala = lambda _pai, _sugestao: None
    janela.exportar_fala()                               # desistiu: nada muda
    janela.pedir_destino_fala = lambda _pai, _sugestao: str(tmp_path / "nao-existe" / "x.txt")
    janela.exportar_fala()
    assert "não foi exportada" in janela.mensagem


def test_exportar_sem_fala_avisa(abrir):
    janela = abrir(Estado("nota", formatos=((0, 4, fmt.NOTA),)))
    janela.pedir_destino_fala = lambda *_a: pytest.fail("não deveria perguntar")
    janela.exportar_fala()
    assert "Não há fala" in janela.mensagem


def test_localizar_no_roteiro_e_nos_cards(abrir):
    janela = abrir(Estado("Ação e acao", (Card("e1", "outra AÇÃO"),)))
    selecionar(janela, 0)
    janela.acao_localizar.trigger()
    QApplication.processEvents()
    assert janela.barra_localizar.isVisible() and janela.barra_localizar.campo.hasFocus()
    QTest.keyClicks(janela.barra_localizar.campo, "acao")
    QApplication.processEvents()
    assert janela.veio.trecho() == (0, 4) and janela.barra_localizar.situacao.text() == "1 de 3"
    assert not janela.veio.barra.isVisible()             # a barra de formatação não cobre o resultado
    QTest.keyClick(janela.barra_localizar.campo, Qt.Key_Return)
    assert janela.veio.trecho() == (7, 11)
    QTest.keyClick(janela.barra_localizar.campo, Qt.Key_Return)
    campo = janela.esquerda.recorte("e1").campo
    assert campo.trecho() == (6, 10) and janela.barra_localizar.situacao.text() == "3 de 3"
    QTest.keyClick(janela.barra_localizar.campo, Qt.Key_Return, SHIFT)
    assert janela.veio.trecho() == (7, 11)
    QTest.keyClick(janela.barra_localizar.campo, Qt.Key_Escape)
    QApplication.processEvents()
    assert not janela.barra_localizar.isVisible() and janela.veio.hasFocus() and janela.veio.trecho() == (7, 11)
    janela.acao_proximo.trigger()                        # F3, com a barra fechada: continua a busca
    assert campo.hasFocus() and campo.trecho() == (6, 10)
    QTest.keyClicks(janela.barra_localizar.campo, "zzz")
    janela.localizar()
    assert janela.barra_localizar.situacao.text() == "Nenhum resultado"
    assert janela.documento.total_desfazer == 0          # buscar nunca muda o documento
    conferir(janela)


def test_enter_depois_do_titulo_volta_ao_texto_comum(abrir):
    janela = abrir(Estado("Abertura", formatos=((0, 8, fmt.SECAO),)))
    selecionar(janela, 8)
    tecla(janela, Qt.Key_Return)
    digitar(janela, "fala")
    estado = janela.documento.estado
    assert estado.texto == "Abertura\nfala" and estado.formatos == ((0, 8, fmt.SECAO),)
    assert fmt.SECAO not in janela.veio.estilos_ao_digitar()
    conferir(janela)


def test_enter_no_meio_do_titulo_mantem_as_duas_partes(abrir):
    janela = abrir(Estado("Parte um", formatos=((0, 8, fmt.NEGRITO), (0, 8, fmt.SECAO))))
    selecionar(janela, 5)
    tecla(janela, Qt.Key_Return)
    digitar(janela, "x")                                 # no começo da segunda parte, que continua título
    assert janela.documento.estado.texto == "Parte\nx um"
    assert janela.documento.estado.formatos == ((0, 5, fmt.NEGRITO), (6, 10, fmt.NEGRITO),
                                                (0, 5, fmt.SECAO), (6, 10, fmt.SECAO))
    conferir(janela)


def test_enter_depois_de_titulo_em_negrito_mantem_o_negrito(abrir):
    janela = abrir(Estado("Abertura", formatos=((0, 8, fmt.NEGRITO), (0, 8, fmt.SECAO))))
    selecionar(janela, 8)
    tecla(janela, Qt.Key_Return)
    digitar(janela, "fala")
    assert janela.documento.estado.formatos == ((0, 8, fmt.NEGRITO), (9, 13, fmt.NEGRITO), (0, 8, fmt.SECAO))
    conferir(janela)


def test_enter_no_comeco_do_texto_cria_a_linha_1(abrir):
    janela = abrir(Estado("Abertura\nfala", formatos=((0, 8, fmt.SECAO),)))
    selecionar(janela, 0)
    tecla(janela, Qt.Key_Return)
    assert janela.documento.estado.texto == "\nAbertura\nfala" and janela.veio.posicao() == 0
    digitar(janela, "nova")
    estado = janela.documento.estado
    assert estado.texto == "nova\nAbertura\nfala" and estado.formatos == ((5, 13, fmt.SECAO),)
    conferir(janela)


def test_enter_no_comeco_sem_escrever_e_aparado_ao_sair(abrir):
    janela = abrir(Estado("abc\ndef"))
    selecionar(janela, 0)
    tecla(janela, Qt.Key_Return)
    tecla(janela, Qt.Key_Down)
    assert janela.documento.estado.texto == "abc\ndef"
    conferir(janela)


def test_enter_no_comeco_de_linha_depois_de_linha_vazia(abrir):
    janela = abrir(Estado("a\n\nb"))
    selecionar(janela, 3)
    tecla(janela, Qt.Key_Return)
    digitar(janela, "novo")
    assert janela.documento.estado.texto == "a\n\nnovo\nb"
    conferir(janela)


def test_enter_no_comeco_de_linha_do_meio_leva_o_cursor_com_o_texto(abrir):
    janela = abrir(Estado("abc\ndef"))
    selecionar(janela, 4)
    tecla(janela, Qt.Key_Return)
    assert janela.documento.estado.texto == "abc\n\ndef" and janela.veio.posicao() == 5


@pytest.mark.parametrize("colado", ["x", "﻿x"])                # o mesmo texto, ou igual depois de limpo
@pytest.mark.parametrize("onde", ["roteiro", "card"])
def test_colar_o_mesmo_texto_sobre_formatacao_nao_desalinha_a_tela(abrir, onde, colado):
    """O Qt troca o trecho formatado pelo colado, sem formatação; o documento não muda, e a tela volta a mostrá-lo."""
    italico = ((0, 1, "italico"),)
    if onde == "roteiro":
        janela = abrir(Estado("x", formatos=italico))
        selecionar(janela, 0, 1)
    else:
        janela = abrir(Estado("t", (Card("c", "x", formatos=italico),)))
        selecionar_no_card(janela, "c", 0, 1)
    QApplication.clipboard().setText(colado)
    tecla(janela, Qt.Key_V, CTRL)
    QApplication.processEvents()
    assert janela.documento.total_desfazer == 0
    conferir(janela)


@pytest.mark.parametrize("familia, tamanho", [(j.visual.LEITURA, 10), (j.visual.INTERFACE, 12.5)])
def test_card_mostra_todas_as_linhas_com_medidas_fracionarias(abrir, familia, tamanho):
    """O editor arredonda a altura de cada linha para cima: com estas fontes (e no Windows), o lineSpacing() inteiro
    deixava o card 1 px menor por linha, com rolagem já na segunda."""
    janela = abrir(Estado("x", (Card("c", "1\n2\n3\n4"),)))
    recorte = janela.esquerda.recortes[0]
    recorte.campo.setFont(j.visual.fonte(familia, tamanho))
    recorte._dispor()
    QApplication.processEvents()
    assert tudo_visivel(recorte.campo)
