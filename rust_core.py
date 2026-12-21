"""Optional Rust acceleration; only trusted packaged DLL, no network or input."""
import ctypes
import os
import sys
from pathlib import Path
from functools import lru_cache

SIZE=(320,180)
TILES=48
BYTES=320*180*3

def library_path():
    base=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    return base/'jarvis_core.dll'

@lru_cache(maxsize=1)
def load_core():
    if os.name!='nt':return None
    path=library_path()
    if not path.is_file():return None
    try:
        lib=ctypes.CDLL(str(path),winmode=0x1100)
        lib.jarvis_core_abi.argtypes=[]
        lib.jarvis_core_abi.restype=ctypes.c_uint32
        if lib.jarvis_core_abi()!=2:return None
        lib.jarvis_tile_counts.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint32),ctypes.c_size_t]
        lib.jarvis_tile_counts.restype=ctypes.c_int32
        lib.jarvis_rgb_sums.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_uint64),ctypes.c_size_t]
        lib.jarvis_rgb_sums.restype=ctypes.c_int32
        return lib
    except (OSError,AttributeError,ValueError):return None

def tile_counts(before,after):
    if before.size!=SIZE or after.size!=SIZE or before.mode!='RGB' or after.mode!='RGB':return None
    lib=load_core()
    if lib is None:return None
    a,b=before.tobytes(),after.tobytes()
    if len(a)!=BYTES or len(b)!=BYTES:return None
    out=(ctypes.c_uint32*TILES)()
    if lib.jarvis_tile_counts(a,b,BYTES,out,TILES)!=0:return None
    if any(n>1200 for n in out):return None
    return tuple(out)

def rgb_mean_difference(before,after):
    # Match Pillow's per-channel arithmetic mean, including the exact
    # inclusive threshold used by recovery. Unsupported modes use Pillow.
    if before.size!=after.size or before.mode!='RGB' or after.mode!='RGB':return None
    pixels=before.width*before.height
    if not 0<pixels<=4*1024*1024:return None
    lib=load_core()
    if lib is None:return None
    a,b=before.tobytes(),after.tobytes()
    if len(a)!=3*pixels or len(b)!=3*pixels:return None
    out=(ctypes.c_uint64*3)()
    if lib.jarvis_rgb_sums(a,b,len(a),out,3)!=0:return None
    if any(n>255*pixels for n in out):return None
    return max(n/pixels for n in out)

def backend():
    return 'Rust' if load_core() is not None else 'Python'
