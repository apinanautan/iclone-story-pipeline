"""Apply one CC5 hand asset with no new keyframes. From Angelo use the CLI help."""
import argparse, math, re, sys
from pathlib import Path
import bpy
from mathutils import Quaternion
PATTERN=re.compile(r'^pose\.bones\["(CC_Base_([LR])_(?:Hand|(?:Thumb|Index|Mid|Ring|Pinky)[123]))"\]\.rotation_quaternion$')
def action_curves(action):
    for layer in action.layers:
        for strip in layer.strips:
            for slot in action.slots:
                bag=strip.channelbag(slot)
                if bag: yield from bag.fcurves
def transforms(rig):
    return {b.name:(tuple(b.location), tuple(b.scale), b.rotation_mode, tuple(b.rotation_quaternion), tuple(b.rotation_euler), tuple(b.rotation_axis_angle)) for b in rig.pose.bones}
def use(rig, library, preset, side, wrist=False, strength=1.0):
    if rig.type!='ARMATURE' or side not in ('L','R') or not 0<strength<=1:
        raise ValueError('Select an armature, L/R and strength 0 < x <= 1.')
    with bpy.data.libraries.load(str(library),link=False,assets_only=True) as (src,dst):
        if preset not in src.actions: raise ValueError(f'Unknown asset {preset!r}; choose from {src.actions}')
        dst.actions=[preset]
    temporary=dst.actions[0]
    try:
        values={}
        for fc in action_curves(temporary):
            m=PATTERN.fullmatch(fc.data_path)
            if not m or m[2]!=side: raise ValueError('Preset is not hand-only or not on the chosen side.')
            bone=m[1]
            if bone.endswith('_Hand') and not wrist: continue
            if len(fc.keyframe_points)!=1 or not 0<=fc.array_index<4: raise ValueError('Expected a single-frame quaternion pose.')
            values.setdefault(bone,{})[fc.array_index]=fc.keyframe_points[0].co.y
        if len(values)!=(16 if wrist else 15) or any(len(x)!=4 for x in values.values()):
            raise ValueError('Incomplete hand preset.')
        if any(n not in rig.pose.bones for n in values):raise ValueError('CC5 bone names do not match.')
        ad=rig.animation_data
        tracks=[] if not ad else [ad.action]+[st.action for tr in ad.nla_tracks if not tr.mute for st in tr.strips if not st.mute and st.type=='CLIP']
        animator_paths=[bpy_name for n in values for bpy_name in [rig.pose.bones[n].path_from_id()]]
        for a in [a for a in tracks if a]:
            if any(any(fc.data_path.startswith(k) for k in animator_paths) for fc in action_curves(a)):
                raise ValueError('These bones already have animation. Apply on a static rig or use a separate editable action.')
        before=transforms(rig)
        for n,channels in values.items():
            b=rig.pose.bones[n]
            start=b.matrix_basis.to_quaternion();target=Quaternion([channels[i] for i in range(4)])
            target.normalize()
            b.rotation_mode='QUATERNION';b.rotation_quaternion=start.slerp(target,strength)
        bpy.context.view_layer.update()
        after=transforms(rig)
        if any(before[n]!=after[n] for n in before if n not in values):
            raise RuntimeError('Unselected channels changed; refused to save.')
        return sum(before[n]!=after[n] for n in values)
    finally:
        bpy.data.actions.remove(temporary)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rig',required=True);ap.add_argument('--side',choices=['L','R'],required=True)
    ap.add_argument('--preset',required=True);ap.add_argument('--library',type=Path,default=Path(__file__).with_name('Hand-Pose-Assets.blend'))
    ap.add_argument('--output',type=Path);ap.add_argument('--wrist',action='store_true');ap.add_argument('--strength',type=float,default=1)
    args=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    rig=bpy.data.objects.get(args.rig)
    if rig is None:ap.error('Rig was not found.')
    if args.output and (args.output.resolve()==Path(bpy.data.filepath).resolve() or args.output.exists()):ap.error('Output must be a new .blend file.')
    print('Changed hand bones:',use(rig,args.library,args.preset,args.side,args.wrist,args.strength),flush=True)
    if args.output:
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
