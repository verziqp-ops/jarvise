"""Build a portable Windows executable, with pinned data and offline inference engines."""
import tarfile,hashlib,json,os,shutil,subprocess,sys,time,urllib.request,zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
os.chdir(Path(__file__).resolve().parent)
cache=Path(os.environ.get('JARVIS_CACHE','cache')).resolve()
out=Path(os.environ.get('JARVIS_OUT','dist')).resolve()
cache.mkdir(exist_ok=True,parents=True)
out.mkdir(exist_ok=True,parents=True)
assets=json.loads(Path('assets.json').read_text())
payload=out/'payload.zip'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def fetch(name):
    asset=assets[name]
    path=cache/name
    if path.is_file() and digest(path)==asset['sha256']:return
    partial=cache/(name+'.part')
    for n in range(4):
        try:
            with urllib.request.urlopen(asset['url'],timeout=150) as r,partial.open('wb') as f:shutil.copyfileobj(r,f,1024*1024)
            if digest(partial)!=asset['sha256']:raise ValueError('SHA256 mismatch: '+name)
            partial.replace(path)
            return
        except Exception:
            partial.unlink(missing_ok=True)
            if n==3:raise
            time.sleep(5*(n+1))
def pack():
    with ThreadPoolExecutor(5) as pool:list(pool.map(fetch,assets))
    with zipfile.ZipFile(payload,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name,asset in assets.items():
            dest=asset['output']
            if name=='ort.tgz':
                with tarfile.open(cache/name,'r:gz') as src:
                    for item in ('ort.wasm.min.js','ort-wasm-simd.wasm'):
                        z.writestr(dest+item,src.extractfile('package/dist/'+item).read())
            elif name.endswith('.zip'):
                with zipfile.ZipFile(cache/name) as src:
                    for p in src.namelist():
                        if p.endswith('/') or (p.endswith('.exe') and Path(p).name not in ['piper.exe','llama-server.exe','whisper-cli.exe']):continue
                        z.writestr(dest+p.removeprefix('Release/'),src.read(p))
            else:z.write(cache/name,dest)
        for n in ['Install-VoiceLab.cmd','voices.py','Ollama-local.cmd','LICENSE-WebView.txt','LICENSE-NACL.txt','LICENSE-QR.txt','assets.json','NOTICE.txt']:z.write(n)
    print('Offline payload',payload.stat().st_size,digest(payload))
def build():
    app=out/'Jarvis.exe'
    flags=f'-s -w -H windowsgui -X main.payloadSize={payload.stat().st_size} -X main.payloadHash={digest(payload)}'
    subprocess.run(['go','build','-buildvcs=false','-trimpath','-ldflags',flags,'-o',str(app),'.'],env={**os.environ,'GOOS':'windows','GOARCH':'amd64'},check=True)
    with app.open('ab') as dst,payload.open('rb') as src:shutil.copyfileobj(src,dst,1024*1024)
    (out/'SHA256.txt').write_text(digest(app)+'  Jarvis.exe\n')
    print('Windows x64',app.stat().st_size,digest(app))
if __name__=='__main__':
    if '--build-only' not in sys.argv:pack()
    if '--pack-only' not in sys.argv:build()
