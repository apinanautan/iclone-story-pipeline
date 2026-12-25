from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock,patch
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import json
from scripts import workspace_cc5_workflow as w

class StationTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        (self.root/'stories').mkdir()
        (self.root/'stories/story.json').write_text(json.dumps({'characters':{'story_a':{'face':{'age':24}}}}))
        self.info=dict(job='story_a',live=dict(names=['A'],body=dict(id='1'),head_diffuse=[4096,4096]),
                       stations={'face':dict(first='portrait',steps=[dict(key='portrait',state='pending')])},
                       face_uv=dict(status='needs_cc5_export'))
        self.tool=Mock(return_value=SimpleNamespace(returncode=0,stdout='{}'))
    def act(self,key):
        return w.scoped_action(self.root,'story','a','A',key,self.info,self.tool,lambda e:None)
    def test_stations(self):
        for k,v in dict(prep1='intake',open='body',portrait='face',headshot='face',face_uv='face',
                        hair_mesh='hair',hair_uv='hair',patterns='garment',uv_map='material',
                        render='review',approve='delivery').items():
            self.assertEqual(w.station_for(k),v)
    def test_no_other_job(self):
        self.info['job']=None
        self.assertEqual(self.act('portrait')['status'],'NO_JOB')
        self.tool.assert_not_called()
    def test_portrait_scope_and_readback(self):
        with patch.object(w,'studio_scan',return_value=self.info):
            self.assertEqual(self.act('portrait')['status'],'EVIDENCE_MISSING')
        self.assertEqual(self.tool.call_args.args[-1],'story_a')
        self.assertEqual(self.tool.call_args.args[0],'tools/gen_faces.py')
    def test_preserve_portrait(self):
        self.info['stations']['face']['steps'][0]['state']='done'
        self.assertEqual(self.act('portrait')['status'],'ALREADY_PRESENT')
        self.assertEqual(self.tool.call_count,1)
    def test_no_build_over_live_actor(self):
        self.assertEqual(self.act('build')['status'],'EXISTING_SCENE')
        self.assertEqual(self.tool.call_count,1)
    def test_new_build_targets_one_job(self):
        self.info['live']['names']=[]
        with patch.object(w,'native_snapshot',return_value={'names':['A']}),patch.object(w,'studio_scan',return_value=self.info):
            self.assertEqual(self.act('build')['status'],'REVIEW')
        self.assertEqual(self.tool.call_args.args[-2:],('--build-only','story_a'))
    def test_no_uv_overwrite(self):
        d=self.root/'runs/story/actor_evidence/a/face_uv_01'
        d.mkdir(parents=True)
        (d/'face_source.png').write_bytes(b'old')
        self.assertEqual(self.act('face_uv')['status'],'SOURCE_CONFLICT')
        self.tool.assert_not_called()
    def test_uv_uses_native_id(self):
        next_info=dict(self.info,face_uv=dict(status='needs_scalp_design'))
        with patch.object(w,'native_snapshot',return_value={'source':True}) as snap,patch.object(w,'studio_scan',return_value=next_info):
            self.assertEqual(self.act('face_uv')['status'],'needs_scalp_design')
            self.assertIn('id=1',snap.call_args.args)
    def test_hair_reads_catalog(self):
        self.info['live']['hair']=[{'name':'Black_Hair'}]
        self.act('hair')
        self.assertEqual(self.tool.call_args.args[:2],('tools/search_hair_catalog.py','Black Hair'))
    def test_unmapped_is_not_clothing(self):
        self.assertIsNone(w.station_for('future_step'))
    def test_uv_refuses_duplicate_generation(self):
        d=self.root/'runs/story/actor_evidence/a/face_uv_01'
        (d/'recipe_round_01').mkdir(parents=True)
        (d/'source_receipt.json').write_text(json.dumps(dict(name='A',object_id='1')))
        args=['-X','utf8',str(self.root/'tools/edit_uv_via_tidmunz.py'),'--out',str(d/'recipe_round_02')]
        self.info['face_uv']=dict(status='ready_to_invoke',validation_arguments=args+['--dry-run'],arguments=args)
        self.assertEqual(self.act('uv_candidate')['status'],'RECONCILE_UV')
        self.assertEqual(self.tool.call_count,1)
        self.assertIn('--dry-run',self.tool.call_args.args)
    def test_wrong_actor_id_uv(self):
        d=self.root/'runs/story/actor_evidence/a/face_uv_01'
        d.mkdir(parents=True)
        (d/'source_receipt.json').write_text(json.dumps(dict(name='A',object_id='999')))
        self.info['face_uv']=dict(status='ready_to_invoke')
        self.assertEqual(self.act('face_uv')['status'],'SOURCE_CONFLICT')
        self.tool.assert_not_called()
