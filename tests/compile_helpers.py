"""Compile the actual per-install helpers with synthetic values, never execute them."""
from pathlib import Path
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offline import synthetic
from test_capacity import BIG, filesystem
import actions, gpt, device


def build(work, blocks, gib, main, users, ram):
    before = synthetic(blocks-1)
    target = gpt.prepare(before,str(uuid.uuid4()),gib)
    hw = device.Hardware(ram,gpt.storage_gb(blocks),"SYNTHETIC","0000")
    info = dict(sha256="a"*64, image="b"*64, gib=gib, bytes=7000000000)
    path = "/data/local/tmp/opd-"+uuid.uuid4().hex
    files = actions.helpers(work,path,info,target,hw,before,(main,users))
    assert len(files)==3
    print("Built",hw.label,gib,"GiB")
    if sys.platform == "linux":
        import subprocess
        for label, count, cp in [("old",gpt.layout(before).userdata,users),
                                 ("new",gpt.layout(target).userdata,users-gib*gpt.PER_GIB)]:
            sb,cps=filesystem(count,main,cp)
            with (work/label).open("wb") as f:
                f.write(sb)
                for offset, checkpoint in zip([512,1024],cps):
                    f.seek(offset*4096)
                    f.write(checkpoint)
        (work/"geometry_test.go").write_text("""
package main
import ("testing";"os";"bytes")
func TestGeometry(t *testing.T) {
    for i,path:=range []string{"old","new"} {
        b,err:=os.ReadFile(path)
        if err!=nil || !geometry(bytes.NewReader(b),i==1) || geometry(bytes.NewReader(b),i!=1) {
            t.Fatal("invalid geometry",path)
        }
        b[1024*4096+132]=8
        if geometry(bytes.NewReader(b),i==1) { t.Fatal("bad checkpoint accepted") }
    }
}
""")
        subprocess.run(["go","test","guard.go","check.go","target.go","geometry_test.go"],cwd=work,check=True)
    with tempfile.TemporaryDirectory() as d:
        assert len(actions.helpers(Path(d),path,info,target,hw))==1


if __name__=="__main__":
    for args in [(61305856,64,175616,57185792,12),(BIG,129,350208,118000000,16)]:
        with tempfile.TemporaryDirectory() as d:
            build(Path(d),*args)
