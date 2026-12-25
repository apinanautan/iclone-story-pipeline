import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
spec=importlib.util.spec_from_file_location("bridge",Path(__file__).resolve().parents[1]/"mcp_server/openplugin/story_command_bridge.py")
bridge=importlib.util.module_from_spec(spec);spec.loader.exec_module(bridge)

class BridgeTest(unittest.TestCase):
    def req(self,ops=None):
        return {"version":1,"id":"a"*32,"scene":"iClone 8 - Test.iProject","ops":ops or ["actors","cameras"]}
    def test_allowlist_and_protocol(self):
        bridge.validate(self.req())
        for ops in (["exec"],["save"],["actors","actors"],["props",{}]):
            with self.assertRaises(ValueError):bridge.validate(self.req(ops))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),code="import os"))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),version=True))
    def test_readback_and_scene_mismatch(self):
        name=lambda n:NS(GetName=lambda:n)
        s=NS(GetAvatars=lambda:[name("actor")],GetCameras=lambda:[name("cam")])
        g=NS(GetFps=lambda:None,GetTime=lambda:0)
        api=NS(RScene=s,RGlobal=g)
        self.assertEqual(bridge.inspect_scene(self.req(),api,"iClone 8 - Test.iProject *"),{"actors":["actor"],"cameras":["cam"]})
        with self.assertRaises(ValueError):bridge.inspect_scene(self.req(),api,"Other.iProject")

    def test_typed_edits_validate_scope_and_defaults(self):
        c={"op":"camera_create","camera":"TestCam","scope":[10,20],"keys":[{"frame":10,"position_cm":[0,-200,150],"look_at_cm":[0,0,150],"focal_mm":50}]}
        r=dict(self.req(["scene"]),edits=[c])
        bridge.validate(r)
        self.assertIs(r["dry_run"],True)
        for bad in (dict(c,scope=[11,20]),dict(c,keys=[dict(c["keys"][0],focal_mm=float("nan"))]),dict(c,op="exec"),dict(c,keys=[{"frame":10,"focal_mm":50}])):
            with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[bad]))
        p={"op":"pose_set_keys","actor":"A","object_id":"1","clip_index":0,"clip_frames":[0,100],"scope":[20,50],"keys":[{"frame":30,"bone":"CC_Base_Head","rotation_deg":{"Z":8}}]}
        bridge.validate(dict(self.req(),edits=[p],dry_run=False))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[dict(p,scope=[20,100])]))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[dict(p,keys=[dict(p["keys"][0],rotation_deg={"Z":181})])]))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[p],dry_run=1))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[p,p]))

    def test_client_rejects_adjacent_camera_body_and_lens(self):
        camera={"op":"camera_set_keys","camera":"Cam","object_id":"13","scope":[30,50],
                "keys":[{"frame":40,"focal_mm":24},{"frame":41,"focal_mm":50}]}
        with self.assertRaisesRegex(ValueError,"Focal Length, frames 40 and 41"):
            bridge.validate(dict(self.req(),edits=[camera]))
        motion={"op":"pose_set_keys","actor":"A","object_id":"1","scope":[10,50],
                "clip_index":0,"clip_frames":[0,100],
                "keys":[{"frame":20,"bone":"CC_Base_Head","rotation_deg":{"X":5}},
                        {"frame":21,"bone":"CC_Base_Head","rotation_deg":{"Y":12}}]}
        with self.assertRaisesRegex(ValueError,"frames 20 and 21"):
            bridge.validate(dict(self.req(),edits=[motion]))
        bridge.validate(dict(self.req(),edits=[dict(motion,keys=[
            dict(motion["keys"][0],rotation_deg={"X":5,"Y":12}), 
            dict(motion["keys"][1],bone="CC_Base_L_Hand")])]))

    def test_minimum_is_scene_time_and_existing_pairs_are_not_rewritten(self):
        fps=lambda ticks:NS(TickPerFrame=lambda:ticks)
        self.assertEqual(bridge.minimum_key_frames(fps(100)),6)
        self.assertEqual(bridge.minimum_key_frames(fps(200)),3)
        bridge.guard_key_spacing("Cam", [30], 6, [0,1,24,30,36])
        with self.assertRaisesRegex(ValueError,"frames 30 and 31"):
            bridge.guard_key_spacing("Cam", [30], 6, [31])

    def test_native_existing_camera_and_lens_guard_before_writes(self):
        from unittest.mock import patch
        class T:
            def __init__(self,x=0):self.x=x
            def ToFloat(self):return self.x
            FromValue=classmethod(lambda cls,x:cls(x))
        ctrl=NS(GetKeyCount=lambda:1,GetKeyTimeAt=lambda i,t:setattr(t,"x",30))
        cam=NS(GetName=lambda:"Cam",GetID=lambda:1,GetControl=lambda _:ctrl)
        fps=NS(TickPerFrame=lambda:100,RoundFrameIndex=lambda t:t.x)
        g=NS(GetFps=lambda:fps,GetEndTime=lambda:T(100))
        api=NS(RGlobal=g,RScene=NS(GetCameras=lambda:[cam]),RTime=T)
        e={"op":"camera_set_keys","camera":"Cam","object_id":"1","scope":[20,60],
           "keys":[{"frame":31,"position_cm":[1,2,3]}]}
        q=dict(self.req(),edits=[e],dry_run=False)
        with self.assertRaisesRegex(ValueError,"Transform, frames 30 and 31"):
            bridge.plan_edits(q,api,q["scene"])
        e["keys"]=[{"frame":20,"focal_mm":24},{"frame":25,"focal_mm":27}]
        with self.assertRaisesRegex(ValueError,"Focal Length, frames 20 and 25"):
            bridge.plan_edits(q,api,q["scene"])

    def test_pose_write_receipt_on_fake_native_control(self):
        import math
        from unittest.mock import patch
        class Time:
            def __init__(self,x=0): self.x=x
            def ToFloat(self): return self.x
        class Control:
            def __init__(self): self.values={}
            def SetValue(self,t,val): self.values[t.x]=val
            def GetValue(self,t,dummy): return [None,self.values.get(t.x,0.)]
            def GetKeyCount(self): return len(self.values)
            def GetKeyTimeAt(self,i,t): t.x=sorted(self.values)[i]
        ctrl=Control();updated=[]
        actor=NS(GetName=lambda:"A",GetID=lambda:123,Update=lambda:updated.append(True))
        e={"op":"pose_set_keys","actor":"A","object_id":"123","clip_index":0,"clip_frames":[0,100],"scope":[20,40],"keys":[{"frame":30,"bone":"CC_Base_Head","rotation_deg":{"Z":8}}]}
        plan={"edit":e,"keys":[(ctrl,Time(3000),"CC_Base_Head","Z",30,8.,0.)]}
        scene=NS(GetCurrentCamera=lambda:None,GetSwitchCameraFrameIndexs=lambda fps:[],GetAvatars=lambda:[actor])
        g=NS(GetFps=lambda:None,GetTime=lambda:Time(0),ForceViewportUpdate=lambda:None)
        api=NS(RScene=scene,RGlobal=g,RTime=Time)
        panel=NS(main_window=NS(windowTitle=lambda:"iClone 8 - Test.iProject"))
        req=dict(self.req(),edits=[e],dry_run=False)
        with patch.object(bridge,"plan_edits",return_value=[plan]):
            result=bridge.apply_edits(req,api,panel)
            self.assertEqual(result["status"],"ok")
            self.assertEqual(result["applied"][0]["keys"][0]["degrees"],8.)
            self.assertAlmostEqual(ctrl.values[3000],math.radians(8))
            self.assertEqual(updated,[True])
            dry=bridge.apply_edits(dict(req,dry_run=True),api,panel)
            self.assertEqual(dry["applied"],[])
            self.assertEqual(updated,[True])

    def test_accupose_catalog_and_prepare_validation(self):
        import tempfile
        with tempfile.TemporaryDirectory() as path:
            base=Path(path)
            for pack,name in [("Core","Basic Stand"),("Conversation","Akimbo")]:
                d=base/pack/"Dikpreset";d.mkdir(parents=True)
                (d/(name+".rlDikPreset")).touch();(d/"ignore.txt").touch()
            c=bridge.accupose_catalog(base)
            self.assertEqual(c["total"],2)
            self.assertEqual([x["license"] for x in c["packs"]],["requires_entitlement_check","core"])
        e={"op":"accupose_prepare","actor":"A","object_id":"123","scope":[10,20],"frame":15,"pack":"Core","preset":"Basic Stand","expected_frame":10,"expected_selection":[]}
        q=dict(self.req(),edits=[e])
        bridge.validate(q);self.assertTrue(q["dry_run"])
        for bad in (dict(e,frame=21),dict(e,preset="../escape"),dict(e,expected_selection=[1]),dict(e,expected_selection=["123","123"]),dict(e,op="accupose_apply")):
            with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[bad]))
        with self.assertRaises(ValueError):bridge.validate(dict(self.req(),edits=[e,e]))

    def test_pose_adjust_aliases_and_baseline(self):
        import math
        from unittest.mock import patch
        class T:
            def __init__(self,x=0):self.x=x
            def ToFloat(self):return self.x
            @classmethod
            def FromValue(cls,x):return cls(x)
        class Ctrl:
            def __init__(self):self.values={20:math.radians(3),40:math.radians(4)}
            def GetValue(self,t,dummy):return (None,self.values.get(t.x,math.radians(5)))
            def GetKeyCount(self):return len(self.values)
            def GetKeyTimeAt(self,i,t):t.x=sorted(self.values)[i]
            def SetValue(self,t,v):self.values[t.x]=v
        controls={}
        def ctrl(b,ax):return controls.setdefault((b.GetName(),ax),Ctrl())
        bones=[NS(GetName=lambda n=n:n) for n in bridge.POSE_JOINTS.values()]
        clip=NS(GetControl=lambda kind,b:NS(GetDataBlock=lambda:NS(GetControl=lambda ax:ctrl(b,ax))),
                SceneTimeToClipTime=lambda t:t,ClipTimeToSceneTime=lambda t:t,GetClipLength=lambda:T(100))
        sk=NS(GetClipCount=lambda:1,GetClip=lambda i:clip,GetSkinBones=lambda:bones)
        updated=[];actor=NS(GetName=lambda:"A",GetID=lambda:123,GetSkeletonComponent=lambda:sk,Update=lambda:updated.append(True))
        fps=NS(RoundFrameIndex=lambda t:t.x,IndexedFrameTime=lambda i:T(i),TickPerFrame=lambda:100)
        g=NS(GetFps=lambda:fps,GetStartTime=lambda:T(0),GetEndTime=lambda:T(99),GetTime=lambda:T(0),ForceViewportUpdate=lambda:None)
        scene=NS(GetAvatars=lambda:[actor],GetCurrentCamera=lambda:None,GetSwitchCameraFrameIndexs=lambda fps:[])
        api=NS(RScene=scene,RGlobal=g,RTime=T)
        panel=NS(main_window=NS(windowTitle=lambda:"iClone 8 - Test.iProject"),QtWidgets=None)
        e={"op":"pose_adjust_keys","actor":"A","object_id":"123","clip_index":0,"clip_frames":[0,100],"scope":[20,40],"keys":[{"frame":30,"joint":"head","delta_deg":{"Z":8}},{"frame":30,"joint":"left_index_1","rotation_deg":{"X":12}}]}
        q=dict(self.req(),edits=[e],dry_run=True);q["ops"]=[]
        self.assertEqual(len(bridge.POSE_JOINTS),51)
        self.assertEqual(bridge.pose_joint("right_middle_3"),"CC_Base_R_Mid3")
        self.assertEqual(bridge.validate_pose_adjust(e,True),6)
        with self.assertRaises(ValueError):bridge.validate(dict(q,dry_run=False))
        for bad in (dict(e,keys=[dict(e["keys"][0],frame=20)]),dict(e,keys=[dict(e["keys"][0],joint="root")]),dict(e,keys=[e["keys"][0],dict(e["keys"][0],joint="CC_Base_Head")]),dict(e,keys=[dict(e["keys"][0],rotation_deg={"X":2})])):
            with self.assertRaises(ValueError):bridge.validate(dict(q,edits=[bad]))
        with patch.object(bridge,"clip_frames",return_value=[0,100]),patch.object(bridge,"accu_dialog",return_value=None):
            pre=bridge.apply_edits(q,api,panel)
            self.assertEqual(pre["status"],"ok")
            close=dict(e,keys=[dict(e["keys"][0],frame=24)],preserve_edges=False)
            with self.assertRaisesRegex(ValueError,"frames 20 and 24"):
                bridge.apply_edits(dict(q,edits=[close]),api,panel)
            self.assertFalse(updated)
            plan=pre["plans"][0];self.assertEqual(len(plan["samples"]),6)
            self.assertEqual(len([x for x in plan["samples"] if x["anchor"]]),4)
            self.assertEqual(plan["key_operations"],2)
            self.assertFalse(updated)
            apply=dict(q,edits=[dict(e,plan_token=plan["plan_token"])],dry_run=False)
            result=bridge.apply_edits(apply,api,panel)
            self.assertEqual(result["status"],"ok")
            self.assertEqual(sorted(x["degrees"] for x in result["applied"][0]["keys"]),[12.,13.])
            head=controls[("CC_Base_Head","Rotation/RotationZ")]
            self.assertAlmostEqual(math.degrees(head.values[20]),3.)
            self.assertAlmostEqual(math.degrees(head.values[40]),4.)
            with self.assertRaisesRegex(ValueError,"baseline changed"):bridge.apply_edits(apply,api,panel)
            self.assertEqual(updated,[True])
            sk.GetClipCount=lambda:2
            with self.assertRaisesRegex(ValueError,"intersects"):bridge.apply_edits(q,api,panel)
