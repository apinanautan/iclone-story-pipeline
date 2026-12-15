import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from scripts import mixamo_library as m


class TestMixamo(unittest.TestCase):
    def test_profile_or_stop(self):
        with patch.object(m.colab,"company_profile",return_value=None), patch.object(m.subprocess,"Popen") as launch:
            with self.assertRaises(RuntimeError):
                m.open_library()
            launch.assert_not_called()

    def test_account_match(self):
        with patch.object(m.colab,"COMPANY_ACCOUNT","company@example.org"):
            self.assertTrue(m.company_link("Test Company@example.org"))
            self.assertFalse(m.company_link("othercompany@example.org"))
            self.assertFalse(m.company_link("company@example.org.evil"))

    def test_scope(self):
        doc = Mock()
        for url in ("http://www.mixamo.com","https://www.mixamo.com.example.org","https://www.mixamo.com@other.invalid/"):
            doc.iface_value.CurrentValue=url
            ctrl=Mock()
            with self.assertRaises(RuntimeError):
                m.invoke(doc,ctrl,"www.mixamo.com")
            ctrl.iface_invoke.Invoke.assert_not_called()

    def test_exact_match(self):
        self.assertEqual(m.exact_card([("Walk",1),("Walk Turn",2)],"walk"),1)
        for rows in ([],[("Walk",1),("Walk",2)],[("Walking",1)]):
            with self.assertRaises(RuntimeError):
                m.exact_card(rows,"Walk")

    def test_no_title(self):
        with patch.object(m,"open_library") as launch:
            with self.assertRaises(RuntimeError):
                m.run("download","Walk")
            launch.assert_not_called()

    def test_new_binary_only(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(m.time,"sleep"):
            root=Path(folder)
            old=root/"Walk.fbx"
            old.write_bytes(b"Kaydara FBX Binary  \x00\x1a\x00"+b"X"*1500)
            before={old}
            new=root/"Walk (1).fbx"
            new.write_bytes(b"error")
            self.assertIsNone(m.new_fbx(root,before,"Walk"))
            new.write_bytes(old.read_bytes())
            self.assertEqual(m.new_fbx(root,before,"Walk"),new)
            self.assertIsNone(m.new_fbx(root,before,"Run"))
            self.assertIsNone(m.new_fbx(root,set(),"Walk"))

    def test_prepare_never_confirms(self):
        doc=Mock()
        doc.iface_value.CurrentValue="https://www.mixamo.com/#/?query=Walk"
        with patch.object(m,"open_library"), patch.object(m,"login",return_value=(doc,False)), \
             patch.object(m,"cards",return_value=[("Walk",1)]), patch.object(m,"settings",return_value=(Mock(),"url")), \
             patch.object(m,"invoke") as click:
            self.assertEqual(m.run("prepare","Walk","Walk")["state"],"ready")
            click.assert_not_called()

    def test_no_retry_on_uncertain_download(self):
        doc=Mock()
        url="https://www.mixamo.com/#/?query=Walk"
        doc.iface_value.CurrentValue=url
        with tempfile.TemporaryDirectory() as folder, patch.object(m,"open_library"), \
             patch.object(m,"login",return_value=(doc,False)), patch.object(m,"cards",return_value=[("Walk",1)]), \
             patch.object(m,"settings",return_value=(Mock(),url)), patch.object(m,"labelled",return_value=[Mock()]), \
             patch.object(m,"download_folder",return_value=Path(folder)), patch.object(m.time,"sleep"), patch.object(m,"invoke") as click:
            with self.assertRaises(RuntimeError):
                m.run("download","Walk","Walk")
            click.assert_called_once()
