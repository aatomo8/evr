"""Metadados do projeto: campos livres (chave → texto ou lista de textos), no documento e no arquivo."""

import pytest

from evr import arquivo as a
from evr.documento import Documento, ErroOperacao, Estado

DIFICEIS = (
    ("tema", "um texto qualquer"),
    ("Chave com espaço e acentuação", 'aspas " e barra \\ e emoji 🎬'),
    ("lista", ("item um", "item; com ponto e vírgula", "")),
    ("vazia", ()),
    ("controle", "a\tb\x01c\x7fd"),
    ('chave "com" aspas', "\\"),
    ("+++", "+++"),
    ("[metadados]", "formato = \"x\""),
)


def test_definir_e_desfazer():
    doc = Documento(Estado("x"))
    doc.definir_metadados((("tema", "a"), ("lista", ("b", "c"))))
    assert doc.estado.metadados == (("tema", "a"), ("lista", ("b", "c")))
    assert doc.definir_metadados((("tema", "a"), ("lista", ("b", "c")))) == ()   # igual: nenhum passo
    doc.desfazer()
    assert doc.estado.metadados == ()
    doc.refazer()
    assert doc.estado.metadados == (("tema", "a"), ("lista", ("b", "c")))


@pytest.mark.parametrize("metadados", [
    (("", "a"),), ((" a", "b"),), (("a", "x"), ("a", "y")), (("a", "linha\noutra"),), (("a", 1),),
    (("a", ("b", 2)),), (("a", ["lista"]),), (("a",),)])
def test_metadados_invalidos_sao_recusados(metadados):
    doc = Documento(Estado())
    with pytest.raises(ErroOperacao):
        doc.definir_metadados(metadados)
    assert doc.total_desfazer == 0


def test_volta_identico_no_arquivo(tmp_path):
    estado = Estado("texto", metadados=DIFICEIS)
    a.salvar(tmp_path / "roteiro.md", estado)
    assert a.abrir(tmp_path / "roteiro.md") == estado


def test_cabecalho_gravado():
    texto = a.serializar(Estado("x", metadados=(("tema", "a"), ("público alvo", ("b", "c")))))
    assert texto.startswith('+++\nformato = "evr/1"\n\n[metadados]\ntema = "a"\n"público alvo" = ["b", "c"]\n+++\n')
    assert a.serializar(Estado("x")).startswith('+++\nformato = "evr/1"\n+++\n')   # sem metadados, como antes


@pytest.mark.parametrize("cabecalho", [
    '+++\nformato = "evr/1"\noutro = 1\n+++',                     # campo desconhecido
    '+++\nformato = "evr/1"\n\n[metadados]\nnumero = 3\n+++',        # só texto ou lista de textos
    '+++\nformato = "evr/1"\n\n[metadados]\nx = ["a", 2]\n+++',
    '+++\nformato = "evr/1"\n\n[metadados]\nx = "a\\nb"\n+++',       # numa linha só
    '+++\nformato = "evr/1"\n\n[metadados]\nx = "a"\nx = "b"\n+++',  # chave repetida
    '+++\nformato = "evr/1"\nmetadados = 3\n+++',
    '+++\nformato = "evr/1"\n\n[metadados]\n" x" = "a"\n+++',      # espaço na ponta da chave
])
def test_cabecalho_invalido_e_recusado(cabecalho):
    base = a.serializar(Estado("x"))
    with pytest.raises(a.ErroArquivo):
        a.interpretar(base.replace('+++\nformato = "evr/1"\n+++', cabecalho, 1))


# ====================================================================== tela

pytest.importorskip("PySide6")
import os  # noqa: E402
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

from evr import janela as j  # noqa: E402
from evr import metadados_dialogo as md  # noqa: E402


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    j.visual.carregar_fontes()
    return app


def test_dialogo_le_e_devolve_texto_e_lista(app):
    d = md.DialogoMetadados(None, (("tema", "a"), ("itens", ("b", "c"))))
    assert [ln.chave.text() for ln in d.linhas] == ["tema", "itens"] and d.linhas[1].valor.text() == "b; c"
    d.linhas[0].valor.setText("  novo  ")
    d._nova_linha("", "")
    d.linhas[2].chave.setText("outra")
    d.linhas[2].tipo.setCurrentIndex(1)
    d.linhas[2].valor.setText("x;; y ;")
    d._nova_linha("", "")                                # linha vazia: ignorada
    d.botoes.button(QDialogButtonBox.Ok).click()
    assert d.resultado == (("tema", "novo"), ("itens", ("b", "c")), ("outra", ("x", "y")))
    d.deleteLater()


def test_dialogo_nao_salva_chave_repetida_nem_valor_sem_chave(app):
    d = md.DialogoMetadados(None, (("a", "1"), ("b", "2")))
    ok = d.botoes.button(QDialogButtonBox.Ok)
    d.linhas[1].chave.setText("a")
    assert not ok.isEnabled() and "repetida" in d.aviso.text() and d.linhas[1].chave.property("erro")
    d.linhas[1].chave.setText("")
    assert not ok.isEnabled() and "sem chave" in d.aviso.text()
    d._remover(d.linhas[1])
    assert ok.isEnabled() and not d.aviso.isVisibleTo(d)
    d.deleteLater()


def test_menu_metadados_e_um_passo_no_historico(app):
    from evr.aparencia import Preferencias
    from evr.documento import Documento
    janela = j.Janela(Documento(Estado("x", metadados=(("a", "1"),))), Preferencias())
    vistos = []
    janela.pedir_metadados = lambda _pai, atuais: vistos.append(atuais) or (("a", "2"), ("lista", ("x", "y")))
    janela.acao_metadados.trigger()
    assert vistos == [(("a", "1"),)]
    assert janela.documento.estado.metadados == (("a", "2"), ("lista", ("x", "y")))
    janela.desfazer()
    assert janela.documento.estado.metadados == (("a", "1"),)
    janela.pedir_metadados = lambda _pai, _atuais: None   # cancelar não muda nada
    janela.acao_metadados.trigger()
    assert janela.documento.total_desfazer == 0
    janela.deleteLater()
