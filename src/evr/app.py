"""Abre ARQUIVO (um projeto .evr de qualquer lugar) ou reabre o último, e salva sozinho.

    evr [ARQUIVO]

Os projetos novos ficam na pasta de dados do app (veja projetos.pasta_do_app); Arquivo → Salvar como os leva para
qualquer lugar.
"""

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from evr import __version__, visual
from evr.aparencia import Preferencias
from evr.controle_projetos import ControleProjetos
from evr.janela import pasta_preferencias
from evr.projetos import Biblioteca, ErroProjeto, pasta_do_app

NOME_APP = "EVR"                                         # também o nome da pasta de dados e de preferências


def main() -> int:
    opcoes = argparse.ArgumentParser(prog="evr", description="Editor de roteiros (salva sozinho)")
    opcoes.add_argument("arquivo", nargs="?", type=Path, metavar="ARQUIVO", help="projeto .evr a abrir")
    opcoes.add_argument("--version", action="version", version=f"EVR {__version__}")
    args = opcoes.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName(NOME_APP)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    visual.carregar_fontes()
    app.setFont(visual.fonte(visual.INTERFACE, 11))
    try:
        controle = ControleProjetos(Biblioteca(pasta_do_app()), Preferencias(pasta_preferencias() / "perfis.json"))
        janela = controle.iniciar(args.arquivo)
    except (ErroProjeto, OSError) as exc:
        QMessageBox.warning(None, "EVR", str(exc))
        return 1
    janela.showFullScreen()
    janela.veio.setFocus()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
