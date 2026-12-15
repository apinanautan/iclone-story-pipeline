import hashlib,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock
from scripts import colab_l4 as m
ROW="[test-l4] endpoint | Hardware: L4 | Shape: Standard | Variant: GPU"
def success(text):return {"ok":True,"text":text}
class ColabTests(unittest.TestCase):
    def test_download_redirect_and_conflicts(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/"incoming";src.write_bytes(b"video")
            digest=hashlib.sha256(b"video").hexdigest()
            for user in ("team A","ผู้ใช้ ข"):
                dest=root/user/"redirected";dest.mkdir(parents=True)
                old=dest/"4.mp4";old.write_bytes(b"old")
                with patch.object(m,"downloads_directory",return_value=dest):
                    for _ in range(2):
                        self.assertEqual(m.save_download(src,"4.mp4",digest),dest/"4 (1).mp4")
                    self.assertEqual(old.read_bytes(),b"old")
                    with self.assertRaises(ValueError):m.save_download(src,"bad.mp4","0"*64)
                    with self.assertRaises(ValueError):m.save_download(src,"../bad.mp4",digest)
                    self.assertEqual(len(list(dest.iterdir())),2)
    def test_explicit_connect_clears_only_stale_proven_idle_lock(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);prog=p/"progress";prog.mkdir()
            lock=prog/"colab_l4.allocation.lock"
            lock.write_text(json.dumps(dict(session=m.NAME,at=100)),encoding="utf8")
            idle=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),
                  success("Current balance: 79.54 compute units\nUsage rate: 0.0/hr\nActive assignments: 0")]
            runner=Mock(side_effect=idle*2)
            self.assertTrue(m.connect_account(p,runner,now=500)["lock_reconciled"])
            self.assertFalse(lock.exists())
            self.assertEqual([c.args[0][0] for c in runner.call_args_list],["version","sessions","usage"]*2)

    def test_explicit_connect_preserves_lock_when_session_or_assignment_exists(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);prog=p/"progress";prog.mkdir()
            lock=prog/"colab_l4.allocation.lock"
            lock.write_text(json.dumps(dict(session=m.NAME,at=100)),encoding="utf8")
            active=[success("Version: 0.8.1"),success(ROW),
                    success("Current balance: 79.54 compute units\nUsage rate: 2.0/hr\nActive assignments: 1")]
            runner=Mock(side_effect=active)
            self.assertEqual(m.connect_account(p,runner,now=500)["status"],"l4_listed")
            self.assertTrue(lock.exists())

    def test_parse_no_fallback_or_unknown_inventory(self):
        self.assertEqual(m.parse_sessions("[colab] No active sessions found on server."),[])
        self.assertEqual(m.parse_sessions(ROW)[0]["gpu"],"L4")
        self.assertEqual(m.parse_sessions(ROW.replace("L4","T4"))[0]["gpu"],"T4")
        self.assertIsNone(m.parse_sessions(ROW.replace("test-l4","?"))[0]["name"])
        with self.assertRaises(ValueError):m.parse_sessions("unrecognized")
    def test_actual_usage_format(self):
        self.assertEqual(m.usage_info("Current balance: 84.67 compute units\nUsage rate: 2.00/hr\nActive assignments: 1"),
                         {"compute_units":84.67,"usage_rate_hourly":2.0,"active_assignments":1})
        self.assertEqual(m.usage_info("Balance: 100"),{})
    def test_usage_detects_active_assignment_even_when_list_empty(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);review=self.review(root)
            runner=Mock(side_effect=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),
                success("Current balance: 84.67 compute units\nUsage rate: 2.00/hr\nActive assignments: 1")])
            self.assertEqual(m.request_l4(root,review,True,runner)["error"],"active_assignment_or_usage_detected")
            self.assertEqual(runner.call_count,3)
    def test_keyring_locked_is_not_timeout_or_empty_inventory(self):
        import subprocess
        from unittest.mock import patch
        warning=b"Warning: Keyring 'Default' is locked; waiting on unlock prompt for 30s"
        for response in (subprocess.CompletedProcess([],124,b"",warning),subprocess.TimeoutExpired([],16,stderr=warning)):
            kwargs={"side_effect":response} if isinstance(response,Exception) else {"return_value":response}
            with patch.object(m,"invoke_prompt_aware",**kwargs):
                out=m.invoke(["sessions"])
            self.assertEqual(out["error"],"keyring_locked")
            self.assertEqual(out["text"],"")
            runner=Mock(side_effect=[success("Version: 0.8.1"),out])
            result=m.inspect_account(runner)
            self.assertEqual(result["error"],"keyring_locked")
            self.assertIsNone(result["sessions"])
            self.assertEqual(runner.call_count,2)
    def test_local_ubuntu_lifetime_uses_one_local_pipe_and_closes(self):
        from unittest.mock import patch
        child=Mock();child.poll.return_value=None
        session=m.LocalUbuntuSession()
        with patch.object(m.subprocess,"Popen",return_value=child) as launch:
            session.start();session.start()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0],["wsl.exe","-d",m.DISTRO,"--exec","/bin/cat"])
            session.close();session.close()
        child.stdin.close.assert_called_once_with()
        child.wait.assert_called_once_with(timeout=2)
        self.assertIsNone(session.process)
    def test_connect_without_session_checks_account_not_allocation(self):
        panel=object.__new__(m.Panel)
        panel.future=None
        panel.choice=Mock();panel.choice.get.return_value=""
        panel.sessions=Mock();panel.sessions.cget.return_value=()
        panel.start=Mock();panel.root=Path("workspace")
        panel.verify()
        panel.start.assert_called_once_with("connect_account",m.connect_account,panel.root)
        panel.future=object();panel.start.reset_mock()
        panel.verify();panel.start.assert_not_called()
    def test_connect_routes_after_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            for result,route in (
                ({"status":"no_session","sessions":[],"compute_units":84.67,"active_assignments":0,"usage_rate_hourly":0},"ask"),
                ({"status":"l4_listed","sessions":[{"name":"test-l4","gpu":"L4","variant":"GPU"}]},"verify"),
                ({"status":"blocked","sessions":None},"stop"),
            ):
                panel=object.__new__(m.Panel)
                panel.root=Path(td);panel.uncertain=False;panel.pending="connect_account"
                panel.future=Mock();panel.future.done.return_value=True;panel.future.result.return_value=result
                panel.sessions=Mock();panel.choice=Mock();panel.allocate=Mock();panel.start=Mock()
                panel.write=Mock();panel.buttons=Mock()
                panel.poll()
                panel.allocate.assert_not_called()
                if route=="verify":panel.start.assert_called_once_with("verify_l4",m.verify_l4,"test-l4")
                else:panel.start.assert_not_called()
    def test_timeout_is_not_empty_account(self):
        r=Mock(side_effect=[success("Version: 0.8.1"),{"ok":False,"error":"timeout","text":""}])
        out=m.inspect_account(r);self.assertIsNone(out["sessions"]);self.assertEqual(out["status"],"blocked");self.assertEqual(r.call_count,2)
    def test_verify_wrong_or_busy_never_executes(self):
        for line in (ROW.replace("L4","T4")+" | Status: IDLE",ROW+" | Status: BUSY (job)"):
            r=Mock(return_value=success(line));self.assertFalse(m.verify_l4("test-l4",r)["gpu_verified"]);self.assertEqual(r.call_count,1)
    def test_actual_device_not_label(self):
        for text,ok in (("AIICLONE_GPU=NVIDIA L4,23034,22000",True),("AIICLONE_GPU=NVIDIA T4,15360,15000",False),
                        ("AIICLONE_GPU=NVIDIA L4,23034,22000\nAIICLONE_GPU=NVIDIA T4,15360,14000",False)):
            r=Mock(side_effect=[success(ROW+" | Status: IDLE"),success(text)])
            self.assertEqual(m.verify_l4("test-l4",r)["gpu_verified"],ok)
            self.assertEqual(r.call_args.args[0],["exec","-s","test-l4","--timeout","12"])
    def review(self,root):
        (root/"parts").mkdir();(root/"progress").mkdir()
        (root/"parts/Film_7.json").write_text(json.dumps({"story":"Film","part":7,"shots":[{"id":"C01"}]}))
        files={}
        for k,name in {"guide":m.GUIDE+".txt","queue":m.QUEUE+".txt","image":"ref.png","prompt":"prompt.txt","workflow":"MiniMax.json"}.items():
            p=root/name;p.write_bytes(b"fixture, not production");files[k]={"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
        return {"story":"Film","part":7,"shot":"C01","checked_at":time.time(),"queue_idle":True,"files":files}
    def test_no_review_or_consent_no_cli(self):
        r=Mock()
        self.assertEqual(m.request_l4(".",None,True,r)["status"],"blocked")
        self.assertEqual(m.request_l4(".",None,False,r)["status"],"blocked");r.assert_not_called()
    def test_single_l4_request_and_no_retry_on_timeout(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);review=self.review(root)
            r=Mock(side_effect=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),success("Current balance: 84.67 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"),{"ok":False,"error":"timeout","text":""}])
            out=m.request_l4(root,review,True,r);self.assertEqual(out["status"],"unresolved")
            self.assertEqual(r.call_args.args[0],["new","-s",m.NAME,"--gpu","L4"]);self.assertEqual(r.call_count,4)
            self.assertTrue((root/"progress/colab_l4.allocation.lock").is_file())
            retry=Mock();self.assertEqual(m.request_l4(root,review,True,retry)["error"],"allocation_locked_or_unreconciled");retry.assert_not_called()
    def test_existing_other_session_or_unknown_balance_blocks_allocation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);review=self.review(root)
            for inv,usage in ((ROW.replace("L4","T4"),"Current balance: 50.00 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"),("[colab] No active sessions found on server.","unrecognized")):
                r=Mock(side_effect=[success("Version: 0.8.1"),success(inv),success(usage)])
                self.assertEqual(m.request_l4(root,review,True,r)["status"],"blocked")
                self.assertFalse(any(x.args[0][0]=="new" for x in r.call_args_list))
            Path(review["files"]["queue"]["path"]).write_bytes(b"changed")
            r=Mock();self.assertEqual(m.request_l4(root,review,True,r)["status"],"blocked");r.assert_not_called()
    def test_log_has_only_safe_summary(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"progress").mkdir()
            m.observed(root,"inspect_account",lambda:{"status":"blocked","error":"timeout","text":"PRIVATE_RAW_OUTPUT"})
            text=(root/"progress/now_log.txt").read_text(encoding="utf-8")
            self.assertIn("colab_cli",text);self.assertNotIn("PRIVATE_RAW_OUTPUT",text)
    def test_verified_new_only_after_actual_l4_and_removes_lock(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);review=self.review(root)
            actual=ROW.replace("test-l4",m.NAME)
            r=Mock(side_effect=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),success("Current balance: 84.67 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"),success("Session READY"),success("Version: 0.8.1"),success(actual),success(actual+" | Status: IDLE"),success("AIICLONE_GPU=NVIDIA L4,23034,21000")])
            result=m.request_l4(root,review,True,r)
            self.assertTrue(result["gpu_verified"]);self.assertFalse(result["generation_ready"])
            self.assertEqual(sum(x.args[0][0]=="new" for x in r.call_args_list),1)
            self.assertFalse((root/"progress/colab_l4.allocation.lock").exists())
    def test_allocation_wrong_device_stays_locked(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);review=self.review(root)
            actual=ROW.replace("test-l4",m.NAME).replace("L4","T4")
            r=Mock(side_effect=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),success("Current balance: 84.67 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"),success("Session READY"),success("Version: 0.8.1"),success(actual)])
            result=m.request_l4(root,review,True,r)
            self.assertFalse(result["gpu_verified"]);self.assertTrue((root/"progress/colab_l4.allocation.lock").exists())
            self.assertFalse(any(x.args[0][0] in ("stop","exec") for x in r.call_args_list))
    def test_allocation_only_no_shot_no_generation_and_no_retry(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"progress").mkdir()
            r=Mock()
            self.assertEqual(m.request_idle_l4(root,False,r)["error"],"owner_confirmation_required")
            r.assert_not_called()
            r=Mock(side_effect=[success("Version: 0.8.1"),success("[colab] No active sessions found on server."),success("Current balance: 84.67 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"),{"ok":False,"error":"timeout","text":""}])
            out=m.request_idle_l4(root,True,r)
            self.assertEqual(out["scope"],{"mode":"allocation_only"})
            self.assertFalse(out["generation_ready"])
            self.assertEqual(r.call_args.args[0],["new","-s",m.NAME,"--gpu","L4"])
            self.assertEqual(r.call_count,4)
            again=Mock()
            self.assertEqual(m.request_idle_l4(root,True,again)["error"],"allocation_locked_or_unreconciled")
            again.assert_not_called()
    def test_release_only_exact_idle_with_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"progress").mkdir()
            r=Mock()
            self.assertEqual(m.release_idle_l4(root,False,r)["error"],"owner_confirmation_required")
            r.assert_not_called()
            owned=ROW.replace("test-l4",m.NAME)
            for row in (owned+" | Status: BUSY (job)",ROW+" | Status: IDLE",owned.replace("L4","T4")+" | Status: IDLE"):
                r=Mock(return_value=success(row))
                self.assertEqual(m.release_idle_l4(root,True,r)["status"],"blocked")
                self.assertEqual(r.call_count,1)
            r=Mock(side_effect=[success(owned+" | Status: IDLE"),success("Session terminated."),success("Version: 0.8.1"),success("[colab] No active sessions found on server.")])
            self.assertEqual(m.release_idle_l4(root,True,r)["status"],"l4_released")
            self.assertEqual(r.call_args_list[1].args[0],["stop","-s",m.NAME])
            self.assertFalse((root/"progress/colab_l4.allocation.lock").exists())

