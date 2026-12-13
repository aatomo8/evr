import os, pathlib, shutil, subprocess, sys
origem, base = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]) / "mutante"
M = {
 "opera dentro do soltar": ("            QTimer.singleShot(0, self, self._concluir_arrasto)", "            self._concluir_arrasto()") if False else ("            self._destino = lambda: self._mover_no_texto(arrasto.inicio, arrasto.fim, posicao, copiar)", "            self._mover_no_texto(arrasto.inicio, arrasto.fim, posicao, copiar)"),
 "so reconhece clique sem tecla": ("e.modifiers() != Qt.ShiftModifier", "e.modifiers() == Qt.NoModifier"),
 "Shift tambem arrasta": ("e.modifiers() != Qt.ShiftModifier and not triplo", "not triplo"),
 "clique triplo arrasta": (" and not triplo\n", "\n"),
 "clique na selecao nao move o cursor": ("            self.setTextCursor(self.cursorForPosition(e.position().toPoint()))", "            pass"),
 "aceita qualquer conteudo": ("if self._arrasto is not None and self._arrasto.corresponde(dados) else None", "if self._arrasto is not None else None"),
 "nao confere se o documento mudou": ("if self.documento.estado is arrasto.estado:", "if True:"),
 "Ctrl nao copia": ("copiar = bool(evento.modifiers() & Qt.ControlModifier)", "copiar = False"),
 "indice conta o card arrastado": ('return [r for r in self.recortes if r.property("id_card") != self._id_arrastado]', "return list(self.recortes)"),
 "posicao ao soltar sem converter": ("self.ao_soltar(posicao_documento(self.espelho, posicao), copiando(e))", "self.ao_soltar(posicao, copiando(e))"),
 "mover para a frente no texto errado": ("texto[fim:destino] + trecho), destino", "trecho + texto[fim:destino]), destino"),
 "cursor errado ao mover para tras": ("trecho + texto[destino:inicio]), destino + len(trecho)", "trecho + texto[destino:inicio]), fim"),
 "colunas vazias ficam ao cancelar": ("        self._mostrar_lados()                            # também ao cancelar: as colunas vazias somem\n", ""),
 "marca nao some": ("            area.limpar_marca()\n", "            pass\n"),
 "arrasta durante a composicao": ("if self._arrasto is not None or self.veio.compondo:", "if self._arrasto is not None:"),
 "perde o lugar na leitura": ("            barra.setValue(barra.value() + self.cursorRect(cursor).top() - topo)", "            pass"),
 "lugar da leitura anda aos poucos": ("if barra.value() != self._ancora[2]:", "if True:"),
 "barra de selecao nao volta": ("        self.veio._posicionar_barra()\n\n    def _soltar_no_texto", "\n    def _soltar_no_texto"),
 "texto nao rola na borda": ("            self._rolagem.atualizar", "            0 and self._rolagem.atualizar") if False else ("        self._rolagem.atualizar(self._ponto.y(), self.viewport().height())", "        pass"),
 "rolagem nao para ao sair": ("        self._rolagem_bordas.stop()", "        pass"),
}
fonte = (origem / "src/evr/janela.py").read_text("utf-8"); vivos = []
for nome, (a, b) in M.items():
    assert fonte.count(a) == 1, f"trecho nao unico: {nome} ({fonte.count(a)})"
    shutil.rmtree(base, ignore_errors=True)
    shutil.copytree(origem, base, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", ".git", "dist", "build"))
    (base / "src/evr/janela.py").write_text(fonte.replace(a, b), "utf-8")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "testes/test_janela.py"], cwd=base, env={**os.environ, "PYTHONPATH": str(base / "src")}, capture_output=True, text=True, timeout=60)
        r = 1 if "\nFAILED testes/" in r.stdout and " failed" in r.stdout else ("sem falha de teste", r.returncode)
    except subprocess.TimeoutExpired: r = "tempo"
    if r != 1: vivos.append((nome, r))
shutil.rmtree(base, ignore_errors=True)
print(f"{len(M) - len(vivos)} de {len(M)} detectados; nao detectados: {vivos}")
