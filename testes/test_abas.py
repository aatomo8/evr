"""Abas e hierarquia: aba prévia e fixa, editar textos de apoio, pastas, novo arquivo, renomear."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from evr import controle_projetos as cp  # noqa: E402
from evr.abas import EditorTexto, PaginaOutro, como_texto  # noqa: E402
from evr.pacote import ROTEIRO, Pacote  # noqa: E402
from test_controle_projetos import app, esperar, iniciar  # noqa: E402,F401 - fixtures


@pytest.fixture
def c(iniciar, tmp_path):
    controle = iniciar()
    fora = tmp_path / "fora"
    (fora / "Pesquisa").mkdir(parents=True)
    (fora / "a.md").write_bytes(b"texto a")
    (fora / "b.md").write_bytes(b"texto b")
    (fora / "crlf.txt").write_bytes(b"\xef\xbb\xbfum\r\ndois\r\n")
    (fora / "Pesquisa" / "c.pdf").write_bytes(b"%PDF\x00")
    controle.trazer([fora / "a.md", fora / "b.md", fora / "crlf.txt", fora / "Pesquisa"])
    return controle


def _abas(c):
    return [(a.nome, a.fixa) for a in c.area.abas]


def test_como_texto():
    assert como_texto(b"a\r\nb") == ("a\nb", False, "\r\n")
    assert como_texto(b"\xef\xbb\xbfx") == ("x", True, "\n")
    assert como_texto(b"\x00\x01") is None and como_texto(b"\xff\xfe") is None


def test_um_clique_abre_a_previa_e_o_proximo_troca(c):
    assert _abas(c) == [(ROTEIRO, True)]
    assert c.area.paginas.currentWidget() is c.janela.divisor  # a mesa à vista desde o início, não o aviso de vazio
    c.barra.previa.emit("a.md")
    assert _abas(c) == [(ROTEIRO, True), ("a.md", False)] and c.area.ativa().nome == "a.md"
    assert c.area.ativa().pagina.toPlainText() == "texto a"
    c.barra.previa.emit("b.md")                                # outra: a mesma aba, com o arquivo novo
    assert _abas(c) == [(ROTEIRO, True), ("b.md", False)]
    c.barra.abrir.emit("b.md")                                 # dois cliques: fixa
    c.barra.previa.emit("a.md")                                # nova prévia, ao lado da fixa
    assert _abas(c) == [(ROTEIRO, True), ("b.md", True), ("a.md", False)]
    c.barra.previa.emit("b.md")                                # já aberta: só ativa
    assert c.area.ativa().nome == "b.md" and len(c.area.abas) == 3
    c.barra.previa.emit(ROTEIRO)
    assert c.area.ativa().nome == ROTEIRO and c.area.paginas.currentWidget() is c.janela.divisor


def test_dois_cliques_na_arvore(c, app):
    c.barra.arvore.mostrar(c.projeto.arquivos())
    item = c.barra.arvore.item_de("a.md")
    c.barra._clicado(item)
    assert _abas(c)[-1] == ("a.md", False)
    c.barra._fixado(item)
    assert _abas(c)[-1] == ("a.md", True)
    pasta = c.barra.arvore.item_de("Pesquisa")
    aberta = pasta.isExpanded()
    c.barra._clicado(pasta)                                    # um clique abre e fecha a pasta
    assert pasta.isExpanded() != aberta and len(c.area.abas) == 2


def test_editar_a_previa_fixa_e_salva_sozinho(c):
    c.barra.previa.emit("a.md")
    editor = c.area.ativa().pagina
    editor.setFocus()
    QTest.keyClicks(editor, "X")
    assert _abas(c)[-1] == ("a.md", True)                     # editar fixa a aba
    assert esperar(lambda: c.projeto.ler_arquivo("a.md") == b"Xtexto a", 3000)
    assert not editor.pendente


def test_quebras_de_linha_e_bom_sao_mantidos(c):
    c.abrir_arquivo("crlf.txt")
    editor = c.area.ativa().pagina
    editor.moveCursor(QTextCursor.MoveOperation.End)
    editor.insertPlainText("tres")
    c._salvar_texto("crlf.txt")
    assert c.projeto.ler_arquivo("crlf.txt") == b"\xef\xbb\xbfum\r\ndois\r\ntres"


def test_fechar_aba_e_trocar_de_projeto_salvam_antes(c):
    c.abrir_arquivo("a.md")
    c.area.ativa().pagina.insertPlainText("1")
    c.area.fechar("a.md")
    assert c.projeto.ler_arquivo("a.md") == b"1texto a" and _abas(c) == [(ROTEIRO, True)]
    c.abrir_arquivo("b.md")
    c.area.ativa().pagina.insertPlainText("2")
    anterior = c.projeto.caminho
    c.respostas.nomes.append("Outro")
    c.novo()
    assert _abas(c) == [(ROTEIRO, True)] and c.projeto.nome == "Outro"
    p = Pacote(anterior, somente_leitura=True)
    assert p.ler("b.md") == b"2texto b"
    p.fechar()


def test_roteiro_nao_fecha_mas_muda_de_lugar(c):
    from PySide6.QtWidgets import QTabBar
    c.abrir_arquivo("a.md")
    c.area.fechar(ROTEIRO)
    c.area.fechar_todas()
    assert [a.nome for a in c.area.abas] == [ROTEIRO]           # nem sozinho, nem com as outras
    c.abrir_arquivo("a.md")
    c.area.barra.moveTab(1, 0)                                 # a ordem é livre
    assert [a.nome for a in c.area.abas] == ["a.md", ROTEIRO]
    assert c.area.barra.tabText(1) == ROTEIRO and c.area.barra.tabButton(1, QTabBar.RightSide) is None


def test_pdf_abre_uma_pagina_e_nao_um_editor(c):
    c.abrir_arquivo("Pesquisa/c.pdf", fixa=False)
    assert isinstance(c.area.ativa().pagina, PaginaOutro)


def test_mover_renomear_e_apagar_acompanham_as_abas(c, tmp_path):
    c.abrir_arquivo("a.md")
    c.mover_arquivos(["a.md"], "Pesquisa")
    assert c.area.ativa().nome == "Pesquisa/a.md" and c.area.barra.tabText(1) == "a.md"
    c.renomear_arquivo("Pesquisa", "Fontes")
    assert c.area.ativa().nome == "Fontes/a.md" and "Fontes/a.md" in c.projeto.arquivos()
    assert c.barra.arvore.currentItem().data(0, 0x0100) == "Fontes"
    c.area.ativa().pagina.insertPlainText("ultimo ")
    lixeira = tmp_path / "lixeira"
    lixeira.mkdir()
    c.mover_para_lixeira = lambda caminho: caminho.rename(lixeira / caminho.name) or True
    c.respostas.perguntas.append(cp.APAGAR)
    c.apagar_arquivos(["Fontes"])
    assert _abas(c) == [(ROTEIRO, True)]
    assert (lixeira / "Fontes" / "a.md").read_bytes() == b"ultimo texto a"   # o que se escreveu foi junto


def _digitar(c, texto):
    assert c.barra.campo.isVisible() or not c.barra.isVisible()
    c.barra.campo.setText(texto)
    c.barra.campo.returnPressed.emit()


def test_nova_pasta_com_barra_cria_as_filhas_e_fica_selecionada(c, tmp_path):
    c.barra.pedir_nova_pasta("")
    assert c.barra.campo.isVisibleTo(c.barra) and "raiz do projeto" in c.barra.rotulo_campo.text()
    _digitar(c, "Capítulos/Parte 1/Cenas")
    assert not c.barra.campo.isVisibleTo(c.barra)
    assert "Capítulos/Parte 1/Cenas" in c.projeto.pastas()
    atual = c.barra.arvore.currentItem()
    assert atual.data(0, 0x0100) == "Capítulos/Parte 1/Cenas" and atual.parent().isExpanded()
    c.barra.botao_arquivo.click()                              # "+" com a pasta selecionada: cria dentro dela
    assert "Capítulos/Parte 1/Cenas" in c.barra.rotulo_campo.text()
    _digitar(c, "cena.md")
    assert c.area.ativa().nome == "Capítulos/Parte 1/Cenas/cena.md" and c.area.ativa().fixa
    assert isinstance(c.area.ativa().pagina, EditorTexto)
    c.mover_arquivos(["Capítulos/Parte 1"], "")
    assert c.area.ativa().nome == "Parte 1/Cenas/cena.md"
    c.projeto.exportar_pasta(tmp_path / "exportado")
    assert (tmp_path / "exportado" / "Capítulos").is_dir() and (tmp_path / "exportado" / "Parte 1" / "Cenas" / "cena.md").exists()


def test_barra_usa_a_grafia_das_pastas_que_existem(c):
    c.criar_pasta("", "pesquisa/novas")                        # "Pesquisa" já existe
    assert "Pesquisa/novas" in c.projeto.pastas()
    c.criar_arquivo("", " /PESQUISA//novas/ x.md /")           # barras e espaços sobrando são ignorados
    assert "Pesquisa/novas/x.md" in c.projeto.arquivos()
    c.criar_pasta("", "a.md/dentro")                           # a.md é um arquivo
    assert c.respostas.informados and "a.md/dentro" not in c.projeto.pastas()


def test_esc_cancela_e_vazio_nao_confirma(c):
    c.barra.pedir_nova_pasta("Pesquisa")
    _digitar(c, " / ")
    assert c.barra.campo.isVisibleTo(c.barra)                   # vazio: continua esperando
    QTest.keyClick(c.barra.campo, Qt.Key_Escape)
    assert not c.barra.campo.isVisibleTo(c.barra) and c.projeto.pastas() == ["Pesquisa"]


def test_renomear_pelo_campo_seleciona_o_nome_sem_extensao(c):
    c.barra.arvore.selecionar("a.md")
    c.barra.pedir_renomear("a.md")
    assert c.barra.campo.text() == "a.md" and c.barra.campo.selectedText() == "a"
    _digitar(c, "z.md")
    assert "z.md" in c.projeto.arquivos() and c.barra.arvore.currentItem().data(0, 0x0100) == "z.md"
    c.barra.pedir_renomear(ROTEIRO)                             # o roteiro não abre o campo
    assert not c.barra.campo.isVisibleTo(c.barra)


def test_nomes_repetidos_e_invalidos(c):
    c.criar_pasta("", "Nova")
    c.criar_pasta("", "Nova")
    assert c.projeto.pastas() == ["Nova", "Nova 2", "Pesquisa"]
    c.renomear_arquivo("a.md", "b.md")                         # "b.md" já existe
    c.renomear_arquivo("a.md", "x/y")                          # "/" não vale ao renomear
    assert "a.md" in c.projeto.arquivos() and len(c.respostas.informados) == 2
    c.renomear_arquivo(ROTEIRO, "outro.md")
    assert ROTEIRO in c.projeto.arquivos() and "fica sempre" in c.janela.mensagem


def test_abrir_ao_lado_e_o_clique_vai_para_o_grupo_usado(c):
    assert c.lado.isHidden()
    c.barra.abrir_ao_lado.emit("a.md")
    assert not c.lado.isHidden() and [a.nome for a in c.lado.abas] == ["a.md"]
    assert c.area.ativa().nome == ROTEIRO                       # o roteiro continua à vista, do outro lado
    c.barra.previa.emit("b.md")                                # o lado foi o último usado: a prévia vai para lá
    assert [(a.nome, a.fixa) for a in c.lado.abas] == [("a.md", True), ("b.md", False)]
    c.janela.veio.setFocus()
    c._foco_mudou(None, c.janela.veio)                         # mexer na mesa: o principal volta a receber
    c.barra.previa.emit("crlf.txt")
    assert c.area.ativa().nome == "crlf.txt"
    c.barra.previa.emit("a.md")                                # já aberto do lado: mostrado lá, não duplicado
    assert c.area.indice("a.md") < 0 and c.lado.ativa().nome == "a.md"


def test_mover_de_lado_leva_o_texto_e_o_desfazer(c):
    c.abrir_arquivo("a.md")
    editor = c.area.ativa().pagina
    editor.insertPlainText("novo ")
    c.mover_de_lado("a.md")
    assert c.lado.ativa().pagina is editor and editor.pendente
    editor.undo()
    assert editor.toPlainText() == "texto a"
    editor.insertPlainText("x")
    c._salvar_texto("a.md")
    assert c.projeto.ler_arquivo("a.md") == b"xtexto a"
    c.mover_de_lado("a.md")                                    # de volta: o lado fica vazio, mas aberto
    assert not c.lado.isHidden() and not c.lado.abas and c.area.ativa().pagina is editor
    assert c.lado.paginas.currentWidget() is c.lado.vazio      # "Arraste uma aba para cá"


def test_dois_lados_salvam_renomeiam_e_fecham_juntos(c):
    c.abrir_arquivo("a.md")
    c.barra.abrir_ao_lado.emit("b.md")
    c.area.ativa().pagina.insertPlainText("1")
    c.lado.ativa().pagina.insertPlainText("2")
    c.renomear_arquivo("b.md", "c.md")
    assert c.lado.ativa().nome == "c.md"
    anterior = c.projeto.caminho
    c.respostas.nomes.append("Outro")
    c.novo()
    assert _abas(c) == [(ROTEIRO, True)] and not c.lado.abas    # a divisão continua; as abas do projeto, não
    p = Pacote(anterior, somente_leitura=True)
    assert p.ler("a.md") == b"1texto a" and p.ler("c.md") == b"2texto b"
    p.fechar()


def test_texto_arrastado_entre_arquivos_se_move(c, app):
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDropEvent
    c.abrir_arquivo("a.md")
    c.barra.abrir_ao_lado.emit("b.md")
    destino = c.lado.ativa().pagina
    dados = QMimeData()
    dados.setText("trecho ")
    evento = QDropEvent(QPointF(1, 1), Qt.CopyAction, dados, Qt.LeftButton, Qt.NoModifier)
    destino.dropEvent(evento)                                  # o editor aceita texto de outro arquivo
    assert "trecho" in destino.toPlainText() and destino.pendente


def test_trecho_do_roteiro_arrastado_para_um_arquivo_de_apoio(c, app):
    """Da mesa para uma aba: o texto entra no arquivo de apoio e sai do roteiro. Só o laço do Qt (drag.exec) é
    simulado; o editor aceita e avisa a mesa pelo caminho real (o arraste real: ferramentas/no_xephyr.sh abas)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    c.janela._executar(lambda: c.janela.documento.substituir(0, 0, "um dois"))   # pela janela: a tela acompanha
    c.barra.abrir_ao_lado.emit("a.md")
    editor = c.lado.ativa().pagina

    def soltar_no_editor(drag):
        # Só "mover" é oferecido: num evento montado à mão a plataforma offscreen proporia cópia, e no arraste de
        # verdade quem propõe mover é o drag.exec(..., Qt.MoveAction).
        dados, ponto, acoes = drag.mimeData(), QPointF(5, 5), Qt.MoveAction
        for evento in (QDragEnterEvent(ponto, acoes, dados, Qt.LeftButton, Qt.NoModifier),
                       QDragMoveEvent(ponto, acoes, dados, Qt.LeftButton, Qt.NoModifier)):
            QApplication.sendEvent(editor.viewport(), evento)
        solto = QDropEvent(ponto, acoes, dados, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(editor.viewport(), solto)
        assert solto.isAccepted() and solto.dropAction() == Qt.MoveAction

    chamadas = []
    c.janela._fazer_arrasto = lambda drag: chamadas.append(1) or soltar_no_editor(drag)
    cursor = c.janela.veio.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(3, QTextCursor.KeepAnchor)
    c.janela.veio.setTextCursor(cursor)
    c.janela._arrastar_trecho()
    for _ in range(3):
        app.processEvents()
    assert chamadas == [1]
    assert "um " in editor.toPlainText() and editor.pendente
    assert c.janela.documento.estado.texto == "dois"
    c.janela.desfazer()                                   # um Ctrl+Z traz o trecho de volta ao roteiro
    assert c.janela.documento.estado.texto == "um dois"


def test_lado_aberto_reserva_a_largura_da_mesa_para_arrastar(c):
    from evr import controle_projetos as cp
    """Abrir as colunas num arraste não pode empurrar o lado: o alvo fugia do mouse e o app caía ao soltar num
    editor de apoio (13/12, reproduzido com arraste real no Xephyr)."""
    assert c.area.minimumWidth() == 0                          # sem o lado, a janela mínima não muda
    c.barra.abrir_ao_lado.emit("a.md")
    largura = c.janela.largura_para_arrastar()
    assert c.area.minimumWidth() == largura >= 320 + 2 * 200
    c.mover_de_lado("a.md")                                    # o lado esvazia, mas continua aberto
    assert c.area.minimumWidth() == largura
    c.acoes_divisao[cp.UMA_TELA].trigger()
    assert c.lado.isHidden() and c.area.minimumWidth() == 0


@pytest.mark.parametrize("acoes, modificador, esperado", [
    (Qt.MoveAction | Qt.CopyAction, Qt.NoModifier, Qt.MoveAction),
    (Qt.MoveAction | Qt.CopyAction, Qt.ControlModifier, Qt.CopyAction),
    (Qt.CopyAction, Qt.NoModifier, Qt.CopyAction),            # origem que só copia (um navegador)
])
def test_editor_de_apoio_move_por_padrao(c, acoes, modificador, esperado):
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    c.abrir_arquivo("a.md")
    editor = c.area.ativa().pagina
    dados, ponto = QMimeData(), QPointF(5, 5)
    dados.setText("solto ")
    for evento in (QDragEnterEvent(ponto, acoes, dados, Qt.LeftButton, modificador),
                   QDragMoveEvent(ponto, acoes, dados, Qt.LeftButton, modificador)):
        QApplication.sendEvent(editor.viewport(), evento)
    assert evento.isAccepted() and evento.dropAction() == esperado   # o cursor do mouse já mostra
    solto = QDropEvent(ponto, acoes, dados, Qt.LeftButton, modificador)
    QApplication.sendEvent(editor.viewport(), solto)
    assert solto.isAccepted() and solto.dropAction() == esperado
    assert "solto" in editor.toPlainText()


def test_divisao_uma_tela_lado_a_lado_ou_um_embaixo_do_outro(c):
    from evr import controle_projetos as cp
    from PySide6.QtCore import Qt as Q
    assert c.lado.isHidden() and c.acoes_divisao[cp.UMA_TELA].isChecked()
    c.acoes_divisao[cp.EMPILHADO].trigger()                    # dividir abre o segundo painel, mesmo vazio
    assert not c.lado.isHidden() and c.divisor_grupos.orientation() == Q.Vertical
    assert c.lado.paginas.currentWidget() is c.lado.vazio and c.area.minimumWidth() == 0
    tamanhos = c.divisor_grupos.sizes()
    assert abs(tamanhos[0] - tamanhos[1]) <= 1                 # metade para cada um
    c.barra.abrir_ao_lado.emit("a.md")
    c.acoes_divisao[cp.LADO_A_LADO].trigger()
    assert c.divisor_grupos.orientation() == Q.Horizontal and c.lado.ativa().nome == "a.md"
    assert c.area.minimumWidth() == c.janela.largura_para_arrastar()
    c.lado.ativa().pagina.insertPlainText("ainda aqui ")
    c.acoes_divisao[cp.UMA_TELA].trigger()                     # as abas do outro painel voltam, como estavam
    assert c.lado.isHidden() and c.area.ativa().nome == "a.md" and c.area.ativa().pagina.pendente
    c.barra.abrir_ao_lado.emit("b.md")                         # com a tela inteira, usa a última divisão
    assert not c.lado.isHidden() and c.divisor_grupos.orientation() == Q.Horizontal
    assert c.acoes_divisao[cp.LADO_A_LADO].isChecked()


def test_aba_solta_no_outro_painel_muda_de_painel(c, app):
    """O arraste real da aba fica para o Xephyr; aqui, o que acontece quando ela é solta."""
    from PySide6.QtCore import QMimeData, QPointF
    from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PySide6.QtWidgets import QApplication
    from evr.abas import TIPO_ABA
    from evr import controle_projetos as cp
    c.acoes_divisao[cp.EMPILHADO].trigger()
    c.abrir_arquivo("a.md")
    editor = c.area.ativa().pagina
    dados, ponto = QMimeData(), QPointF(20, 20)
    dados.setData(TIPO_ABA, b"a.md")
    for evento in (QDragEnterEvent(ponto, Qt.MoveAction, dados, Qt.LeftButton, Qt.NoModifier),
                   QDragMoveEvent(ponto, Qt.MoveAction, dados, Qt.LeftButton, Qt.NoModifier)):
        QApplication.sendEvent(c.lado.vazio, evento)           # sobre o painel vazio: passa para o grupo
    assert evento.isAccepted() and c.lado.property("recebendo")
    solto = QDropEvent(ponto, Qt.MoveAction, dados, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(c.lado.vazio, solto)
    assert solto.isAccepted()
    app.processEvents()                                        # a troca acontece depois do arraste
    assert c.lado.ativa().pagina is editor and c.area.indice("a.md") < 0
    assert not c.lado.property("recebendo")


def test_aba_puxada_para_fora_da_barra_vira_arraste(c, app):
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    c.abrir_arquivo("a.md")
    barra = c.area.barra
    barra.resize(600, 30)
    puxadas = []
    barra.puxada.disconnect()
    barra.puxada.connect(puxadas.append)
    centro = QPointF(barra.tabRect(1).center())

    def mouse(tipo, ponto, botoes):
        QApplication.sendEvent(barra, QMouseEvent(tipo, ponto, barra.mapToGlobal(ponto), Qt.LeftButton, botoes,
                                                  Qt.NoModifier))

    mouse(QEvent.MouseButtonPress, centro, Qt.LeftButton)
    mouse(QEvent.MouseMove, centro + QPointF(30, 2), Qt.LeftButton)   # dentro da barra: só reordena
    assert puxadas == []
    mouse(QEvent.MouseMove, centro + QPointF(30, 120), Qt.LeftButton)  # para fora: arraste entre painéis
    assert puxadas == [1]
    mouse(QEvent.MouseButtonRelease, centro, Qt.NoButton)
    mouse(QEvent.MouseButtonPress, QPointF(barra.tabRect(0).center()), Qt.LeftButton)
    mouse(QEvent.MouseMove, QPointF(barra.tabRect(0).center()) + QPointF(0, 120), Qt.LeftButton)
    assert puxadas == [1, 0]                                   # o roteiro também é puxado


def test_roteiro_muda_de_painel_e_volta(c):
    from evr import controle_projetos as cp
    c.janela._executar(lambda: c.janela.documento.substituir(0, 0, "texto do roteiro"))
    c.acoes_divisao[cp.LADO_A_LADO].trigger()
    c.abrir_arquivo("a.md")
    c.mover_de_lado(ROTEIRO)                                   # pelo menu da aba ou arrastando
    assert [a.nome for a in c.lado.abas] == [ROTEIRO] and c.lado.ativa().pagina is c.janela.divisor
    assert [a.nome for a in c.area.abas] == ["a.md"]
    assert c.lado.minimumWidth() == c.janela.largura_para_arrastar() and c.area.minimumWidth() == 0
    assert c.janela.documento.estado.texto == "texto do roteiro"     # a mesa é a mesma, só mudou de lugar
    c.area.ativa().pagina.setFocus()
    c._foco_mudou(None, c.area.ativa().pagina)
    c.barra.previa.emit(ROTEIRO)                               # a árvore leva ao roteiro onde ele estiver
    assert c.lado.ativa().nome == ROTEIRO and c._ativo is c.lado
    c.barra.abrir_ao_lado.emit(ROTEIRO)                        # "Abrir no outro painel" também move o roteiro
    assert c.area.indice(ROTEIRO) >= 0 and not c.lado.abas
    c.mover_de_lado(ROTEIRO)
    c.acoes_divisao[cp.UMA_TELA].trigger()                     # uma tela só: o roteiro volta com o resto
    assert c.lado.isHidden() and c.area.indice(ROTEIRO) >= 0 and c.area.minimumWidth() == 0
    c.mover_de_lado(ROTEIRO)
    c.respostas.nomes.append("Outro")
    c.novo()                                                   # trocar de projeto não fecha o roteiro
    assert c._grupo_de(ROTEIRO) is not None