class AutoRentTests(unittest.TestCase):
    empty="[colab] No active sessions found on server."
    good="Current balance: 75.36 compute units\nUsage rate: 0.00/hr\nActive assignments: 0"
    active="Current balance: 75.36 compute units\nUsage rate: 2.00/hr\nActive assignments: 1"
    version="Version: 0.8.1"
    exact=ROW.replace("test-l4",m.NAME)
    wrong=exact.replace("Hardware: L4","Hardware: T4")
    timeout={"ok":False,"error":"timeout","text":""}
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);(self.root/"progress").mkdir()
        self.lock=self.root/"progress/colab_l4.allocation.lock"
    def run_auto(self,steps):
        runner=Mock(side_effect=[row if isinstance(row,dict) else success(row) for row in steps])
        result=m.auto_l4(self.root,True,runner,pause=lambda _:None)
        return result,[x.args[0] for x in runner.call_args_list]
    def test_no_consent_no_reads_and_no_charge(self):
        r=Mock();self.assertEqual(m.auto_l4(self.root,False,r)["error"],"owner_confirmation_required");r.assert_not_called()
    def test_reuse_existing_verified_l4(self):
        result,calls=self.run_auto([self.version,ROW,self.active,ROW+" | Status: IDLE","AIICLONE_GPU=NVIDIA L4,23034,22000"])
        self.assertTrue(result["reused_session"]);self.assertTrue(result["gpu_verified"])
        self.assertFalse(any(x[0] in ("new","stop") for x in calls));self.assertFalse(self.lock.exists())
    def test_never_stop_preexisting_t4(self):
        result,calls=self.run_auto([self.version,self.wrong,self.active])
        self.assertFalse(any(x[0] in ("new","stop") for x in calls));self.assertFalse(self.lock.exists())
    def test_wrong_idle_return_and_replace_exactly_once(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,"ready",self.version,self.wrong,
            self.wrong+" | Status: IDLE","stopped",self.version,self.empty,self.good,
            "ready",self.version,self.exact,self.exact+" | Status: IDLE","AIICLONE_GPU=NVIDIA L4,23034,22000"])
        self.assertTrue(result["gpu_verified"]);self.assertFalse(result["generation_ready"])
        self.assertEqual(result["wrong_gpus_returned"],["T4"])
        self.assertEqual([c for c in calls if c[0] in ("new","stop")],[["new","-s",m.NAME,"--gpu","L4"],["stop","-s",m.NAME],["new","-s",m.NAME,"--gpu","L4"]])
        self.assertFalse(self.lock.exists())
    def test_gui_stops_after_one_wrong_replacement(self):
        event=Mock();event.is_set.return_value=False
        idle=[self.version,self.empty,self.good]
        seq=["ready",self.version,self.wrong,self.wrong+" | Status: IDLE","stopped",*idle,*idle]
        runner=Mock(side_effect=[success(x) for x in [*idle,*seq,*seq,"ready",self.version,self.exact,self.exact+" | Status: IDLE","AIICLONE_GPU=NVIDIA L4,23034,22000"]])
        result=m.request_l4(self.root,None,True,runner,allocation_only=True,automatic=True,retry_event=event)
        self.assertEqual(result["error"],"wrong_gpu_returned_retry_limit")
        self.assertEqual(result["allocations_sent"],2)
        self.assertEqual(result["wrong_gpus_returned"],["T4","T4"])
        self.assertEqual(event.wait.call_count,1)
    def test_gui_cancel_when_no_capacity(self):
        event=Mock();event.is_set.side_effect=[False,True,True]
        idle=list(map(success,[self.version,self.empty,self.good]))
        runner=Mock(side_effect=[*idle,{"ok":False,"error":"no_capacity"},*idle])
        result=m.request_l4(self.root,None,True,runner,allocation_only=True,automatic=True,retry_event=event)
        self.assertEqual(result["error"],"retry_cancelled")
        self.assertFalse(self.lock.exists())
    def test_second_wrong_return_no_third_request(self):
        seq=["ready",self.version,self.wrong,self.wrong+" | Status: IDLE","stopped",self.version,self.empty,self.good]
        result,calls=self.run_auto([self.version,self.empty,self.good,*seq,*seq])
        self.assertEqual(result["error"],"wrong_gpu_returned_retry_limit")
        self.assertEqual(sum(c[0]=="new" for c in calls),2);self.assertEqual(sum(c[0]=="stop" for c in calls),2)
        self.assertFalse(self.lock.exists())
    def test_busy_wrong_gpu_no_stop_or_retry(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,"ready",self.version,self.wrong,self.wrong+" | Status: BUSY (job)"])
        self.assertEqual(result["error"],"wrong_gpu_not_verified_idle")
        self.assertEqual(sum(c[0]=="new" for c in calls),1);self.assertFalse(any(c[0]=="stop" for c in calls));self.assertTrue(self.lock.exists())
    def test_failed_return_no_retry(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,"ready",self.version,self.wrong,self.wrong+" | Status: IDLE",self.timeout])
        self.assertEqual(result["error"],"wrong_gpu_return_unconfirmed")
        self.assertEqual(sum(c[0]=="new" for c in calls),1);self.assertTrue(self.lock.exists())
    def test_credits_still_running_after_return_no_retry(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,"ready",self.version,self.wrong,self.wrong+" | Status: IDLE","stopped",self.version,self.empty,self.active])
        self.assertEqual(result["error"],"wrong_gpu_returned_account_not_idle")
        self.assertEqual(sum(c[0]=="new" for c in calls),1)
    def test_timeout_reads_bounded_only_and_does_not_reallocate(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,self.timeout,*([self.version,self.empty]*3)])
        self.assertEqual(result["error"],"timeout");self.assertEqual(sum(c[0]=="new" for c in calls),1)
        self.assertEqual(sum(c[0]=="sessions" for c in calls),4);self.assertTrue(self.lock.exists())
    def test_late_real_l4_reused_without_duplicate(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,self.timeout,self.version,self.empty,
            self.version,self.exact,self.exact+" | Status: IDLE","AIICLONE_GPU=NVIDIA L4,23034,22000"])
        self.assertTrue(result["gpu_verified"]);self.assertEqual(sum(c[0]=="new" for c in calls),1);self.assertFalse(self.lock.exists())
    def test_timeout_wrong_gpu_not_proven_owned_no_stop(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,self.timeout,self.version,self.wrong])
        self.assertEqual(result["error"],"wrong_gpu_ownership_unconfirmed")
        self.assertFalse(any(c[0]=="stop" for c in calls));self.assertTrue(self.lock.exists())
    def test_l4_inventory_label_but_actual_gpu_not_l4_no_stop(self):
        result,calls=self.run_auto([self.version,self.empty,self.good,"ready",self.version,self.exact,
            self.exact+" | Status: IDLE","AIICLONE_GPU=NVIDIA T4,15000,14000"])
        self.assertFalse(result["gpu_verified"]);self.assertFalse(any(c[0]=="stop" for c in calls));self.assertTrue(self.lock.exists())
    def test_pending_lock_never_runs_cli(self):
        self.lock.write_text("pending")
        r=Mock()
        self.assertEqual(m.auto_l4(self.root,True,r)["error"],"allocation_locked_or_unreconciled");r.assert_not_called()
    def test_gui_click_asks_once_and_starts_only_on_yes(self):
        from unittest.mock import patch
        panel=object.__new__(m.Panel);panel.future=None;panel.uncertain=False
        panel.owner=Mock();panel.root=self.root;panel.start=Mock();panel.retry_cancel=Mock()
        with patch("tkinter.messagebox.askyesno",return_value=False) as ask:
            panel.allocate();ask.assert_called_once();panel.start.assert_not_called()
        with patch("tkinter.messagebox.askyesno",return_value=True) as ask:
            panel.allocate();ask.assert_called_once();panel.start.assert_called_once_with("request_l4",panel.allocate_with_progress,self.root,True)



