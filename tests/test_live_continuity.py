from pathlib import Path
import os,json,unittest,sys,math,copy
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from mcp_server.openplugin import live_standard as L
from mcp_server.openplugin import part_review as P
ref=root/"plugin/chatgpt/iclone-story-tools/skills/iclone-story-tools/references/workflow-checklists.md"
policy=L.policy_from(ref.read_text(encoding="utf-8-sig"))
class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.shot={"id":"C01","frames":[0,60],"move":10.0,"focal":50,"dof":{"enabled":True},"acting":[{"actor":"A","body_mode":"pose","action":"hold a seated pose","travel":False}]}
        self.actors={"A":{"id":1}}
        self.rows=[]
        for f in range(0,61,2):
            x=f/60
            self.rows.append({"f":f,"elapsed":x,"playing":f<60,"camera":"C01","camera_data":{"position":[10*x,0,150],"q":[0,0,0,1],"focal_mm":50,"dof":True},"actors":{"A":{"id":1,"root":[0,260,0],"root_q":[0,0,0,1],"head":[0,260,125],"q":[0,0,0,1],"Hip":[0,260,60],"L_Hand":[10,260,75],"R_Hand":[-10,260,75],"L_Foot":[10,260,0],"R_Foot":[-10,260,0],"visible_flag":True}}})
        self.play={"schema":"native_playback_v1","complete":True,"actual_play":True,"samples":self.rows}
    def runcheck(self):
        return L.continuity_checks(self.shot,60.,policy,self.play,self.actors)
    def checks(self):return {x["check"] for x in self.runcheck()[0]}
    def test_dense_smooth(self):self.assertEqual(self.checks(),set())
    def test_sparse_does_not_pass(self):
        self.play["samples"]=self.rows[::5]
        self.assertIn("playback_sampling_insufficient",self.checks())
    def test_seek_not_play(self):
        self.play["actual_play"]=False
        self.assertIn("playback_evidence_missing",self.checks())
    def test_head_pop_despite_valid_clip_settings(self):
        self.rows[14]["actors"]["A"]["q"]=[0,0,math.sin(math.pi/8),math.cos(math.pi/8)]
        self.assertIn("head_motion_pop",self.checks())
    def test_actor_identity_switch(self):
        self.rows[15]["actors"]["A"]["id"]=2
        self.assertIn("actor_identity_switch",self.checks())
    def test_camera_jump(self):
        self.rows[15]["camera_data"]["position"]=[90,0,150]
        self.assertIn("camera_position_pop",self.checks())
    def test_camera_missing_dof(self):
        self.rows[15]["camera_data"]["dof"]=False
        self.assertIn("camera_dof_playback",self.checks())
    def test_camera_static_when_move_planned(self):
        for row in self.rows:row["camera_data"]["position"]=[0,0,150]
        self.assertIn("camera_motion_distance",self.checks())
    def test_zoom_matches_planned_keys_with_easing(self):
        self.shot["focal_keys"]=[{"frame":0,"mm":50},{"frame":30,"mm":58},{"frame":60,"mm":51}]
        for row in self.rows:
            f=row["f"]
            progress=(f if f<=30 else f-30)/30
            ease=progress*progress*(3-2*progress)
            row["camera_data"]["focal_mm"]=50+8*ease if f<=30 else 58-7*ease
        self.assertEqual(self.checks(),set())
        self.rows[15]["camera_data"]["focal_mm"]=54
        self.assertIn("camera_focal_playback",self.checks())
    def test_incomplete_zoom_playback_still_fails(self):
        self.shot["focal_keys"]=[{"frame":0,"mm":50},{"frame":30,"mm":58},{"frame":60,"mm":51}]
        self.play["samples"]=self.rows[:6]
        self.play["complete"]=False
        self.assertIn("playback_sampling_insufficient",self.checks())
    def test_frozen_walk(self):
        self.shot["acting"][0].update(action="walk away",travel=True)
        self.assertTrue({"storyboard_action_mode","storyboard_action_frozen"}<=self.checks())
    def test_missing_action_plan(self):
        self.shot["acting"][0].pop("travel")
        self.assertIn("storyboard_action_plan",self.checks())
    def test_cut_camera_mismatch(self):
        self.rows[12]["camera"]="C02"
        self.assertIn("playback_camera_switch",self.checks())
    def test_hand_jerk(self):
        self.rows[13]["actors"]["A"]["L_Hand"]=[100,260,75]
        self.assertIn("L_Hand_motion_pop",self.checks())
    def test_actorless_shot_needs_only_cast_visual_proof(self):
        self.shot["acting"]=[];self.shot["no_cast_reason"]="empty porch"
        snap={"story":"S","part":1,"policy_hash":L.digest(policy),"fps":60.,"actors":{"A":{"id":1}},
              "samples":{"0":{"camera":"C01","camera_data":self.rows[0]["camera_data"]},
                         "60":{"camera":"C01","camera_data":self.rows[-1]["camera_data"]}},"playback":self.play}
        res=L.evaluate({"story":"S","part":1,"shots":[self.shot]},policy,snap,{},root)["shots"][0]
        self.assertEqual([x["check"] for x in res["issues"]],["cast_visual"])
        self.assertEqual(res["continuity_issues"],[])
        self.assertFalse(L.has_cast_plan({"acting":[]}))
