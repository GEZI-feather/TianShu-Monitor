"""Build the bridge zipapp (serial transport uses external pyserial)."""
import json
import sys
from pathlib import Path
from zipfile import ZipFile, ZipInfo

here=Path(__file__).resolve().parent
target=Path(sys.argv[1]) if len(sys.argv)>1 else here.parent/"build/monitor.pyz"
target.parent.mkdir(parents=True,exist_ok=True)
src=(here/"bridge.py").read_bytes()
compile(src,"__main__.py","exec")
with ZipFile(target,"w") as app:
    app.writestr(ZipInfo("__main__.py"),src)
    app.writestr(ZipInfo("configs/sample.json"),(here.parent/"configs/sample.json").read_bytes())
print(target.name,target.stat().st_size)