class RenderProgressTests(unittest.TestCase):
    def queue(self,pid="job-054",pending=False,active=True):
        return {"queue_running":[[0,pid,{"92":{"class_type":"SaveVideo","inputs":{
            "filename_prefix":"RabbitMoon/R054_MiniMax_Native1080_Test"}}}]] if active else [],
                "queue_pending":[[1,"later-job"]] if pending else []}
    def test_clip_name_and_renderer_step_percent(self):
        q=self.queue()
        sample=m.render_sample(q,q,"\x1b[32m[INFO]\x1b[0m got prompt\r[INFO] Requested to load MiniMaxH3\r 25%|██▌ | 1/4 [03:19<09:59, 199.74s/it]\r")
        self.assertEqual(sample["clip"],"R054_MiniMax_Native1080_Test")
        self.assertEqual(sample["progress"],{"percent":25,"value":1,"max":4})
        self.assertEqual(sample["phase_elapsed_seconds"],199)
        self.assertIn("03:19",m.render_clock_display(sample))
        label,pct=m.render_display(sample)
        self.assertIn("25% (1/4) ของขั้นนี้",label);self.assertEqual(pct,25)
    def test_named_relay_decode_uses_reported_frames(self):
        q=self.queue()
        sample=m.render_sample(q,q,"got prompt\r 100%|████| 1/1 [00:13]\rRelayVSR Flash decode:  58%|██| 18/31 [00:12]\r")
        self.assertEqual(sample["phase"],"relay_decode")
        self.assertEqual(m.render_display(sample)[1],58)
    def test_previous_job_counter_not_reused(self):
        q=self.queue()
        old="got prompt\r100%|██| 4/4 [01:00]\r[INFO] Prompt executed in 64.94 seconds\r"
        for before,after,log in ((q,q,old),(self.queue("different"),q,old+"got prompt\r25%|██| 1/4 [00:15]"),
                                 (q,self.queue(pending=True),"got prompt\r25%|██| 1/4 [00:15]")):
            self.assertIsNone(m.render_display(m.render_sample(before,after,log))[1])
    def test_decode_without_counter_and_invalid_counter(self):
        q=self.queue()
        sample=m.render_sample(q,q,"got prompt\r 100%|██| 4/4 [02:12]\r[INFO] Requested to load MiniMaxH3VideoVAE")
        self.assertEqual(sample["phase"],"video_decode")
        self.assertIsNone(m.render_display(sample)[1])
        self.assertNotIn("phase_elapsed_seconds",sample)
        sample=m.render_sample(q,q,"got prompt\r 65%|██| 1/4 [00:12]\r")
        self.assertIsNone(m.render_display(sample)[1])
    def test_idle_and_failed_cli_do_not_report_zero(self):
        q=self.queue(active=False)
        self.assertEqual(m.render_display(m.render_sample(q,q,""))[1],None)
        runner=Mock(return_value={"ok":False,"error":"timeout","text":"private output"})
        self.assertEqual(m.inspect_render(runner),{"status":"unavailable","error":"timeout"})
        self.assertEqual(runner.call_args.args[0],["exec","-s",m.NAME,"--timeout","12"])
        self.assertIn("http://127.0.0.1:8188",runner.call_args.kwargs["stdin"])
        self.assertIn('get("/queue")',runner.call_args.kwargs["stdin"])
    def test_split_sampler_reports_video_checkpoint_name(self):
        graph={"1001":{"class_type":"RabbitVideoLatentCheckpoint","inputs":{"filename_prefix":"RabbitSplit/R042_V2"}},
               "131":{"class_type":"MiniMaxH3ImageToVideo","inputs":{}}}
        q={"queue_running":[[0,"verified-id",graph]],"queue_pending":[]}
        state=m.render_sample(q,q,"got prompt\n50%|bar| 2/4 [06:14<06:14, 187.35s/it]")
        self.assertEqual("R042_V2",state["clip"])
        self.assertEqual(50,state["progress"]["percent"])

    def test_live_banner_and_polling_survive_tab_switch_for_known_job(self):
        import time
        p=object.__new__(m.Panel)
        p.notebook=Mock();p.frame="colab";p.notebook.select.return_value="other"
        p.render_future=None;p.render_next=0;p.future=None;p.credit_future=None;p.render_auth_paused=False
        p.owner=Mock()
        job={"status":"running","l4_verified":True,"clip":"R042","phase":"sampling",
             "progress":{"percent":75,"value":3,"max":4},"phase_elapsed_seconds":561}
        p.render_snapshot={**job,"observed_at":time.time()}
        p.poll_render();p.owner.pool.submit.assert_called_once_with(m.inspect_render)
        self.assertIn("75% (3/4)",m.render_header_text(job,p.render_snapshot))
        self.assertIn("09:21",m.render_header_text(job,p.render_snapshot))
        self.assertIn("ไม่ใช่สถานะสด",m.render_header_text({"status":"unavailable"},p.render_snapshot))
        self.assertEqual("",m.render_header_text({"status":"idle","l4_verified":True},p.render_snapshot))
        self.assertFalse(m.continue_render_watch(p.render_snapshot,time.time()+181))

    def test_whole_job_clock_rejects_queue_creation_time_and_wrong_id(self):
        base={"id":"job-054","status":"in_progress","create_time":2000}
        self.assertIsNone(m.render_job_seconds(base,"job-054",240000))
        known={**base,"execution_start_time":4000}
        self.assertEqual(m.render_job_seconds(known,"job-054",244999),240)
        self.assertIsNone(m.render_job_seconds(known,"other-job",244999))
        self.assertIsNone(m.render_job_seconds(known,"job-054",3000))
    def test_completed_job_duration_uses_matching_start_and_success_only(self):
        q=self.queue()
        graph=q["queue_running"][0][2]
        messages=[["execution_start",{"prompt_id":"other","timestamp":1200}],
                  ["execution_start",{"prompt_id":"job-054","timestamp":2000}],
                  ["execution_success",{"prompt_id":"job-054","timestamp":392855}]]
        row={"prompt":[0,"job-054",graph],"status":{"status_str":"success","completed":True,"messages":messages}}
        result=m.render_last_completion({"job-054":row})
        self.assertEqual(result["seconds"],390)
        self.assertIn("06:30",m.render_clock_display({"status":"idle","last_completed":result}))
        self.assertIsNone(m.render_last_completion({"other":row}))
        row["status"]["messages"]=messages[:1]+messages[2:]
        self.assertIsNone(m.render_last_completion({"job-054":row}))
    def test_connect_monitor_does_not_submit_on_hidden_tab_without_known_job(self):
        p=object.__new__(m.Panel)
        p.notebook=Mock();p.frame="colab";p.render_future=None;p.render_next=0;p.future=None;p.credit_future=None;p.render_auth_paused=False
        p.owner=Mock()
        p.notebook.select.return_value="other"
        p.poll_render();p.owner.pool.submit.assert_not_called()
        p.notebook.select.return_value="colab"
        p.poll_render();p.owner.pool.submit.assert_called_once_with(m.inspect_render)



