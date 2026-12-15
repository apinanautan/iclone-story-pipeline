"""iClone Look Match: copy a verified local lighting preset into a new Angelo file."""
from pathlib import Path
import argparse
import json
import math
import sys

def snapshot(scene):
    v=scene.view_settings
    out={k:getattr(v,k) for k in ('view_transform','look','exposure','gamma','use_curve_mapping')}
    if v.use_curve_mapping:
        m=v.curve_mapping
        out['mapping']={k:getattr(m,k) for k in ('tone','use_clip','clip_min_x','clip_min_y','clip_max_x','clip_max_y')}
        out['mapping'].update(black_level=list(m.black_level),white_level=list(m.white_level))
        out['curves']=[[(tuple(p.location),p.handle_type) for p in c.points] for c in m.curves]
    return out

def apply_view(scene, source):
    src=snapshot(source); dst=scene.view_settings
    scene.display_settings.display_device=source.display_settings.display_device
    for k in ('view_transform','look','exposure','gamma','use_curve_mapping'):
        setattr(dst,k,src[k])
    if src['use_curve_mapping']:
        m=dst.curve_mapping;m.initialize()
        for k,v in src['mapping'].items():setattr(m,k,v)
        for c,points in zip(m.curves,src['curves']):
            while len(c.points)>2:c.points.remove(c.points[1])
            c.points[0].location=points[0][0];c.points[-1].location=points[-1][0]
            for pos,h in points[1:-1]:c.points.new(*pos)
            for p,(_,h) in zip(c.points,points):p.handle_type=h
        m.update()
    if snapshot(scene)!=src:raise RuntimeError('Look settings failed readback verification')

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--preset-blend',required=True,type=Path)
    ap.add_argument('--preset-scene',required=True)
    ap.add_argument('--target-scene',required=True)
    ap.add_argument('--origin-offset',nargs=3,type=float,default=(0,0,0),metavar=('X','Y','Z'))
    ap.add_argument('--mute-existing',action='store_true',help="Mute old target-only lights in the new file; never delete them")
    ap.add_argument('--copy-world',action='store_true',help='Also use preset world; otherwise retain target world / HDRI')
    ap.add_argument('--apply',action='store_true',help='Only with explicit separate output; default is inspection')
    ap.add_argument('--output',type=Path)
    args=ap.parse_args(argv)
    import bpy
    from mathutils import Vector
    file=args.preset_blend.resolve(strict=True)
    if not bpy.data.filepath or file.suffix.lower()!='.blend':ap.error('Open the target .blend and supply a real preset .blend')
    original=Path(bpy.data.filepath).resolve(strict=True)
    if file==original:ap.error('Preset file must differ from the target')
    target=bpy.data.scenes.get(args.target_scene)
    if target is None or target.library:ap.error('Target scene must be an exact local scene name')
    if not all(math.isfinite(x) and abs(x)<=1000 for x in args.origin_offset):ap.error('Offset must be a finite number of meters')
    output=None
    if args.apply:
        if args.output is None:ap.error('--apply needs --output with a new path')
        output=args.output.resolve()
        if output.suffix.lower()!='.blend' or output.exists() or output in (original,file) or not output.parent.is_dir():
            ap.error('Output must be a new .blend in an existing folder')
    elif args.output is not None:ap.error('--output applies only with --apply')
    before_scenes=[x for x in bpy.data.scenes]
    before_lights=[x for x in target.objects if x.type=='LIGHT' and not x.hide_render]
    shared=[x.name for x in before_lights if x.library or any(x.name in sc.objects for sc in before_scenes if sc!=target)]
    with bpy.data.libraries.load(str(file),link=False) as (a,b):
        if args.preset_scene not in a.scenes:ap.error('Preset scene not found; available: '+', '.join(a.scenes))
        b.scenes=[args.preset_scene]
    source=b.scenes[0]
    lamps=[x for x in source.objects if x.type=='LIGHT' and not x.hide_render]
    if not lamps or any(x.type!='LIGHT' for x in source.objects):
        raise RuntimeError('Use a dedicated lights-only preset scene, not a production scene')
    failures=[]
    if shared:failures.append('Active lights used in other scenes: '+', '.join(shared))
    if before_lights and not args.mute_existing:failures.append('Target has active lights; explicitly request --mute-existing or use an empty lighting setup')
    receipt={'tool':'iClone Look Match','target_scene':target.name,'preset_scene':args.preset_scene,
             'preset_lights':[x.name for x in lamps],'old_lights':[x.name for x in before_lights],
             'blocked':failures,'will_copy_world':args.copy_world,'changes_skin':False,'rendered':False}
    if not args.apply:
        print(json.dumps(dict(receipt,applied=False),ensure_ascii=False))
        return
    if failures:
        ap.error('; '.join(failures))
    col=bpy.data.collections.new('iClone Look Match')
    target.collection.children.link(col)
    off=Vector(args.origin_offset)
    for x in lamps:
        y=x.copy();y.name='Look Match · '+x.name
        y.data=x.data.copy();y.parent=None;col.objects.link(y)
        matrix=x.matrix_world.copy();matrix.translation+=off;y.matrix_world=matrix
        assert y.type=='LIGHT' and abs(y.data.energy-x.data.energy)<1e-5
    for x in before_lights:x.hide_render=True;x.hide_viewport=True
    apply_view(target,source)
    if args.copy_world:target.world=source.world
    receipt['new_lights']=[x.name for x in col.objects]
    bpy.data.scenes.remove(source)
    if output.exists():raise RuntimeError('Output path already exists; did not overwrite')
    bpy.ops.wm.save_as_mainfile(filepath=str(output),compress=True)
    if not output.is_file() or output.stat().st_size<100:raise RuntimeError('Output save not verified')
    print(json.dumps(dict(receipt,applied=True,output=str(output)),ensure_ascii=False))

if __name__=='__main__':
    main(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
