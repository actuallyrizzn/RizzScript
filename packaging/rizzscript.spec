# Build a single-file executable:
#     uv run --group build pyinstaller packaging/rizzscript.spec
from pathlib import Path

SOURCE = Path(SPECPATH).parent / "src" / "rizzscript"

analysis = Analysis(
    [str(SOURCE / "__main__.py")],
    pathex=[str(SOURCE.parent)],
    datas=[(str(SOURCE / "assets"), "rizzscript/assets")],
    # Optional extras of the SDKs and development tools. The app uses none of them.
    excludes=["IPython", "PIL", "mypy", "numpy", "pandas", "pygments", "pytest", "rich", "tkinter"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="RizzScript",
    console=False,
    upx=False,  # UPX-packed executables are often flagged by antivirus software
)