class HourlyCreditsTests(unittest.TestCase):
    anchor=200000
    good="Current balance: 71.05 compute units\nUsage rate: 2.73/hr\nActive assignments: 1"
    active=ROW.replace("test-l4",m.NAME).replace("endpoint","gpu-l4-safe-test")
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);(self.root/"progress").mkdir()
    def emit(self,act,summary,at):
        row={"source":"colab_cli","event":"workspace_tool_finished","at":at,"parameters":{"action":act},"summary":summary}
        with (self.root/"progress/now_log.txt").open("a",encoding="utf-8") as f:
            f.write("@workspace "+json.dumps(row)+"\n")
    def allocate_record(self,*,known_key=None):
        s={"status":"l4_verified","session":m.NAME,"gpu_verified":True,
           "allocation_attempted":True,"verified_at":self.anchor}
        if known_key:s["assignment_key"]=known_key
        self.emit("request_l4",s,self.anchor+1)
    def read(self,ts,runner):
        from unittest.mock import patch
        with patch.object(m.time,"time",return_value=ts):
            return m.read_hourly_credits(self.root,runner)
    def test_rolls_every_hour_not_window_open_and_never_catches_up_in_a_loop(self):
        self.allocate_record(known_key=m.assignment_fingerprint(self.active))
        self.emit("inspect_balance",{"compute_units":72.0,"status":"balance_read"},self.anchor+500)
        runner=Mock(side_effect=[success(self.active),success(self.good)]*3)
        self.assertEqual(self.read(self.anchor+3599,runner)["status"],"watch_current")
        runner.assert_not_called()
        first=self.read(self.anchor+3600,runner)
        self.assertEqual(first["status"],"watch_updated")
        self.assertEqual(first["result"]["usage_rate_hourly"],2.73)
        self.assertEqual(first["result"]["compute_units"],71.05)
        self.assertEqual(first["next_check_at"],self.anchor+7200)
        self.assertEqual(self.read(self.anchor+3601,runner)["status"],"watch_current")
        self.assertEqual(runner.call_count,2)
        self.assertEqual(self.read(self.anchor+7201,runner)["status"],"watch_updated")
        self.assertEqual(self.read(self.anchor+18001,runner)["status"],"watch_updated")
        self.assertEqual([x.args[0] for x in runner.call_args_list],[["sessions"],["usage"]]*3)
    def test_two_windows_share_guard_and_receipt(self):
        self.allocate_record()
        runner=Mock(side_effect=[success(self.active),success(self.good)])
        with m.credit_refresh_guard(self.root) as got:
            self.assertTrue(got)
            self.assertEqual(self.read(self.anchor+3600,runner)["status"],"watch_elsewhere")
            runner.assert_not_called()
        self.assertEqual(self.read(self.anchor+3600,runner)["status"],"watch_updated")
        self.assertEqual(self.read(self.anchor+3600,runner)["status"],"watch_current")
        self.assertEqual(runner.call_count,2)
    def test_unknown_release_and_changed_assignment_do_not_query_usage(self):
        runner=Mock()
        self.assertEqual(self.read(self.anchor+3600,runner)["status"],"watch_no_verified_anchor")
        runner.assert_not_called()
        self.allocate_record(known_key=m.assignment_fingerprint(self.active))
        changed=Mock(return_value=success(self.active.replace("safe-test","changed-test")))
        result=self.read(self.anchor+3600,changed)
        self.assertEqual(result["result"]["error"],"assignment_changed")
        self.assertEqual(changed.call_count,1)
        self.assertEqual(self.read(self.anchor+7200,runner)["status"],"watch_paused")
        self.emit("release_l4",{"status":"l4_released"},self.anchor+7201)
        self.assertEqual(self.read(self.anchor+7210,runner)["status"],"watch_no_verified_anchor")
        runner.assert_not_called()
    def test_keyring_failure_pauses_repeated_automatic_requests_until_manual_success(self):
        self.allocate_record(known_key=m.assignment_fingerprint(self.active))
        blocked=Mock(return_value={"ok":False,"error":"keyring_locked"})
        self.assertEqual(self.read(self.anchor+3600,blocked)["status"],"watch_failed")
        self.assertEqual(self.read(self.anchor+7200,blocked)["status"],"watch_paused")
        self.assertEqual(blocked.call_count,1)
        self.emit("inspect_balance",{"compute_units":70.0,"status":"balance_read"},self.anchor+7201)
        okay=Mock(side_effect=[success(self.active),success(self.good)])
        self.assertEqual(self.read(self.anchor+7202,okay)["status"],"watch_current")
        self.assertEqual(self.read(self.anchor+10800,okay)["status"],"watch_updated")
        self.assertEqual(okay.call_count,2)
    def test_scheduled_read_runs_only_on_visible_colab_page(self):
        p=object.__new__(m.Panel)
        p.credit_watch=Mock();p.credit_future=None;p.credit_next=0
        p.render_future=None;p.future=None;p.root=self.root;p.frame="cx"
        p.owner=Mock();p.notebook=Mock();p.notebook.select.return_value="other"
        p.poll_credit();p.owner.pool.submit.assert_not_called()
        p.notebook.select.return_value="cx";p.poll_credit()
        p.owner.pool.submit.assert_called_once_with(m.read_hourly_credits,self.root)



