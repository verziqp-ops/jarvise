"""Run only on a Windows build host."""
import hashlib, json, shutil, subprocess, sys, urllib.request, zipfile, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

assets = {
  "ll.zip": {
    "url": "https://github.com/ggml-org/llama.cpp/releases/download/b12948/llama-b12948-bin-win-cpu-x64.zip",
    "output": "Models/llama/",
    "sha256": "44f151f8bce9b3915fb7a0fa557f22c4498b7c1f307ab94e10910e25a9cddcd1"
  },
  "ll-vulkan.zip": {
    "url": "https://github.com/ggml-org/llama.cpp/releases/download/b12948/llama-b12948-bin-win-vulkan-x64.zip",
    "sha256": "71b68fe81739eea23b990c4a83661e83a346f9e2fbc5aa03551632fc51a0ae71"
  },
  "w.zip": {
    "url": "https://github.com/ggml-org/whisper.cpp/releases/download/v1.7.6/whisper-bin-x64.zip",
    "output": "Speech/whisper/",
    "sha256": "0d2eca299c248f965bd0341bcb219db4b433c7f0c0ce2200d4df85765e8156a9"
  },
  "small.bin": {
    "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin",
    "output": "Speech/small.bin",
    "sha256": "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb"
  }
}

def fetch(name):
    target = Path("deps") / name
    spec = assets[name]
    for n in range(4):
        try:
            if not target.exists():
                with urllib.request.urlopen(spec['url'], timeout=180) as src, target.open('wb') as dst:
                    shutil.copyfileobj(src,dst)
            with target.open('rb') as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=spec['sha256']:
                    raise ValueError("bad checksum "+name)
            return
        except Exception:
            target.unlink(missing_ok=True)
            if n==3: raise
            time.sleep(4)

from patch_realtime import apply as patch_live
patch_live("original/clients/core/src/runner.rs")
subprocess.run(["cargo","build","--manifest-path","original/clients/Cargo.toml","--locked","-p","freefall-windows","--bin","freefall-windows","--release","--target-dir","rust-out"],check=True)
subprocess.run(["cargo","build","--manifest-path","rust_core/Cargo.toml","--locked","--release","--target-dir","rust-out"],check=True)
Path("deps").mkdir(exist_ok=True)
with ThreadPoolExecutor(3) as pool:
    list(pool.map(fetch,assets))
subprocess.run([sys.executable,"-m","PyInstaller","--noconfirm","--windowed","--onedir","--noupx","--name","FreefallUI","--collect-all","playwright","--collect-all","_sounddevice_data","--hidden-import","_cffi_backend","--collect-data","freefall","--hidden-import","freefall.providers.openai_compatible","--hidden-import","freefall.live.interactions","--hidden-import","freefall.live.gemini","--hidden-import","freefall.live.fake","entry.py"],check=True)
out = Path("dist/FreefallUI")
with zipfile.ZipFile("payload.zip","w",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as payload:
    for path in out.rglob('*'):
        if path.is_file(): payload.write(path,path.relative_to(out).as_posix())
    for name,folder,binary in [('ll.zip','llama','llama-server.exe'),('ll-vulkan.zip','llama-vulkan','llama-server.exe'),('w.zip','speech','whisper-cli.exe')]:
        with zipfile.ZipFile(Path('deps')/name) as dep:
            for file in dep.namelist():
                base=Path(file).name
                if base==binary or (folder=='speech' and base=='whisper-server.exe') or base.endswith('.dll') or base.lower().startswith('license'):
                    payload.writestr(folder+'/'+base,dep.read(file))
        assert folder+'/'+binary in payload.namelist()
    payload.write('deps/small.bin','speech/small.bin',compress_type=zipfile.ZIP_STORED)
    payload.write('freefall/LICENSE','LICENSE-Freefall.txt')
    payload.write('rust-out/release/freefall-windows.exe','freefall-windows.exe')
    payload.write('rust-out/release/jarvis_core.dll','jarvis_core.dll')
    payload.write('NOTICE.md')
subprocess.run(["go","build","-trimpath","-ldflags=-s -w -H windowsgui","-o","dist/Freefall.exe","launcher.go"],check=True)
