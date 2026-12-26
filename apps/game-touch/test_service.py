import runpy, unittest, tempfile
from pathlib import Path

p=runpy.run_path(str(Path(__file__).with_name("opd-touch.py")))
Policy=p["Policy"]
APP,VIDEO,MODE=(p[k] for k in ("APP","VIDEO","MODE"))

class Tests(unittest.TestCase):
    def setUp(self):
        self.policy=Policy()
        self.d={APP:769,VIDEO:769,MODE:4}
        self.events=[]
    def step(self,app,video=None,scope="games",hide=True):
        self.d.update({APP:app,VIDEO:app if video is None else video})
        def mode(n):
            self.events.append(n)
            self.d[MODE]=n
        self.policy.apply((scope,hide),self.d,mode,lambda n:self.events.append("hide" if n else "show"))
    def test_transition(self):
        self.step(769)
        self.step(100);self.step(100);self.step(200);self.step(769)
        self.assertEqual(self.events,[1,"hide",4,"show"])
    def test_overlay(self):
        self.step(200)
        self.step(769,200)
        self.step(200)
        self.assertEqual(self.events,[1,"hide",4,"show",1,"hide"])
    def test_follow(self):
        self.step(200);self.step(200,scope="steam")
        self.assertEqual(self.events,[1,"hide",4,"show"])
    def test_always(self):
        self.step(769,scope="always");self.step(200,scope="always")
        self.assertEqual(self.events,[1,"hide"])
    def test_dont_hide(self):
        self.step(200,hide=False)
        self.assertEqual(self.events,[1])
    def test_native_change(self):
        self.step(209);self.d[MODE]=6;self.step(769)
        self.assertEqual(self.events,[1,"hide","show"])
    def test_steam_override(self):
        self.step(209);self.d[MODE]=4;self.step(209)
        self.assertEqual(self.events,[1,"hide",1])
    def test_unknown(self):
        self.step(None);self.step(200,769)
        self.assertFalse(self.events)
    def test_initial_unset(self):
        del self.d[MODE]
        self.step(200);self.step(769)
        self.assertEqual(self.events,[1,"hide",4,"show"])
    def test_parser(self):
        self.assertEqual(p["parse_xprop"](b'STEAM_TOUCH_CLICK_MODE(CARDINAL) = 1'),(MODE,1))
        self.assertEqual(p["parse_xprop"](b'STEAM_TOUCH_CLICK_MODE:  not found.'),(MODE,None))
    def test_config(self):
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"test.json"
            self.assertEqual(p["config"](file),("games",True))
            p["write_config"]("always",False,file)
            self.assertEqual(p["config"](file),("always",False))
            file.write_text("null")
            self.assertEqual(p["config"](file),("games",True))
if __name__=="__main__":
    unittest.main()