class ConnectCatalogueTests(unittest.TestCase):
    def test_drive_file_without_workflow_or_runtime_is_not_ready(self):
        tools={"id":"video","workflow":False,"weights":True,"past":False}
        self.assertEqual(m.catalogue_status(tools,[],[]),"ยังไม่พบผังงาน")
        tools["workflow"]=True
        self.assertIn("ยังไม่ยืนยัน",m.catalogue_status(tools,[],[]))
        self.assertEqual(m.catalogue_status(tools,["video"],[]),"กำลังรันบน L4 นี้")
    def test_actual_graph_not_filename_classifies_runtime(self):
        graph={"a":{"class_type":"SaveVideo","inputs":{"filename_prefix":"MiniMax_RIFE"}}}
        self.assertEqual(m.render_graph_tools(graph),[])
        graph.update(b={"class_type":"MiniMaxH3ImageToVideo"},
                     c={"class_type":"RelayVSRConditioning"},d={"class_type":"VSRDecode"})
        self.assertEqual(m.render_graph_tools(graph),["video","upscale"])
    def test_pipeline_updates_all_tools_together_without_dispatch_or_selection(self):
        p=object.__new__(m.Panel)
        p.catalogue=m.tool_catalogue(Path("."),drive=Path("nonexistent-test-drive"))
        p.tool_rows={row["id"]:(Mock(),Mock()) for row in p.catalogue}
        p.live_tools={"video"};p.recent_tools={"upscale"};p.owner=Mock()
        p.paint_tools()
        self.assertEqual(set(p.tool_rows),{"image","video","upscale","slow","motion"})
        p.tool_rows["video"][1].set.assert_called_once_with("กำลังรันบน L4 นี้")
        p.tool_rows["upscale"][1].set.assert_called_once_with("มีผลสำเร็จจาก L4 นี้")
        for _,status in p.tool_rows.values():status.set.assert_called_once()
        p.owner.pool.submit.assert_not_called()



