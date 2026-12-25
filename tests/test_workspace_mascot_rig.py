import unittest
from scripts.workspace_mascot_rig import validate_program,program_pose,render_pose,NEUTRAL

class RigTests(unittest.TestCase):
    def example(self):
        return {"type":"rig","keys":[{"ms":600,**NEUTRAL,"left_arm":-120,"lift":8,"head":15},
            {"ms":1300,**NEUTRAL,"right_arm":130,"tilt":-12,"lift":2}]}

    def test_new_poses_are_synthesized(self):
        plan=validate_program(self.example())
        self.assertIsNotNone(plan)
        self.assertEqual(program_pose(plan,0),NEUTRAL)
        a=render_pose(program_pose(plan,600))
        b=render_pose(program_pose(plan,1300))
        self.assertNotEqual(a.tobytes(),b.tobytes())
        self.assertEqual(a.size,(104,76))
        self.assertEqual(a.crop((59,0,104,76)).tobytes(),b.crop((59,0,104,76)).tobytes())
        self.assertEqual(program_pose(plan,1950),NEUTRAL)
        self.assertIsNone(program_pose(plan,1951))

    def test_reject_unbounded_or_nonmoving_program(self):
        for bad in (None,{"clip":"idle","keys":[]},{"type":"rig","keys":[{"ms":500,**NEUTRAL},{"ms":1000,**NEUTRAL}]}):
            self.assertIsNone(validate_program(bad))
        p=self.example();p["keys"][0]["left_arm"]=999
        self.assertIsNone(validate_program(p))
        p=self.example();p["keys"][0]["code"]="print(1)"
        self.assertIsNone(validate_program(p))

    def test_explicit_program_uses_new_pixel_poses_even_during_work(self):
        from scripts.workspace_mascot_motion import MotionPlayer
        player=MotionPlayer()
        self.assertTrue(player.request(self.example(),100))
        self.assertEqual(player.frame(100,working=True),NEUTRAL)
        pose=player.frame(100.6,working=True)
        self.assertAlmostEqual(pose["lift"],8)
        self.assertAlmostEqual(pose["left_arm"],-120)
        self.assertIsNone(player.frame(102,working=True))

    def test_sparse_model_keyframes_are_normalized(self):
        plan=validate_program({"type":"rig","keys":[{"ms":500,"lift":7,"left_arm":100},{"ms":1100,"right_arm":-100,"head":10}]})
        self.assertIsNotNone(plan)
        self.assertEqual(plan["keys"][0]["right_arm"],0)
        self.assertEqual(plan["keys"][1]["lift"],0)
        self.assertEqual(plan["keys"][1]["right_arm"],-100)
        self.assertIsNone(validate_program({"type":"rig","keys":[{"ms":500,"unknown":1},{"ms":900,"lift":2}]}))

    def test_varied_prop_activities_generate_new_pixels(self):
        from scripts.workspace_mascot_rig import ACTIVITIES
        examples={
            "ball":[{"ms":500,"right_leg":-30,"ball_x":35,"ball_y":62},{"ms":1200,"right_leg":0,"ball_x":46,"ball_y":44}],
            "drink":[{"ms":500,"right_arm":110,"head":8},{"ms":1200,"right_arm":15}],
            "read":[{"ms":500,"left_arm":-40,"right_arm":40,"head":12},{"ms":1200,"head":-6}],
            "stretch":[{"ms":500,"left_arm":95,"right_arm":-95},{"ms":1200,"head":6}],
            "bow":[{"ms":500,"tilt":15},{"ms":1200,"head":-15}],
            "wave":[{"ms":500,"right_arm":-100},{"ms":1200,"right_arm":125}]}
        rendered=set()
        for name in ACTIVITIES:
            plan=validate_program({"type":"rig","activity":name,"keys":examples[name]})
            self.assertIsNotNone(plan,name)
            a=render_pose(program_pose(plan,500))
            b=render_pose(program_pose(plan,1200))
            self.assertNotEqual(a.tobytes(),b.tobytes(),name)
            self.assertEqual(a.crop((59,0,104,76)).tobytes(),b.crop((59,0,104,76)).tobytes())
            rendered.add(a.tobytes())
        self.assertEqual(len(rendered),len(ACTIVITIES))
        self.assertIsNone(validate_program({"type":"rig","activity":"drink","keys":examples["wave"]}))
        self.assertIsNone(validate_program({"type":"rig","activity":"wave","keys":[{"ms":500,"lift":8,"right_arm":-100},{"ms":1200,"right_arm":100}]}))
        self.assertIsNone(validate_program({"type":"rig","activity":"ball","keys":[{"ms":500,"right_leg":-30,"ball_x":200},{"ms":1200,"ball_x":45}]}))
