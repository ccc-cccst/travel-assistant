"""Windows-user encrypted credentials; never bundled with the project."""
import ctypes, json, os
from pathlib import Path

PATH = Path(os.environ.get('LOCALAPPDATA',Path.home()))/'ShortTrip'/'credentials.dpapi'
def crypt(data, decrypt=False):
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    buf=ctypes.create_string_buffer(data)
    source=Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
    library=ctypes.WinDLL('crypt32',use_last_error=True)
    fn=library.CryptUnprotectData if decrypt else library.CryptProtectData
    fn.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype=wintypes.BOOL
    if not fn(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel=ctypes.WinDLL('kernel32');kernel.LocalFree.argtypes=[ctypes.c_void_p]
    try:return ctypes.string_at(target.data,target.size)
    finally:kernel.LocalFree(target.data)

def read_credentials():
    if not PATH.is_file():return {}
    value=json.loads(crypt(PATH.read_bytes(),decrypt=True).decode('utf-8'))
    return {k:v for k,v in value.items() if k in ('DEEPSEEK_API_KEY','AMAP_KEY') and isinstance(v,str)}

def save_credentials(values):
    sealed=crypt(json.dumps(values).encode('utf-8'))
    PATH.parent.mkdir(parents=True,exist_ok=True)
    temp=PATH.with_suffix('.tmp');temp.write_bytes(sealed);os.replace(temp,PATH)

if __name__=='__main__':
    from getpass import getpass
    try:values=read_credentials()
    except Exception:values={}
    print('Enter your own keys. Input is hidden. Blank keeps the existing value; - removes it.')
    for key in ('DEEPSEEK_API_KEY','AMAP_KEY'):
        value=getpass(key+': ').strip()
        if value=='-':values.pop(key,None)
        elif value:values[key]=value
    save_credentials(values)
    print('Saved encrypted settings for this Windows user. Restart ShortTrip to apply.')