class MotionEntryTests(unittest.TestCase):
    def check(self,start,kind="face",entry=None,cut=2128,name="turn"):
        return L.entry_motion_checks([{"start":start,"end":cut+99,"name":name}],
                                     {"frames":[cut,cut+120]},entry or {},60,kind,policy)
    def test_late_and_on_cut_are_flagged(self):
        for frame in (2128,2132):
            self.assertEqual(self.check(frame)[0]["start_by_frame"],2113)
    def test_earlier_motion_and_default_body_are_unaffected(self):
        self.assertEqual(self.check(2113),[])
        self.assertEqual(self.check(0,cut=0),[])
        self.assertEqual(self.check(2128,kind="body",name="Default"),[])
    def test_documented_after_cut_beat_is_not_moved(self):
        self.assertEqual(self.check(2132,entry={"intentional_on_camera_motion":[
            {"frame":2132,"kind":"face","reason":"Reacts to a line just heard"}]}),[])
        self.assertTrue(self.check(2132,entry={"intentional_on_camera_motion":[
            {"frame":2132,"kind":"face","reason":""}]}))


class ImportFadeTests(unittest.TestCase):
    def setup_region(self,second=False,cross_room=False):
        from types import SimpleNamespace as NS
        class T:
            def __init__(self,v=0):self.v=v
            def ToFloat(self):return self.v
            FromValue=classmethod(lambda cls,v:cls(v))
        class Clip:
            def __init__(self,a,b):
                self.a,self.b=a,b;self.handles=[0]*4
            def ClipTimeToSceneTime(self,t):return T(self.a*100+t.v)
            def GetClipLength(self):return T((self.b-self.a)*100)
            def GetTransitionData(self):return [T(v) for v in self.handles]
            def SetTransitionData(self,v):self.handles=[x.v for x in v]
        clips=[Clip(20,90)] if not second else [Clip(20,90),Clip(90,160)]
        f=NS(TickPerFrame=lambda:100,IndexedFrameTime=lambda k:T(k*100),RoundFrameIndex=lambda t:round(t.v/100))
        api=NS(RTime=T,RStatus=NS(Success=True))
        tk=NS(GetClipCount=lambda:len(clips),GetClip=lambda i:clips[i])
        sh={"id":"C01","frames":[0,89],"scene":"living","acting":[{"actor":"A","visible":True}]}
        sh2=dict(sh,id="C02",frames=[90,179],scene="clinic" if cross_room else "living")
        return api,f,tk,clips,{"shots":[sh,sh2]},sh2 if second else sh
    def test_scoped_motion_preserves_both_adjacent_handles(self):
        R,f,t,c,s,h=self.setup_region(True)
        c.append(type(c[0])(160,210))
        c[0].handles=[100,100,200,-200]
        c[2].handles=[300,300,400,-400]
        old=[x.handles[:] for x in c]
        fades=L.apply_import_fades(R,f,t,c[1],90,160,s,h,"A",isolated=True)
        self.assertEqual([c[0].handles,c[2].handles],[old[0],old[2]])
        self.assertEqual([x["window"] for x in fades],[[90,105],[145,160]])
    def test_walk_tilt_uses_height_independent_world_vector(self):
        samples={391:{"Hip":[0,0,55.5],"Head":[0,40,55.8]},
                 392:{"Hip":[50,0,20],"Head":[51,1,46]}}
        self.assertEqual(L.angelo_walk_check(samples)["folded_frames"],[391])
        for bad in ({},{"Hip":[0]*3,"Head":[0]*3},{"Hip":[0]*3,"Head":[0,0,float("nan")]}):
            with self.assertRaises(RuntimeError):L.angelo_walk_check({1:bad})
    def test_no_neighbours_single_triangles(self):
        R,f,t,c,s,h=self.setup_region()
        r=L.apply_import_fades(R,f,t,c[0],20,90,s,h,"A")
        self.assertEqual([q["mode"] for q in r],["single_triangle","single_triangle"])
        self.assertEqual(c[0].handles,[1500,1500,1500,-1500])
    def test_same_room_x_is_symmetric_and_no_span_moved(self):
        R,f,t,c,s,h=self.setup_region(True)
        r=L.apply_import_fades(R,f,t,c[1],90,160,s,h,"A")
        self.assertEqual(r[0]["window"],[75,90])
        self.assertEqual(r[0]["mode"],"paired_x")
        self.assertEqual(c[0].handles,[0,0,1500,-1500])
        self.assertEqual(c[1].handles,[1500,0,1500,-1500])
        observed=[{"name":"A","start":q.a,"end":q.b,"transition":q.handles[0]/100,
                  "transition_data":[v/100 for v in q.handles],"speed":.68} for q in c]
        self.assertEqual(L.clip_checks(observed,20,159,60,"body",policy)[2],[])
        self.assertEqual(L.entry_motion_checks(observed,h,h["acting"][0],60,"body",policy),[])
        self.assertEqual([(q.a,q.b) for q in c],[(20,90),(90,160)])
    def test_room_cut_leaves_other_clip_untouched(self):
        R,f,t,c,s,h=self.setup_region(True,True)
        r=L.apply_import_fades(R,f,t,c[1],90,160,s,h,"A")
        self.assertEqual(r[0]["mode"],"single_triangle")
        self.assertEqual(c[0].handles,[0]*4)
    def test_overlapping_clip_bodies_rejected_before_write(self):
        R,f,t,c,s,h=self.setup_region(True)
        c[0].b=93
        with self.assertRaisesRegex(RuntimeError,"bodies overlap"):
            L.apply_import_fades(R,f,t,c[1],90,160,s,h,"A")
        self.assertEqual(c[1].handles,[0]*4)

