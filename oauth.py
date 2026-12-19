"""Explicit desktop OAuth setup; never invoked by imports or tests."""
import base64, hashlib, json, secrets, time, urllib.parse, urllib.request, webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
SCOPE='https://www.googleapis.com/auth/gmail.readonly'
TOKEN='https://oauth2.googleapis.com/token'

def exchange(fields):
    from agent import NoRedirect
    req=urllib.request.Request(TOKEN,data=urllib.parse.urlencode(fields).encode(),headers={'Content-Type':'application/x-www-form-urlencoded'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=20) as r:
        result=json.loads(r.read(100000))
    if result.get('token_type','').lower()!='bearer' or not result.get('access_token'): raise ValueError('Invalid token response')
    if 'scope' in result and set(result['scope'].split())!={SCOPE}: raise ValueError('Unexpected OAuth scope')
    return result

def authorize(client_file):
    client=json.loads(Path(client_file).read_text())['installed']
    cid=client['client_id']; secret=client['client_secret']
    state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    result={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            p=urllib.parse.urlsplit(self.path); q=urllib.parse.parse_qs(p.query)
            if p.path!='/callback' or q.get('state')!=[state]: self.send_error(400); return
            result.update(q); self.send_response(200); self.end_headers(); self.wfile.write(b'Authorization response received. Return to the app.')
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        server.timeout=.5; redirect=f'http://127.0.0.1:{server.server_port}/callback'
        params=dict(client_id=cid,redirect_uri=redirect,response_type='code',scope=SCOPE,state=state,code_challenge=challenge,code_challenge_method='S256',access_type='offline',prompt='consent')
        webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?'+urllib.parse.urlencode(params))
        deadline=time.monotonic()+180
        while not result and time.monotonic()<deadline: server.handle_request()
    if not result.get('code'): raise ValueError('Authorization denied or timed out')
    token=exchange(dict(client_id=cid,client_secret=secret,code=result['code'][0],code_verifier=verifier,redirect_uri=redirect,grant_type='authorization_code'))
    if set(token.get('scope','').split())!={SCOPE} or not token.get('refresh_token'): raise ValueError('Readonly scope or refresh token missing')
    return dict(client_id=cid,client_secret=secret,refresh_token=token['refresh_token'],scope=SCOPE)

def refresh(config):
    if config.get('scope')!=SCOPE: raise ValueError('Readonly authorization required')
    return exchange(dict(client_id=config['client_id'],client_secret=config['client_secret'],refresh_token=config['refresh_token'],grant_type='refresh_token'))['access_token']

def protect(data,decrypt=False):
    import ctypes as C
    from ctypes import wintypes as W
    import os
    if os.name!='nt': raise RuntimeError('Windows DPAPI required')
    class Blob(C.Structure): _fields_=[('size',W.DWORD),('data',C.POINTER(C.c_ubyte))]
    buf=(C.c_ubyte*len(data)).from_buffer_copy(data); src=Blob(len(data),buf); dst=Blob()
    crypt=C.WinDLL('crypt32',use_last_error=True); k=C.WinDLL('kernel32'); k.LocalFree.argtypes=[C.c_void_p]; k.LocalFree.restype=C.c_void_p
    fn=crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes=[C.POINTER(Blob),C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,W.DWORD,C.POINTER(Blob)]; fn.restype=W.BOOL
    if not fn(C.byref(src),None,None,None,None,1,C.byref(dst)): raise RuntimeError('DPAPI failed')
    try: return C.string_at(dst.data,dst.size)
    finally: k.LocalFree(dst.data)
