import os, pathlib, shutil, subprocess, sys
origem, base = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]) / "mutante"
M = {
 "card nao e restaurado": ("janela.py", "        self._editor_em_foco().restaurar()\n", ""),
 "trecho nao sai do card": ("documento.py", "return self._registrar((TrocaCard(id_, inicio, trecho, \"\"), insercao))", "return self._registrar((insercao,))"),
 "texto inteiro deixa card vazio": ("documento.py", "        if trecho == card.texto:\n            return self.mover_card(", "        if False:\n            return self.mover_card("),
 "texto inteiro no roteiro deixa vazio": ("documento.py", "        if trecho == card.texto:\n            return self.mover_para_texto(", "        if False:\n            return self.mover_para_texto("),
 "indice errado ao mover o inteiro": ("documento.py", "indice - (lado == origem and indice > antigo)", "indice"),
 "divide ao soltar no proprio card": ("janela.py", "        if self._sobre_a_origem():\n            self.limpar_marca()\n            e.ignore()\n            return\n", ""),
 "marca aparece no proprio card": ("janela.py", "self.alvo = not self._sobre_a_origem()", "self.alvo = True"),
 "entrada recusada no proprio card": ("janela.py", "        e.setAccepted(self.arrasto_de(e.mimeData()) is not None)\n", ""),
 "Ctrl move o trecho do card": ("janela.py", "funcao = self.documento.copiar_do_card if copiar else", "funcao = self.documento.extrair_para_card if copiar else"),
 "teclado move o card inteiro": ("janela.py", "        if trecho := self._trecho_do_card():\n            self._extrair(*trecho, lado, self._indice_do_novo(trecho[0], lado), copiar=False)\n        elif id_ is None:", "        if id_ is None:"),
 "Alt+Enter leva o card inteiro": ("janela.py", "        if trecho := self._trecho_do_card():\n            self._trecho_do_card_para_texto(*trecho, posicao, copiar)\n            return\n", ""),
 "novo card no lugar errado pelo teclado": ("janela.py", "return indice + 1 if lado == origem else 0", "return 0"),
}
vivos = []
for nome, (arq, a, b) in M.items():
    fonte = (origem / "src" / "evr" / arq).read_text("utf-8")
    assert fonte.count(a) == 1, f"trecho nao unico: {nome} ({fonte.count(a)})"
    shutil.rmtree(base, ignore_errors=True)
    shutil.copytree(origem, base, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", ".git", "dist", "build"))
    (base / "src" / "evr" / arq).write_text(fonte.replace(a, b), "utf-8")
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *(["testes/test_documento.py"] if arq == "documento.py" else ["testes/test_janela.py"])], cwd=base, env={**os.environ, "PYTHONPATH": str(base / "src")}, capture_output=True, text=True, timeout=90)
        r = 1 if "\nFAILED testes/" in r.stdout and " failed" in r.stdout else ("sem falha de teste", r.returncode)
    except subprocess.TimeoutExpired: r = "tempo"
    if r != 1: vivos.append((nome, r))
shutil.rmtree(base, ignore_errors=True)
print(f"{len(M) - len(vivos)} de {len(M)} detectados; nao detectados: {vivos}")
