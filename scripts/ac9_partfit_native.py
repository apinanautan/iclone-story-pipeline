"""Angelo side of the registered AC9 → PartFit handoff."""
from pathlib import Path
import importlib
import json
import sys

import bpy
import numpy as np
from mathutils import Vector


def open_asset(source, cfg):
    bpy.ops.wm.open_mainfile(filepath=str(source),load_ui=False)
    ctx=bpy.context
    key=next(k for k in ctx.preferences.addons.keys() if k.endswith(".ac9_cloth_sim"))
    mod=lambda x:importlib.import_module(key+"."+x)
    scene=ctx.scene
    body=scene.ac9_cloth_sim.body
    active=mod("dress").garment(mod("store").get(ctx)[0])
    top=scene.objects.get(cfg["top"]); bottom=scene.objects.get(cfg["bottom"])
    others=[scene.objects.get(x) for x in cfg["protected"]]
    if (body is None or top is None or bottom is None or active!=top
        or not all(mod("dress").has_result(x) for x in (top,bottom))):
        raise ValueError("PartFit: handoff must name the actual fitted active AC9 top and lower layer")
    if any(x is None or x.type!="MESH" for x in [body,top,bottom,*others]):
        raise ValueError("PartFit: recorded body or protected meshes unavailable")
    return {"base":body,"top":top,"bottom":bottom,**{f"trim_{i}":v for i,v in enumerate(others)}}


def world(o):
    return np.asarray([tuple(o.matrix_world@v.co) for v in o.data.vertices],dtype=np.float64)


def main(args):
    action,source,manifest,raw,*extra=args
    cfg=json.loads(Path(manifest).read_text(encoding="utf-8"))
    mesh=open_asset(source,cfg)
    if action=="extract":
        record={}
        for name,o in mesh.items():
            o.data.calc_loop_triangles()
            record[name+"_v"]=world(o)
            record[name+"_f"]=np.asarray([tuple(f.vertices) for f in o.data.loop_triangles],dtype=np.int32)
        np.savez_compressed(raw,**record)
    elif action=="apply":
        proposal,save=extra
        a=np.load(raw,allow_pickle=False); p=np.load(proposal,allow_pickle=False)
        ob=mesh["top"]
        for k,o in mesh.items():np.testing.assert_allclose(world(o),a[k+"_v"],atol=1e-7,rtol=0)
        np.testing.assert_array_equal(p["top_f"],a["top_f"])
        after=p["top_v"]; before=world(ob)
        if after.shape!=before.shape or not np.isfinite(after).all():raise ValueError("Invalid PartFit positions")
        delta=np.linalg.norm(after-before,axis=1);ids=np.flatnonzero(delta>1e-6)
        if not 0<len(ids)<=max(1,int(.05*len(before))) or float(delta.max())>.0061:
            raise ValueError("PartFit diff outside local fit limits")
        inv=ob.matrix_world.inverted()
        for i in ids:ob.data.vertices[int(i)].co=inv@Vector(after[int(i)])
        ob.data.update()
        for k,o in mesh.items():
            if k!="top":np.testing.assert_array_equal(world(o),a[k+"_v"])
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(save)),compress=True)
    else:raise ValueError("Unsupported native PartFit operation")


if __name__=="__main__":main(sys.argv[sys.argv.index("--")+1:])
