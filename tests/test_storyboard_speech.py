import unittest
from mcp_server.openplugin.storyboard_plan import speech_requirements
class SpeechTests(unittest.TestCase):
    def test_dialogue_and_narration(self):
        seg=[{"t":[0,1],"who":"narrator"},{"t":[1,2],"who":"Actor"}]
        beat={"frames":[60,119],"speech":{"mode":"dialogue","segment_ids":[2]}}
        spec={"fps":60,"shots":[{"id":"T4_C01","frames":[0,119],"acting":[{"actor":"Actor","beats":[{"frames":[0,59],"speech":{"mode":"listen"}},beat]}]}]}
        result=speech_requirements(spec,seg,True)
        self.assertEqual(result["status"],"required")
        self.assertEqual(result["windows"][0]["audio_windows"][0]["frames"],[60,119])
        self.assertEqual(result["windows"][0]["audio_windows"][0]["seconds"],[1,2])
        seg[1]["who"]="unverified"
        self.assertTrue(speech_requirements(spec,seg,True)["windows"][0]["speaker_check_required"])
        beat["speech"]={"mode":"listen"}
        self.assertEqual(speech_requirements(spec,seg,True)["status"],"unknown")
        seg[1]["who"]="narrator"
        self.assertEqual(speech_requirements(spec,seg,True)["status"],"not_required")
        seg[1]["who"]="Actor"
        self.assertEqual(speech_requirements(spec,seg,True)["status"],"required_unmapped")
        self.assertEqual(speech_requirements({},seg,False)["status"],"unknown")
    def test_invalid_segment_and_clipping(self):
        seg=[{"t":[0.5,1.5],"who":"Actor"}]
        beat={"frames":[0,59],"speech":{"mode":"dialogue","segment_ids":[1,2]}}
        spec={"fps":60,"shots":[{"id":"S","frames":[0,59],"acting":[{"actor":"Actor","beats":[beat]}]}]}
        r=speech_requirements(spec,seg,True)
        self.assertEqual(r["windows"][0]["audio_windows"][0]["frames"],[30,59])
        self.assertTrue(r["issues"])
        self.assertEqual(r["status"],"required")
if __name__=="__main__":unittest.main()