class PinnedRenderTests(unittest.TestCase):
    active={"status":"running","l4_verified":True,"clip":"R055_MiniMax_Production_768","phase":"sampling",
            "progress":{"percent":50,"value":2,"max":4},"phase_elapsed_seconds":61,
            "last_completed":{"clip":"R054_MiniMax_Native1080_Test","seconds":928}}
    def test_snapshot_survives_window_restart_and_explicit_lost_live(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/"progress").mkdir()
            record=m.render_snapshot_merge({},self.active,2000)
            m.render_snapshot_write(root,record)
            restarted=m.render_snapshot_read(root)
        status,stale,clock,bar=m.render_presentation({"status":"unavailable"},restarted)
        self.assertEqual(record,restarted)
        self.assertIn("ไม่ทราบ",status)
        self.assertIn("R055_MiniMax_Production_768",stale)
        self.assertIn("50%",stale)
        self.assertIn("ไม่ใช่สถานะสด",stale)
        self.assertIn("01:01",clock)
        self.assertIn("15:28",clock)
        self.assertIsNone(bar)

    def test_idle_keeps_verified_completion_without_reusing_running_percentage(self):
        old=m.render_snapshot_merge({},self.active,2000)
        idle={"status":"idle","l4_verified":True}
        new=m.render_snapshot_merge(old,idle,2100)
        status,stale,clock,bar=m.render_presentation(idle,new)
        self.assertIn("ว่าง",status)
        self.assertEqual(stale,"")
        self.assertIn("R054_MiniMax_Native1080_Test",clock)
        self.assertNotIn("R055",status+clock)
        self.assertIsNone(bar)

    def test_unverified_or_older_data_cannot_overwrite_verified_timing(self):
        old=m.render_snapshot_merge({},self.active,2000)
        self.assertIs(old,m.render_snapshot_merge(old,{"status":"unavailable"},2100))
        self.assertIs(old,m.render_snapshot_merge(old,{"status":"idle"},2100))
        self.assertIs(old,m.render_snapshot_merge(old,{"status":"idle","l4_verified":True},1999))

    def test_only_fresh_progress_has_a_bar(self):
        snapshot=m.render_snapshot_merge({},self.active,2000)
        status,stale,clock,pct=m.render_presentation(self.active,snapshot)
        self.assertIn("50%",status)
        self.assertEqual(stale,"")
        self.assertEqual(pct,50)



