import os, pathlib, shutil, subprocess, sys
origem, base = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]) / "mutante"
M = {
 "historico do Qt ligado e atalho nele": ("e.ignore()\n            return False\n", "return super().event(e)\n"),
 "ignora o cursor na diferenca": ("min(len(antes), len(depois) - cursor)", "min(len(antes), len(depois))"),
 "ignora a selecao": ("diferenca(self.espelho, atual, cursor, self._selecao)", "diferenca(self.espelho, atual, cursor)"),
 "selecao nao separa passos": ("        if self._selecao != (0, 0):\n            self._encerrar_digitacao()\n", ""),
 "posicao sem converter emoji (tela)": ("inicio = tamanho_qt(self.espelho[:troca.inicio])", "inicio = troca.inicio"),
 "posicao sem converter emoji (selecao)": ("return posicao_documento(self.espelho, self.textCursor().position())", "return self.textCursor().position()"),
 "le com toPlainText (perde nbsp)": ("self.document().toRawText().replace", "self.document().toPlainText().replace"),
 "sem contorno do U+FEFF": ('if texto.startswith("\\ufeff"):', "if False:"),
 "registra durante a composicao": ("if not self._aplicando and not self._no_metodo_de_entrada:", "if not self._aplicando:"),
 "permite desfazer durante a composicao": ("        if self.veio.compondo:\n", "        if False:\n"),
 "Shift+Enter cria outra quebra": ("and modificadores & Qt.ShiftModifier:", "and False:"),
 "copiar usa o padrao do Qt": ("def createMimeDataFromSelection(", "def _sem_uso("),
 "Alt digita texto": ('if so_alt and e.text()', 'if False and e.text()'),
 "cursor movido nao separa": ("            self._encerrar_digitacao()                   # só o cursor se moveu", "            pass"),
 "pausa nao separa": ("            self._pausa.start()\n", "            pass\n"),
 "clique nao separa": ("        super().mousePressEvent(e)\n        self._encerrar_digitacao()", "        super().mousePressEvent(e)"),
 "nao atualiza os cards": ("            getattr(self, nome).sincronizar(self.documento.estado.lado(nome))\n", "            pass\n"),
 "card reordenado fica no lugar": ("if self.itens.indexOf(recorte) != i:", "if self.itens.indexOf(recorte) < 0:"),
 "nao restaura a tela": ("        if self.texto() != self.espelho:\n            posicao", "        if False:\n            posicao"),
 "foco se perde ao mudar o card": ("        if foco is not None:\n            self._focar(foco)\n", ""),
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