class TransitionConflictTests(unittest.TestCase):
    def pair(self,kind):
        gap=60 if kind=="body" else 36
        return [{"name":"front","start":0,"end":200,"speed":.68,"transition":0,"transition_data":[0,0,0,0]},
                {"name":"back","start":200+gap,"end":500,"speed":.68,"transition":gap,"transition_data":[gap,0,0,0]}]
    def check(self,p,kind,a=0,b=499):
        _,joins,errors=L.clip_checks(p,a,b,60,kind,policy)
        return joins,{x["check"] for x in errors}
    def test_continuous_single_clip_no_transition_required(self):
        p=self.pair("body");p[0]["end"]=500
        self.assertEqual(self.check(p[:1],"body"),([],set()))
    def test_good_touching_clips_do_not_require_x(self):
        p=self.pair("body");p[1].update(start=200,transition=0,transition_data=[0,0,0,0])
        joins,issues=self.check(p,"body")
        self.assertTrue(joins);self.assertEqual(issues,set())
    def test_one_sided_bridge_body_and_face(self):
        for k in ("body","face"):
            joins,issues=self.check(self.pair(k),k)
            self.assertTrue(joins[0]["one_sided_bridge"]); self.assertEqual(issues,set())
    def test_legacy_x_now_blocks_body_and_face(self):
        for k,cross in (("body",90),("face",60)):
            p=self.pair(k); gap=p[1]["transition"]
            p[0]["transition_data"]=[0,0,gap+cross+12,-cross]
            p[1].update(transition=gap+cross,transition_data=[gap+cross,0,0,0])
            joins,issues=self.check(p,k)
            self.assertTrue(joins[0]["competing_overlap"])
            self.assertIn(k+"_transition_conflict",issues)
    def test_clip_overlap_at_cut_blocks_even_at_short_scope(self):
        p=self.pair("body");p[0]["end"]=310
        self.assertIn("body_transition_conflict",self.check(p,"body",270,280)[1])
    def test_naked_gap_fails(self):
        p=self.pair("face");p[1].update(transition=0,transition_data=[0,0,0,0])
        self.assertEqual(self.check(p,"face")[1],{"face_transition_gap","face_coverage"})
    def test_clean_bridge_covers_end_of_previous_shot(self):
        self.assertEqual(self.check(self.pair("body"),"body",0,259)[1],set())
    def test_nested_overlaps_block(self):
        p=self.pair("body")
        p[0]["end"]=500
        p.insert(1,dict(p[1],name="middle",start=220,end=235,transition=0,transition_data=[0,0,0,0]))
        self.assertIn("body_transition_conflict",self.check(p,"body",400,450)[1])
if __name__=="__main__":unittest.main()