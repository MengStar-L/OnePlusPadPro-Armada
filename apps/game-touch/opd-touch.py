#!/usr/bin/python3 -I
"""OnePlus Pad Pro · Armada user session controller, no input-device access."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import tempfile
import time

HOME = Path.home()
CONF = HOME / ".config/opd-touch/settings.json"
UNIT = "opd-touch.service"
PARENT = "gamescope-session-plus@steam.service"
DEFAULT = ("games", True)
OPTIONS = ("games", "always", "steam")
PID, SERVER, APP, VIDEO, MODE = ("GAMESCOPE_PID", "GAMESCOPE_XWAYLAND_SERVER_ID",
    "GAMESCOPE_FOCUSED_APP", "GAMESCOPE_FOCUSED_APP_GFX", "STEAM_TOUCH_CLICK_MODE")
KEYS = (PID, SERVER, APP, VIDEO, MODE)
RUN = Path("/run/user") / str(os.getuid() if hasattr(os, "getuid") else 1000)

def config(path=CONF):
    try:
        v = json.loads(path.read_text(encoding="utf-8"))
        if v["scope"] in OPTIONS and type(v["hide"]) is bool:
            return v["scope"], v["hide"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return DEFAULT

def write_config(scope, hide, path=CONF):
    if scope not in OPTIONS or type(hide) is not bool:
        raise ValueError("Invalid preference")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump({"scope":scope, "hide":hide}, f)
    os.replace(f.name, path)

def game(d):
    return bool(d.get(APP) and d[APP] != 769 and d[APP] == d.get(VIDEO))

def desired(settings, d):
    scope, hide = settings
    if scope == "steam":
        return None, False
    active = scope == "always" or game(d)
    return (1 if active else None), (active and hide)

class Policy:
    def __init__(self):
        self.before = None
        self.hidden = False
        self.last = None
        self.changes = []

    def apply(self, settings, d, set_mode, set_hidden):
        want, hide = desired(settings, d)
        now = d.get(MODE)
        if now is not None and now not in range(7):
            return
        # Only replace a mode owned by us. Honour changes made by Steam on exit.
        if want is None:
            if self.before is not None and now == 1 and self.before != 1:
                set_mode(self.before)
            self.before = None
            self.changes.clear()
        else:
            if self.before is None:
                self.before = 4 if now is None else now
            if now != 1:
                t = time.monotonic()
                self.changes = [s for s in self.changes if t - s < 3]
                if len(self.changes)<4:
                    set_mode(1)
                    self.changes.append(t)
        if self.hidden != hide:
            set_hidden(hide)
            self.hidden = hide
        state = (settings[0], game(d), want, hide)
        if self.last != state:
            self.last = state
            print("scope=%s game=%s forced=%s hide=%s" % state, flush=True)

def ctl(*args):
    return sp.run(["/usr/bin/systemctl","--user",*args], stdout=sp.DEVNULL,
                  stderr=sp.DEVNULL, timeout=4).returncode == 0

def parse_xprop(line):
    m = re.fullmatch(rb'(\w+)\(CARDINAL\) = (\d+)',line.strip())
    if m:
        return m[1].decode("ascii"),int(m[2])
    return line.split(b'(',1)[0].split(b':',1)[0].decode("ascii",errors="ignore").strip(),None

class Session:
    def __init__(self):
        envfile = RUN / "gamescope-environment"
        if envfile.is_symlink() or envfile.stat().st_uid != os.getuid():
            raise RuntimeError("Unexpected session record")
        env = dict(row.split("=",1) for row in envfile.read_text().splitlines() if "=" in row)
        x, way = env.get("DISPLAY",""), env.get("GAMESCOPE_WAYLAND_DISPLAY","")
        if not re.fullmatch(r":\d+(?:\.\d+)?", x) or not re.fullmatch(r"gamescope-\d+",way):
            raise RuntimeError("Session not ready")
        self.sock = RUN / way
        if not self.sock.is_socket() or self.sock.stat().st_uid != os.getuid():
            raise RuntimeError("Missing session socket")
        self.ino = self.sock.stat().st_ino
        self.env = dict(os.environ,DISPLAY=x,GAMESCOPE_WAYLAND_DISPLAY=way,
                        XDG_RUNTIME_DIR=str(RUN),LC_ALL="C")
        self.xprop = ["/usr/bin/xprop","-display",x,"-root"]
        self.pid = self.snapshot().get(PID,0)
        if self.pid<=1 or Path("/proc/%d/exe"%self.pid).resolve()!=Path("/usr/bin/gamescope"):
            raise RuntimeError("Unknown compositor")
    def snapshot(self):
        data = sp.check_output(self.xprop+list(KEYS),env=self.env,timeout=2,stderr=sp.DEVNULL)
        d = dict(parse_xprop(line) for line in data.splitlines())
        if d.get(SERVER)!=0 or (hasattr(self,"pid") and d.get(PID)!=self.pid):
            raise RuntimeError("Session changed")
        return d
    def run(self, args):
        if self.sock.stat().st_ino!=self.ino:
            raise RuntimeError("Session socket changed")
        sp.run(args,env=self.env,timeout=2,check=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    def mode(self, n):
        self.run(self.xprop+["-f",MODE,"32c","-set",MODE,str(n)])
    def cursor(self, hidden):
        self.run(["/usr/bin/gamescopectl","paint_cursor_plane","0" if hidden else "1"])

stopping = False
def stop(*_):
    global stopping
    stopping = True

def watch(s, policy):
    import select
    # Keep one event subscription, coalesce focus changes and ignore duplicates.
    values = {}
    pending = b""
    with sp.Popen(["/usr/bin/stdbuf","-oL",*s.xprop,"-spy",*KEYS],env=s.env,
                  stdout=sp.PIPE,stderr=sp.DEVNULL) as proc:
        try:
            due = 0
            while not stopping:
                ready,_,_ = select.select([proc.stdout],[],[],max(0,min(.5,due-time.monotonic())))
                if ready:
                    b = os.read(proc.stdout.fileno(),65536)
                    if not b:
                        raise RuntimeError("Focus monitor ended")
                    *lines,pending = (pending+b).split(b"\n")
                    for line in lines:
                        k,v = parse_xprop(line)
                        if k in KEYS and (k not in values or v != values[k]):
                            values[k]=v
                            due = min(due,time.monotonic()+.08)
                if time.monotonic()>=due:
                    d = s.snapshot()
                    policy.apply(config(), d, s.mode, s.cursor)
                    values.update(d)
                    due = time.monotonic()+5
        finally:
            if proc.poll() is None:
                proc.terminate()

def service():
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    errors = (OSError, sp.SubprocessError, RuntimeError)
    session = None
    policy = Policy()
    try:
        while not stopping:
            try:
                new = Session()
                if session is None or (session.pid,session.ino)!=(new.pid,new.ino):
                    policy=Policy()
                session = new
                watch(session,policy)
            except errors:
                if not stopping:
                    time.sleep(1.5)
    finally:
        if session:
            try:
                policy.apply(("steam",False),session.snapshot(),session.mode,session.cursor)
            except errors:
                pass

if __name__ == "__main__":
    if sys.argv[1:]==["--service"]:
        service()
    elif not sys.argv[1:]:
        import runpy
        runpy.run_path(str(Path(__file__).with_name("panel.py")),init_globals={
            k:globals()[k] for k in ("config","write_config","DEFAULT","OPTIONS","ctl","UNIT","PARENT")
        },run_name="__main__")
    else:
        raise SystemExit(2)