class NativeConnectAuthTests(unittest.TestCase):
    def test_one_targeted_attempt_for_entire_explicit_connect_chain(self):
        helper=Mock(return_value=True);delay=Mock();process=Mock()
        process.poll.return_value=None
        def fake(args,**kwargs):
            if "on_keyring_prompt" in kwargs:kwargs["on_keyring_prompt"](process)
            return success("")
        runner=Mock(side_effect=fake)
        auth=m.NativeConnectAuth(runner,helper,delay)
        auth(["version"]);auth(["sessions"]);auth(["status","-s",m.NAME])
        helper.assert_called_once_with()
        delay.assert_not_called()
        self.assertNotIn("on_keyring_prompt",runner.call_args_list[0].kwargs)
        self.assertEqual([c.args[0][0] for c in runner.call_args_list],["version","sessions","status"])

    def test_already_finished_official_command_cannot_open_the_helper(self):
        helper=Mock();process=Mock();process.poll.return_value=0
        auth=m.NativeConnectAuth(Mock(),helper,Mock())
        auth.on_notice(process)
        helper.assert_not_called()
        self.assertFalse(auth.attempted)

    def test_background_render_and_cu_have_no_prompt_callback(self):
        r=Mock(return_value={"ok":False,"error":"keyring_locked"})
        m.inspect_render(r);m.inspect_balance(r)
        self.assertTrue(all("on_keyring_prompt" not in call.kwargs for call in r.call_args_list))

    def test_helper_callback_can_run_before_the_genuine_command_exits(self):
        import sys,threading
        observed=threading.Event()
        callback=Mock(side_effect=lambda p:observed.set() if p.poll() is None else None)
        note="Warning: Keyring Example is locked; waiting on unlock prompt for 30s"
        stub=f"import sys,time; print({note!r},file=sys.stderr,flush=True); time.sleep(.4); print('ready')"
        p=m.invoke_prompt_aware([sys.executable,"-c",stub],3,None,callback)
        self.assertEqual(p.returncode,0)
        self.assertTrue(observed.wait(1))
        callback.assert_called_once()
        self.assertIn(b"ready",p.stdout)

    def test_non_lock_stderr_does_not_authorize_a_native_attempt(self):
        for note in ("Keyring is unlocked","error: authentication denied","Drive needs web authorization"):
            self.assertIsNone(m.KEYRING_NOTICE.search(note))

    def test_locked_ui_only_rearms_from_newer_verified_observation(self):
        from unittest.mock import patch
        p=object.__new__(m.Panel)
        p.frame="colab";p.notebook=Mock();p.notebook.select.return_value="colab"
        p.root=Path(".");p.future=None;p.credit_future=None;p.render_future=None
        p.render_auth_paused=True;p.render_auth_pause_at=100;p.render_local_check=0
        p.owner=Mock();p.show_render=Mock()
        with patch.object(m,"render_snapshot_read",return_value={"observed_at":99}):
            p.poll_render()
        p.owner.pool.submit.assert_not_called()
        self.assertTrue(p.render_auth_paused)
        p.render_local_check=0
        with patch.object(m,"render_snapshot_read",return_value={"observed_at":101}):
            p.poll_render()
        self.assertFalse(p.render_auth_paused)
        p.owner.pool.submit.assert_called_once_with(m.inspect_render)

    def test_drive_mount_and_renderer_are_independent_in_output(self):
        q=Mock(return_value=success('AIICLONE_RENDER={"status":"unavailable","l4_verified":true,"drive_status":"not_mounted"}'))
        state=m.inspect_render(q)
        self.assertTrue(state["l4_verified"])
        self.assertEqual(m.drive_display(state["drive_status"]),"Google Drive: ยังไม่เชื่อมใน L4 นี้")
        self.assertIn("ครั้งล่าสุด",m.drive_display(None,"models_found"))
        self.assertIn("os.path.ismount",q.call_args.kwargs["stdin"])

    def test_active_comfy_listener_uses_exact_port_and_rejects_ambiguity(self):
        live = 'LISTEN 0 128 127.0.0.1:8188 0.0.0.0:* users:(("python3",pid=92946,fd=40))'
        other = 'LISTEN 0 128 127.0.0.1:18188 0.0.0.0:* users:(("other",pid=1234,fd=40))'
        assert m.render_listener_pid(live + "\n" + other) == 92946
        assert m.render_listener_pid(other) is None
        assert m.render_listener_pid(live + "\n" + live.replace("92946", "1234")) is None
        assert m.active_comfy_log("/content/colab_studio", other) is None


