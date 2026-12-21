"""Optional current-Windows-user DPAPI storage; never write plaintext."""
import os
import tempfile

def validate(value):
    value=value.strip()
    if not 20<=len(value)<=256 or not value.isascii() or any(not c.isalnum() and c not in '_-' for c in value):
        raise ValueError('invalid key format')
    return value

def load(path):
    if not path.exists():return ''
    import win32crypt
    with path.open('rb') as fp:data=fp.read(16385)
    if len(data)>16384:raise ValueError('credential file')
    return validate(win32crypt.CryptUnprotectData(data,None,None,None,1)[1].decode('ascii'))

def save(path,value):
    import win32crypt
    data=win32crypt.CryptProtectData(validate(value).encode('ascii'),'Jarvis Gemini',None,None,None,1)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.gemini-',delete=False) as fp:
            temp=fp.name
            fp.write(data)
        os.replace(temp,path)
    finally:
        if temp and os.path.exists(temp):os.unlink(temp)

def redact(message,key):
    return str(message).replace(key,'[redacted]') if key else str(message)
