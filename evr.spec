# PyInstaller: gera dist/EVR/ (uma pasta com o executável). Igual no Linux e no Windows.
#   uv run --group build pyinstaller evr.spec --noconfirm

a = Analysis(
    ["src/evr/__main__.py"],
    pathex=["src"],
    datas=[("src/evr/fontes", "evr/fontes")],          # as fontes e as licenças OFL delas
    excludes=["tkinter", "unittest", "pydoc", "pytest"],
)
# O Qt Virtual Keyboard só tem licença GPL e o EVR não o usa: fica fora mesmo que o PyInstaller passe a incluí-lo.
a.binaries = [b for b in a.binaries if "virtualkeyboard" not in b[0].lower()]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="EVR",
    console=False,                                     # no Windows, sem a janela de terminal
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="EVR", upx=False)

# Os avisos e textos das licenças ficam à vista, ao lado do executável (veja docs/INTERFACE.md).
import shutil  # noqa: E402
shutil.copytree("licencas", f"{DISTPATH}/EVR/licencas", dirs_exist_ok=True)