if __name__=="__main__":unittest.main()

class DriveConsentTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        configured = patch.object(m, "COMPANY_ACCOUNT", "studio-hub-test@example.invalid")
        configured.start()
        self.addCleanup(configured.stop)

    def test_no_implicit_company_profile(self):
        from unittest.mock import patch
        with patch.object(m, "COMPANY_ACCOUNT", ""):
            self.assertIsNone(m.company_profile(Path("unconfigured")))
    def test_only_known_repeat_flow(self):
        base='https://accounts.google.com/signin/oauth/'
        query='?client_id=947318989803-rvmefmc9rok273go8589cmo21dkvjb2q.apps.googleusercontent.com'
        url=base+'id'+query
        texts=[m.COMPANY_ACCOUNT,'คุณกำลังลงชื่อเข้าใช้ Google Drive for desktop อีกครั้ง']
        buttons=['ยกเลิก','ดำเนินการต่อ']
        self.assertEqual(m._drive_step(url,texts,buttons),'signin')
        for other in [url.replace('google.com/','google.com.invalid/'),url+'x',url.replace('https','http')]:
            self.assertFalse(m._drive_step(other,texts,buttons))
        self.assertFalse(m._drive_step(url,texts+['another@example.com'],buttons))
        texts=[m.COMPANY_ACCOUNT,'Google Drive for desktop ต้องการเข้าถึงบัญชี Google ของคุณ','Google Drive for desktop มีสิทธิ์เข้าถึงบางส่วนอยู่แล้ว']
        url=base+'v3/consent'+query
        self.assertFalse(m._drive_step(url,texts,buttons))
        buttons.append('9 บริการ')
        self.assertEqual(m._drive_step(url,texts,buttons),'existing')
        self.assertFalse(m._drive_step(url,texts,buttons,True))
        self.assertFalse(m._drive_step(url,texts,buttons+['ดำเนินการต่อ']))
        self.assertEqual(m._drive_step('https://colab.research.google.com/tun/m/authorize-for-drive-credentials-ephem',['Please close this tab / window.'],[]),'done')
    def test_follow_new_window_only(self):
        from unittest.mock import patch
        import threading
        query='?client_id=947318989803-rvmefmc9rok273go8589cmo21dkvjb2q.apps.googleusercontent.com'
        base='https://accounts.google.com/signin/oauth/'
        approval=threading.Event()
        clicks=[]
        def page(url, labels, buttons):
            w=Mock()
            doc=Mock()
            doc.iface_value.CurrentValue=url
            w.descendants.return_value=[doc]
            controls=[]
            for label in labels+buttons:
                c=Mock()
                c.window_text.return_value=label
                c.element_info.control_type='Button' if label in buttons else 'Text'
                c.iface_invoke.Invoke.side_effect=lambda:clicks.append(url)
                controls.append(c)
            doc.descendants.return_value=controls
            return {2:w,1:Mock()}
        b=['ยกเลิก','ดำเนินการต่อ']
        first=page(base+'id'+query,[m.COMPANY_ACCOUNT,'คุณกำลังลงชื่อเข้าใช้ Google Drive for desktop อีกครั้ง'],b)
        second=page(base+'v3/consent'+query,[m.COMPANY_ACCOUNT,'Google Drive for desktop ต้องการเข้าถึงบัญชี Google ของคุณ','Google Drive for desktop มีสิทธิ์เข้าถึงบางส่วนอยู่แล้ว'],b+['9 บริการ'])
        done=page('https://colab.research.google.com/tun/m/authorize-for-drive-credentials-ephem',['Please close this tab / window.'],[])
        with patch.object(m,'_chrome_windows',side_effect=[first,first,second,done]),patch.object(approval,'wait',return_value=False):
            m._follow_drive({1},approval)
        self.assertTrue(approval.is_set())
        self.assertEqual(clicks,[base+'id'+query,base+'v3/consent'+query])
        first[1].descendants.assert_not_called()
