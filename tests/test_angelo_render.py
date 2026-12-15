import queue
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from scripts import angelo_render as ar, colab_l4, paths


class RenderTest(unittest.TestCase):
    def test_render(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'example.blend'
            source.touch()
            old = root/'example - Angelo.mp4'
            old.write_bytes(b'original')
            commands = []
            class Process:
                def __init__(self, args, **kw):
                    commands.append(args)
                    self.stdout = ['HUBMETA [2,30,true]', 'HUBFRAME 1', 'HUBFRAME 2'] if args[0]!= 'ffmpeg' else []
                    if self.stdout:
                        self.stdout.insert(0,'HUBQA {"status":"warn","flagged_ranges":1}')
                        (Path(args[args.index('--')+1])/'Anatomy report.json').write_text('{"status":"warn"}')
                    else:
                        Path(args[-1]).write_bytes(b'video')
                def __enter__(self):return self
                def __exit__(self,*args):pass
                def wait(self):return 0
                def poll(self):return 0
            with patch.dict(ar.os.environ,ANGELO_EXE=str(source)), patch.object(paths,'ffmpeg',return_value='ffmpeg'), patch.object(colab_l4,'downloads_directory',return_value=root), patch.object(ar.subprocess,'Popen',Process):
                q = queue.Queue()
                output = ar.run(source,q,threading.Event())
            self.assertEqual(old.read_bytes(),b'original')
            self.assertEqual(output.read_bytes(),b'video')
            self.assertIn('--disable-autoexec',commands[0])
            self.assertAlmostEqual(float(commands[1][commands[1].index('-t')+1]),2/30)
            self.assertEqual(len(list(root.iterdir())),4)
            self.assertEqual(output.with_suffix('.anatomy.json').read_text(),'{"status":"warn"}')
            self.assertIn(('anatomy',{'status':'warn','flagged_ranges':1}),list(q.queue))
            self.assertEqual([item[1] for item in q.queue if item[0]=='frame'],[0,1,2])

class AIControlTest(unittest.TestCase):
    def test_resolve_bind_and_change(self):
        from scripts import angelo_render as ar
        with TemporaryDirectory() as d, patch.dict(ar.os.environ,LOCALAPPDATA=d):
            root=Path(d)
            folder=root/'deliverables'/'demo'/'ท่อน4_สตอรี่บอร์ด'
            folder.mkdir(parents=True)
            a=folder/'a.blend'
            a.touch()
            (folder/'b.blend').touch()
            self.assertEqual(ar.control(root,'demo',4)['state'],'needs_source')
            ar.control(root,'demo',4,'bind',str(a))
            self.assertEqual(ar.control(root,'demo',4)['source'],str(a.resolve()))
            with self.assertRaises(ValueError):
                ar.control(root,'demo',4,'start')
            ar.os.utime(a,(100,100))
            with self.assertRaises(ValueError):
                ar.control(root,'demo',4)
            self.assertEqual(ar.control(root,'demo',4,'cancel',job_id='wrong')['state'],'not_found')

    def test_warm_binding_is_reusable(self):
        with TemporaryDirectory() as d, patch.dict(ar.os.environ,LOCALAPPDATA=d):
            root=Path(d)
            source=root/'corrected.blend'
            source.touch()
            ar.control(root,'demo',3,'bind',str(source),preset='ashram_warm')
            self.assertEqual(ar.control(root,'demo',3)['preset'],'ashram_warm')
            self.assertEqual(ar.saved_preset(source),'ashram_warm')
            self.assertEqual(ar.saved_preset(root/'other.blend'),'eevee_v4')
            with self.assertRaises(ValueError):
                ar.control(root,'demo',3,'bind',str(source),preset='invalid')
