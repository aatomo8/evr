import os, pathlib, shutil, subprocess, sys
origem, base = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]) / "mutante"
M = {
 "junta digitacao de cards diferentes": ("documento.py", "        if a.id != b.id:\n            return None\n", "        pass\n"),
 "junta card com roteiro": ("documento.py", "    elif not isinstance(a, TrocaTexto) or not isinstance(b, TrocaTexto):\n        return None\n", ""),
 "card editado muda de lugar": ("documento.py", "(*cards[:indice], novo, *cards[indice + 1:])", "(novo, *cards[:indice], *cards[indice + 1:])"),
 "historico guarda o card inteiro": ("documento.py", "        return self._registrar((TrocaCard(id_, inicio, removido, novo),), digitacao=digitacao)", "        t_ = self._estado.localizar(id_)[2].texto\n        return self._registrar((TrocaCard(id_, 0, t_, t_[:inicio] + novo + t_[fim:]),), digitacao=digitacao)"),
 "card nao bloqueia acoes na composicao": ("janela.py", "return self.veio.compondo or self._editor_em_foco().compondo", "return self.veio.compondo"),
 "desfazer nao muda o card na tela": ("janela.py", "                recorte.campo.aplicar(troca)\n", "                pass\n"),
 "card nao cresce": ("janela.py", "            self.campo.carregar(texto)\n        self._dispor()", "            self.campo.carregar(texto)"),
 "cards nao sao atualizados apos editar": ("janela.py", "        campo.depois_de_editar = self._sincronizar_cards\n", ""),
 "cursor sai da tela ao escrever": ("janela.py", "elif recorte.definir_texto(card.texto) and recorte.campo.hasFocus():", "elif recorte.definir_texto(card.texto) and False:"),
 "desfazer nao mostra o card": ("janela.py", "                QTimer.singleShot(0, recorte, lambda l=lado, r=recorte: l.mostrar_cursor(r))", "                pass"),
 "arraste do Qt no card": ("janela.py", "        return self.cursorForPosition(ponto).position()\n\n\nclass RecorteEditavel", "        return -1\n\n\nclass RecorteEditavel"),
 "card nao e restaurado": ("janela.py", "        self._editor_em_foco().restaurar()\n", ""),
 "historico proprio do Qt": ("janela.py", "        self.setUndoRedoEnabled(False)                   # o único", "        self.setUndoRedoEnabled(True)                   # o único"),
 "card somente leitura": ("janela.py", "        self.setReadOnly(False)\n        self.setUndo", "        self.setUndo"),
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
