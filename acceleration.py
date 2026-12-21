"""Pinned official GPU engines; optional CUDA installation, CPU fallback."""
import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

CUDA_URL='https://github.com/ggml-org/whisper.cpp/releases/download/v1.7.6/whisper-cublas-12.4.0-bin-x64.zip'
CUDA_SHA='3fc4d3ebd9a678313de50c04d9e59c43117ae190f0cb7bff602d4aeefc4efe3d'
CUDA_SIZE=443253884
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)

def vulkan_devices(output):
    return re.findall(r'(?im)^\s*(Vulkan\d+)\s*:',output)

def qwen_candidates(bin_dir,preference,probe=None):
    cpu=bin_dir/'llama'/'llama-server.exe'
    gpu=bin_dir/'llama-vulkan'/'llama-server.exe'
    if preference!='cpu' and gpu.is_file():
        try:
            if probe is None:
                r=subprocess.run([str(gpu),'--list-devices'],cwd=gpu.parent,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=12,creationflags=HIDDEN)
                output=r.stdout.decode('utf8','replace') if r.returncode==0 else ''
            else:output=probe(gpu)
            if vulkan_devices(output):yield ('Vulkan',gpu,'auto')
        except (OSError,subprocess.SubprocessError):pass
    yield ('CPU',cpu,'0')

def nvidia_available():
    if os.name!='nt':return False
    try:
        driver=ctypes.WinDLL('nvcuda.dll')
        count=ctypes.c_int()
        return driver.cuInit(0)==0 and driver.cuDeviceGetCount(ctypes.byref(count))==0 and count.value>0
    except (OSError,AttributeError):return False

def cuda_dir(home):
    return home/'Engines'/'whisper-cuda-12.4-v1.7.6'

def cuda_ready(home):
    folder=cuda_dir(home)
    try:return (folder/'whisper-cli.exe').is_file() and (folder/'verified.txt').read_text('ascii')==CUDA_SHA
    except OSError:return False

def whisper_candidates(bin_dir,home,preference,detect=None):
    if preference!='cpu' and cuda_ready(home) and (detect or nvidia_available)():
        yield ('CUDA',cuda_dir(home))
    yield ('CPU',bin_dir/'speech')

def install_cuda(home,progress,cancel):
    """Download explicitly requested official release to E:, verify before extraction."""
    if cuda_ready(home):return
    parent=cuda_dir(home).parent
    parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        td=Path(temp)
        archive=td/'whisper.zip'
        digest=hashlib.sha256()
        with urllib.request.urlopen(CUDA_URL,timeout=60) as source, archive.open('wb') as out:
            total=0
            while True:
                if cancel.is_set():raise InterruptedError
                block=source.read(1024*1024)
                if not block:break
                total+=len(block)
                if total>CUDA_SIZE:raise ValueError('CUDA package size')
                digest.update(block)
                out.write(block)
                progress('Whisper CUDA · '+str(total*100//CUDA_SIZE)+'%')
        if total!=CUDA_SIZE or digest.hexdigest()!=CUDA_SHA:raise ValueError('CUDA package SHA256')
        folder=td/'engine'
        folder.mkdir()
        names=set()
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if cancel.is_set():raise InterruptedError
                name=Path(item.filename.replace('\\','/')).name
                if item.is_dir() or not (name.lower().endswith('.dll') or name in ('whisper-cli.exe','whisper-server.exe') or name.lower().startswith('license')):continue
                if name.casefold() in names:raise ValueError('duplicate CUDA file')
                names.add(name.casefold())
                with z.open(item) as src,(folder/name).open('wb') as dst:shutil.copyfileobj(src,dst)
        if not (folder/'whisper-cli.exe').is_file():raise ValueError('CUDA executable missing')
        (folder/'verified.txt').write_text(CUDA_SHA,'ascii')
        if cancel.is_set():raise InterruptedError
        final=cuda_dir(home)
        if final.exists():shutil.rmtree(final)
        folder.replace(final)
