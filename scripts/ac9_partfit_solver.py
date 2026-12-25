"""Offline PartFit optimiser and independent exact layer guards."""
from pathlib import Path
import json
import sys
import numpy as np
from scipy.spatial import cKDTree
import torch
from partfit.core.types import Mesh
from partfit.pipeline.crossings import count_intermesh_crossings
from partfit.pipeline.deform import deform_contact_parts


def solve(data):
    def obj(name):return Mesh(data[name+"_v"],data[name+"_f"],name)
    body,top,lower=map(obj,("base","top","bottom"))
    trims=[obj(k[:-2]) for k in data.files if k.startswith("trim_") and k.endswith("_v")]
    def count(a,b):return count_intermesh_crossings(a,b)[0]
    crossings,ids,_=count_intermesh_crossings(top,lower)
    base_before=count(body,top)
    before_trim={x.name:count(top,x) for x in trims}
    receipt=dict(layer_crossings_before=crossings,body_crossings_before=base_before,
                 protected_before=before_trim,protected_after=before_trim)
    if base_before:
        return None,dict(receipt,status="blocked_body_contact",reason="Fix fit against avatar in AC9 first")
    if crossings==0:
        return None,dict(receipt,status="clean_no_change",layer_crossings_after=0,changed_vertices=0)
    if not torch.cuda.is_available():
        return None,dict(receipt,status="cuda_missing")
    fit=deform_contact_parts(body,{"bottom":lower,"top":top},[("top","bottom")],
                             {"top":1.,"bottom":0.},device="cuda")
    start=top.vertices
    np.testing.assert_array_equal(top.faces,fit.deformed_parts["top"].faces)
    delta=fit.deformed_parts["top"].vertices-start
    near=cKDTree(start[ids]).query(start)[0]
    for radius in (.020,.030,.045,.060):
        u=np.clip((1-near/radius)*1.5,0,1)
        v=start+delta*(u*u*(3-2*u))[:,None]
        moved=np.linalg.norm(v-start,axis=1)
        n=int(np.count_nonzero(moved>1e-6))
        if not 0<n<=max(1,int(len(v)*.05)) or moved.max()>.006:continue
        t=Mesh(v,top.faces,"top")
        after=count(t,lower)
        if after or count(t,body)>base_before:continue
        guard={x.name:count(t,x) for x in trims}
        if guard!=before_trim:continue
        return v,dict(receipt,status="candidate_ready",layer_crossings_after=after,
                      body_crossings_after=0,changed_vertices=n,max_displacement_mm=float(moved.max()*1000),
                      radius_mm=radius*1000,protected_after=guard)
    return None,dict(receipt,status="no_safe_local_improvement",
                     unrestricted_solver=fit.report)


if __name__=="__main__":
    a,npz,out=map(Path,sys.argv[1:])
    d=np.load(a,allow_pickle=False)
    v,r=solve(d)
    if v is not None:np.savez_compressed(npz,top_v=v,top_f=d["top_f"])
    out.write_text(json.dumps(r,indent=2),encoding="utf-8")
