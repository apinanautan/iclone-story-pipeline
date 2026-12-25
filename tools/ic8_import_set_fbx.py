r"""Import one set FBX (room + furniture, made in Angelo/Blender) into the open iClone project as ONE prop.

  python -B -X utf8 tools/ic8_import_set_fbx.py <set.fbx> <prop name> <expected project title fragment>

Runs through the existing RLPy job watcher (ic8_jobs/run), refuses if the open project title does not contain
the expected fragment or a prop with that name already exists. Imports at the FBX's own world coordinates
(Blender metres -> iClone cm). Does not save. Result JSON is printed.
"""
import json, os, sys, time, uuid
from pathlib import Path

fbx, name, title = sys.argv[1:4]
fbx = Path(fbx).resolve(strict=True)
jobs = Path(os.environ["LOCALAPPDATA"]) / "Tidmunz Studio" / "snapgen_data" / "ic8_jobs"
jid = "set_import_" + uuid.uuid4().hex[:12]
out = jobs / (jid + "_result.json")
code = f'''
import json, RLPy as R
from PySide2 import QtWidgets as W
res = {{}}
try:
    t = next((w.windowTitle() for w in W.QApplication.topLevelWidgets() if ".iProject" in w.windowTitle()), "")
    if {title!r} not in t: raise RuntimeError("wrong project open: " + t)
    S = R.RScene
    if any(p.GetName() == {name!r} for p in S.GetProps()): raise RuntimeError("prop already exists")
    before = {{str(p.GetID()) for p in S.GetProps()}}
    S.ClearSelectObjects()
    # iClone asks "break up the meshes into sub-props?" for multi-mesh sets: answer Yes (chairs stay movable)
    st = R.RFileIO.LoadFbxFile({str(fbx)!r}, R.EImportFbxOption_Prop, "", "", True)
    W.QApplication.instance().processEvents()
    new = [p for p in S.GetProps() if str(p.GetID()) not in before]
    for i, p in enumerate(new): p.SetName({name!r} if len(new) == 1 else f"{name}_{{i:02d}}")
    boxes = []
    for p in new:
        mx, ce, mn = R.RVector3(), R.RVector3(), R.RVector3()
        p.GetBounds(mx, ce, mn); boxes.append([[round(mn.x), round(mn.y), round(mn.z)], [round(mx.x), round(mx.y), round(mx.z)]])
    res = {{"status": "imported" if new else "failed", "load_status": str(st), "props": [p.GetName() for p in new], "bounds_cm": boxes, "title": t}}
except Exception as e:
    res = {{"status": "blocked", "error": repr(e)}}
open({str(out)!r}, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False))
'''
tmp = jobs / "run" / (jid + ".tmp")
tmp.write_text(code, encoding="utf-8"); tmp.rename(tmp.with_suffix(".py"))
for _ in range(240):  # FBX prop import of a room takes up to a couple of minutes
    if out.exists():
        print(out.read_text(encoding="utf-8")); out.unlink(); break
    time.sleep(1)
else:
    print(json.dumps({"status": "timeout", "job": jid}))
    sys.exit(1)
