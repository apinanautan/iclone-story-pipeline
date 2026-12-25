import unittest
from scripts.workspace_mascot_motion import CLIPS, MotionPlayer, motion_frame, validate_motion


class MascotMotionTests(unittest.TestCase):
    def plan(self):
        return {"clip":"sip","keys":[{"frame":132,"ms":1500},{"frame":152,"ms":3000}]}

    def test_two_keys_are_interpolated_and_return_to_base(self):
        p=validate_motion(self.plan())
        self.assertEqual(motion_frame(p,0),96)
        self.assertEqual(motion_frame(p,750),114)
        self.assertEqual(motion_frame(p,1500),132)
        self.assertEqual(motion_frame(p,2250),142)
        self.assertEqual(motion_frame(p,3000),152)
        self.assertEqual(motion_frame(p,4755),191)
        self.assertIsNone(motion_frame(p,4756))

    def test_malformed_and_work_frames_rejected(self):
        for plan in (None,{"clip":"work","keys":[]},
                     {"clip":"sip","keys":[{"frame":70,"ms":1000},{"frame":152,"ms":3000}]},
                     {"clip":"sip","keys":[{"frame":132,"ms":True},{"frame":152,"ms":3000}]},
                     {"clip":"sip","keys":[{"frame":132,"ms":1500},{"frame":152,"ms":1600}]}):
            self.assertIsNone(validate_motion(plan))
        for clip,(lo,hi,k1,k2) in CLIPS.items():
            p=validate_motion({"clip":clip,"keys":[{"frame":k1[0],"ms":1000},{"frame":k2[1],"ms":3000}]})
            self.assertIsNotNone(p)
            for ms in range(0,9000,17):
                f=motion_frame(p,ms)
                if f is not None:
                    self.assertTrue(lo<=f<=hi)
                    self.assertFalse(64<=f<=95)

    def test_actual_work_has_priority_and_pending_expires(self):
        player=MotionPlayer()
        self.assertTrue(player.request(self.plan(),100))
        self.assertIsNone(player.frame(101,working=True))
        self.assertEqual(player.frame(102),96)
        self.assertEqual(player.frame(103.5),132)
        self.assertIsNone(player.frame(104,working=True))
        self.assertIsNone(player.frame(105))
        player.request(self.plan(),200)
        self.assertIsNone(player.frame(219,working=True))
        self.assertIsNone(player.plan)
