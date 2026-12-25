import csv
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from scripts.review_video_motion import load_profile, max_patch, run


class DenseVideoReviewTests(unittest.TestCase):
    def test_local_patch(self):
        m = np.zeros((180,320), np.uint8)
        m[:30,:40] = 40
        self.assertEqual(max_patch(m), 40)
        self.assertEqual(max_patch(np.full((131,237), 45, np.uint8)), 45)

    def test_reject_invalid_profile(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"p.json"
            p.write_text('{"cuts":[true]}')
            with self.assertRaises(ValueError):
                load_profile(p)

    def test_every_frame_and_one_frame_fault(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); src=d/"คลิป.mp4"; out=d/"out"
            v=cv2.VideoWriter(str(src),cv2.VideoWriter_fourcc(*"mp4v"),30.,(320,180))
            self.assertTrue(v.isOpened())
            for i in range(65):
                # Region remains visible except a single-frame disappearance.
                x=np.full((180,320,3),100 if i<30 else 190,dtype=np.uint8)
                x[0:45,0:60]=(45,70,105) if i!=7 else (245,245,245)
                x[:20,-20:]=(10,i*2,20)
                v.write(x)
            v.release()
            pf=d/"profile.json"
            pf.write_text(json.dumps({"cuts":[30],"regions":[{
                 "label":"prop","box":[0,.0,.15,.2],"rgb_min":[85,55,30],
                 "rgb_max":[125,85,65],"min_fraction":.90}]}),encoding="utf-8")
            ans=run(src,out,sheet_frames=24,round_seconds=1,profile=pf)
            self.assertTrue(ans["complete"])
            self.assertEqual(ans["frames"],65)
            qa=json.loads(Path(ans["data"]).read_text(encoding="utf-8"))
            self.assertTrue(qa["human_review_required"])
            self.assertEqual(qa["strong_planned_cuts"],[30])
            self.assertEqual([a["frame"] for a in qa["events"] if a["kind"]=="region_below_threshold"],[7])
            self.assertEqual([(i["first"],i["last"]) for i in qa["sheets"]],[(0,23),(24,47),(48,64)])
            with (out/"frames.csv").open(encoding="utf-8-sig") as f:
                self.assertEqual([int(row["frame"]) for row in csv.DictReader(f)],list(range(65)))
            with self.assertRaises(ValueError):
                run(src,out)

