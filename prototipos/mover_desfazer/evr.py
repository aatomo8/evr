# /// script
# requires-python = ">=3.12"
# dependencies = ["PySide6-Essentials==6.12.0"]
# ///
"""O protótipo com projetos: reabre o último e salva sozinho.

    uv run evr.py

Os projetos novos ficam na pasta oculta do app (veja projetos.py); Arquivo → Salvar como os leva para qualquer
lugar. Para abrir só o exemplo, sem salvar nada: uv run janela.py
"""

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

import janela as j
from aparencia import Preferencias
from controle_projetos import ControleProjetos
from projetos import Biblioteca, ErroProjeto, pasta_do_app


def main() -> int:
    app = QApplication(sys.argv[:1])
    app.setApplicationName("EVR-prototipo")
    app.setStyle("Fusion")
    j.estudo.carregar_fontes()
    app.setFont(j.estudo.fonte(j.estudo.INTERFACE, 11))
    try:
        controle = ControleProjetos(Biblioteca(pasta_do_app()), Preferencias(j.pasta_preferencias() / "perfis.json"))
        janela = controle.iniciar()
    except (ErroProjeto, OSError) as exc:
        QMessageBox.warning(None, "EVR", str(exc))
        return 1
    janela.showFullScreen()
    janela.veio.setFocus()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
