"""Remove one explicitly selected prop using the normal Scene Manager Delete menu.
No RLPy bypass, physical mouse, global keys, saving, or automatic repeat.
The menu must already be open and visually verified by the operator/agent.
"""
import argparse, json, runpy, sys, time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ui=runpy.run_path(str(ROOT/'tools/motion_ai/ic_import_external.py'),run_name='ui_helpers')
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def read(a):
    return ui['cli']('scene_command',{'expected_scene':a.scene,'ops':['scene','props','accupose_ui','cuts','camera_keys','actor_rig']})
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scene',required=True);p.add_argument('--prop',required=True);p.add_argument('--object-id',required=True)
    p.add_argument('--replacement',required=True);p.add_argument('--menu-rect',nargs=4,type=int,required=True)
    p.add_argument('--delete-point',nargs=2,type=int,required=True)
    a=p.parse_args()
    ui['check_writer']()
    before=read(a)
    require(ui['normal'](before['scene']['title'])==ui['normal'](a.scene),'Wrong project')
    require(a.prop!=a.replacement and before['props'].count(a.prop)==1 and before['props'].count(a.replacement)==1,'Old/new prop identity is ambiguous')
    require(before['accupose_ui']['selected']==[{'name':a.prop,'object_id':a.object_id}],'Exact old prop not selected')
    main=[h for h in ui['visible_windows']() if ui['normal'](ui['title'](h))==ui['normal'](a.scene)]
    require(len(main)==1,'Expected one matching project window')
    menus=ui['popup_windows'](ui['pid'](main[0]))
    require(len(menus)==1 and list(ui['rect'](menus[0]))==a.menu_rect,'Observed menu changed; do not click')
    x,y=a.delete_point;l,t,r,b=a.menu_rect
    require(0<x<r-l and 0<y<b-t,'Delete point outside verified menu')
    ui['point_click'](menus[0],x,y)
    time.sleep(.3)
    after=read(a)
    expect=Counter(before['props']);expect.subtract([a.prop])
    protected=all(before[k]==after[k] for k in ('cuts','camera_keys','actor_rig'))
    removed=(Counter(after['props'])==+expect and after['props'].count(a.replacement)==1)
    result={'scene':after['scene'],'removed_prop':a.prop,'object_id':a.object_id,'replacement':a.replacement,'removed_exactly_one':removed,'protected_camera_and_actor':protected,'saved':False}
    print(json.dumps(result,ensure_ascii=False),flush=True)
    require(removed and protected,'Native readback differs; inspect and do not repeat or save')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('ABORT / RECONCILE:',str(e),file=sys.stderr);sys.exit(2)
