"""Build the Windows x64 portable assistant with .NET Framework and CPython."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import urllib.request
import zipfile

root = Path(__file__).resolve().parent.parent
win = root / "windows"

def build(out, runtime):
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319"
    url, digest = json.loads((root/"installer/windows.json").read_text())["python.zip"]
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tmp = Path(tmp)
        if not runtime:
            runtime = tmp / 'python.zip'
            urllib.request.urlretrieve(url, runtime)
        if hashlib.sha256(runtime.read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected CPython archive")
        pack = tmp / "suite.zip"
        with zipfile.ZipFile(pack,"w",zipfile.ZIP_DEFLATED) as archive:
            with zipfile.ZipFile(runtime) as python:
                for item in python.namelist():
                    archive.writestr("runtime/"+item,python.read(item))
            # Use the tracked tree only. Never package build products or a user's inputs.
            names = subprocess.check_output(["git","ls-files","-z"],cwd=root).decode().split("\0")
            for name in names:
                if not name or name.startswith((".git","tests/")):continue
                f = root/name
                if f.is_symlink() or not f.is_file() or f.stat().st_size>1024**2 or f.suffix.lower() in {
                        ".exe",".pem",".key",".pub",".img",".opd",".bin",".log",".zip",".arm64"}:
                    raise ValueError("Unexpected payload: "+name)
                archive.write(f,"suite/"+name)
        refs=["System","System.Core","System.Xml","System.Xaml","System.Windows.Forms",
              "System.Web.Extensions","System.IO.Compression","System.IO.Compression.FileSystem"]
        subprocess.run([framework/"csc.exe","/nologo","/target:winexe","/platform:x64",
            "/optimize+","/codepage:65001","/out:"+str(out),"/resource:"+str(pack)+",suite.zip",
            "/resource:"+str(win/"Main.xaml")+",Main.xaml",*["/r:"+x+".dll" for x in refs],
            *["/r:"+str(framework/"WPF"/(x+".dll")) for x in ("WindowsBase","PresentationCore","PresentationFramework")],
            win/"Assistant.cs"],check=True)
    print(out,hashlib.sha256(out.read_bytes()).hexdigest())

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--runtime",type=Path)
    args=parser.parse_args()
    build(args.output,args.runtime)
