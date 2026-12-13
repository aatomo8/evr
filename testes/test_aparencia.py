"""Cores e perfis, sem interface."""

import json

import pytest

from evr import aparencia as ap
from evr.aparencia import CLARO, ESCURO, SISTEMA, Cores, ErroCores, Preferencias

LARANJA = Cores("#000000", "#ff8800", True)


@pytest.mark.parametrize("fundo, texto, negrito", [
    ("#000", "#ffffff", False), ("#FFFFFF", "#000000", False), ("000000", "#ffffff", False),
    ("#00000g", "#ffffff", False), (None, "#ffffff", False), ("#000000", "#ffffff", 1)])
def test_cores_invalidas(fundo, texto, negrito):
    with pytest.raises(ErroCores):
        Cores(fundo, texto, negrito)


def test_normalizar_cor():
    assert ap.normalizar_cor(" #F80 ") == "#ff8800"
    assert ap.normalizar_cor("#AbCdEf") == "#abcdef"
    with pytest.raises(ErroCores):
        ap.normalizar_cor("laranja")


def test_contraste_segue_o_wcag():
    assert ap.contraste("#000000", "#ffffff") == pytest.approx(21)
    assert ap.contraste("#ffffff", "#ffffff") == pytest.approx(1)
    assert ap.contraste("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)
    assert LARANJA.contraste > ap.CONTRASTE_MINIMO


def test_misturar():
    assert ap.misturar("#000000", "#ffffff", 0) == "#000000"
    assert ap.misturar("#000000", "#ffffff", 1) == "#ffffff"
    assert ap.misturar("#000000", "#ffffff", 0.5) == "#808080"


@pytest.mark.parametrize("cores", [LARANJA, Cores("#ffffff", "#000000"), Cores("#808080", "#808080")])
def test_cores_da_tela_sao_validas_e_usam_o_par_escolhido(cores):
    tela = ap.cores_da_tela(cores)
    assert tela["pagina"] == cores.fundo and tela["tinta"] == cores.texto
    assert all(ap.normalizar_cor(c) == c for c in tela.values())
    assert ap.normalizar_cor(ap.papel_do_card(cores))


def test_preferencias_padrao():
    pref = Preferencias()
    assert [p.id for p in pref.perfis] == [ESCURO, CLARO]
    assert pref.perfil_atual(None).id == ESCURO
    pref.escolher(SISTEMA)
    assert pref.perfil_atual(True).id == CLARO and pref.perfil_atual(False).id == ESCURO
    assert pref.perfil_atual(None).id == ESCURO


def test_criar_alterar_excluir_e_reabrir(tmp_path):
    caminho = tmp_path / "pasta" / "perfis.json"
    pref = Preferencias(caminho)
    novo = pref.criar("  Perfil  ", LARANJA)
    assert novo.nome == "Perfil" and not novo.embutido
    pref.alterar(ESCURO, cores=Cores("#111111", "#eeeeee", True))
    pref.escolher(novo.id)
    outro = Preferencias(caminho)
    assert outro.perfis == pref.perfis and outro.escolha == novo.id
    assert outro.perfil(ESCURO).cores.negrito
    outro.excluir(novo.id)
    assert outro.escolha == ESCURO
    assert [p.id for p in Preferencias(caminho).perfis] == [ESCURO, CLARO]


def test_embutidos_nao_sao_excluidos_nem_renomeados():
    pref = Preferencias()
    for acao in (lambda: pref.excluir(ESCURO), lambda: pref.alterar(CLARO, nome="Outro"),
                 lambda: pref.restaurar("xyz"), lambda: pref.escolher("xyz"), lambda: pref.criar(" ", LARANJA)):
        with pytest.raises(ErroCores):
            acao()
    assert [p.id for p in pref.perfis] == [ESCURO, CLARO] and pref.escolha == ESCURO


def test_restaurar_volta_ao_padrao_e_nao_grava_embutido_igual(tmp_path):
    caminho = tmp_path / "perfis.json"
    pref = Preferencias(caminho)
    pref.alterar(CLARO, cores=LARANJA)
    pref.restaurar(CLARO)
    assert pref.perfil(CLARO) == ap.PADRAO[CLARO]
    assert json.loads(caminho.read_text(encoding="utf-8"))["perfis"] == []


@pytest.mark.parametrize("conteudo", ["{", "[]", '{"versao": 99}', '{"versao": 1, "escolha": "x", "perfis": []}',
                                      '{"versao": 1, "escolha": "escuro", "perfis": [{"id": "a"}]}'])
def test_arquivo_ilegivel_e_guardado_e_nunca_sobrescrito(tmp_path, conteudo):
    caminho = tmp_path / "perfis.json"
    caminho.write_text(conteudo, encoding="utf-8")
    pref = Preferencias(caminho)
    assert pref.problema and [p.id for p in pref.perfis] == [ESCURO, CLARO]
    guardados = list(tmp_path.glob("perfis.json.ilegivel-*"))
    assert len(guardados) == 1 and guardados[0].read_text(encoding="utf-8") == conteudo
    pref.criar("Perfil", LARANJA)                            # grava um arquivo novo, sem tocar no guardado
    assert guardados[0].read_text(encoding="utf-8") == conteudo


# ====================================================================== exibição do texto

def test_passo_para_nos_extremos_e_negrito_e_relativo():
    from evr.aparencia import PESOS, TAMANHOS, Texto, peso_final
    t = Texto()
    assert t.passo("tamanho", 1).tamanho == 15 and t.passo("espaco", -1).espaco == -2
    assert Texto(tamanho=TAMANHOS[-1]).passo("tamanho", 1).tamanho == TAMANHOS[-1]
    assert Texto(peso=min(PESOS)).passo("peso", -1).peso == min(PESOS)
    assert peso_final(400, True) == 700 and peso_final(300, True) == 600 and peso_final(600, True) == 900
    assert peso_final(300, False) == 300
    with pytest.raises(ErroCores):
        Texto(tamanho=13.5)


def test_exibicao_gravada_e_valor_estranho_nao_perde_os_perfis(tmp_path):
    from evr.aparencia import Texto
    caminho = tmp_path / "perfis.json"
    prefs = Preferencias(caminho)
    perfil = prefs.criar("Meu", Cores("#101010", "#f0f0f0"))
    prefs.definir_texto(Texto(18, 300, 4))
    prefs.mostrar_barra_edicao(False)
    lidas = Preferencias(caminho)
    assert lidas.texto == Texto(18, 300, 4) and not lidas.barra_edicao
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados["exibicao"]["tamanho"] = 999
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    estranhas = Preferencias(caminho)
    assert estranhas.problema is None and estranhas.texto == Texto() and estranhas.perfil(perfil.id).nome == "Meu"
    del dados["exibicao"]                                  # arquivo de antes da barra
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    antigas = Preferencias(caminho)
    assert antigas.texto == Texto() and antigas.barra_edicao


def test_cada_gravacao_guarda_o_arquivo_anterior(tmp_path):
    caminho = tmp_path / "perfis.json"
    prefs = Preferencias(caminho)
    prefs.alterar(ESCURO, cores=Cores("#101010", "#f0f0f0"))   # o primeiro arquivo: nada a guardar
    assert prefs.copias() == []
    ajustado = caminho.read_text(encoding="utf-8")
    prefs.restaurar(ESCURO)
    assert [c.read_text(encoding="utf-8") for c in prefs.copias()] == [ajustado]   # dá para recuperar o ajuste
    prefs.restaurar(ESCURO)
    prefs.restaurar(ESCURO)                              # o arquivo já era esse: a cópia não se repete
    assert len(prefs.copias()) == 2
    for i in range(Preferencias.MAX_COPIAS + 5):
        prefs.criar(f"P{i}", Cores("#101010", "#f0f0f0"))
    assert len(prefs.copias()) == Preferencias.MAX_COPIAS
