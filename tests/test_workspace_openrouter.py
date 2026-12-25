import json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import MagicMock
from scripts import workspace_openrouter as m

class SettingsTests(unittest.TestCase):
    @unittest.skipUnless(os.name=="nt","Windows DPAPI only")
    def test_dummy_key_roundtrip_replacement(self):
        with tempfile.TemporaryDirectory() as td:
            store=m.KeyStore(Path(td)/"isolated.dpapi")
            dummy="dummy_fixture_only_0123456789"
            store.save(dummy);old=store.path.read_bytes()
            self.assertNotIn(dummy.encode(),old)
            self.assertEqual(store.load(),dummy)
            with self.assertRaises(ValueError):store.save("invalid key")
            self.assertEqual(store.path.read_bytes(),old)
            store.clear();self.assertFalse(store.configured())
    def test_explicit_key_check_returns_only_safe_fields(self):
        op=MagicMock();res=op.open.return_value.__enter__.return_value
        res.geturl.return_value=m.KEY_URL
        res.read.return_value=json.dumps({"data":{"is_free_tier":False,"limit":10,"limit_remaining":2.5,"label":"secret-label","creator_user_id":"private-id"}}).encode()
        d=m.check_key("dummy_test_token_123456789",op)
        self.assertEqual(d,{"ok":True,"is_free_tier":False,"limit":10,"limit_remaining":2.5,"usage":None})
        req=op.open.call_args.args[0]
        self.assertEqual(req.full_url,m.KEY_URL);self.assertEqual(req.get_method(),"GET")
        res.geturl.return_value="https://other.invalid"
        self.assertFalse(m.check_key("dummy_test_token_123456789",op)["ok"])
    def test_invalid_key_never_network(self):
        op=MagicMock();self.assertFalse(m.check_key("bad key",op)["ok"]);op.open.assert_not_called()
