"""Windows kernel job ownership. No breakaway, no inheritable job handle."""
import ctypes as C
from ctypes import wintypes as W
import os, socket, struct, subprocess, time, http.client, json

class IsolationError(RuntimeError): pass

class Basic(C.Structure):
    _fields_=[('PerProcessUserTimeLimit',C.c_longlong),('PerJobUserTimeLimit',C.c_longlong),('LimitFlags',W.DWORD),('MinimumWorkingSetSize',C.c_size_t),('MaximumWorkingSetSize',C.c_size_t),('ActiveProcessLimit',W.DWORD),('Affinity',C.c_size_t),('PriorityClass',W.DWORD),('SchedulingClass',W.DWORD)]
class IO(C.Structure):
    _fields_=[(n,C.c_ulonglong) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
class Extended(C.Structure):
    _fields_=[('BasicLimitInformation',Basic),('IoInfo',IO)]+[(n,C.c_size_t) for n in ('ProcessMemoryLimit','JobMemoryLimit','PeakProcessMemoryUsed','PeakJobMemoryUsed')]

def kernel():
    if os.name!='nt': raise IsolationError('Live mode requires Windows job objects')
    k=C.WinDLL('kernel32',use_last_error=True)
    for name,args,ret in [('CreateJobObjectW',[C.c_void_p,W.LPCWSTR],W.HANDLE),('SetInformationJobObject',[W.HANDLE,C.c_int,C.c_void_p,W.DWORD],W.BOOL),('AssignProcessToJobObject',[W.HANDLE,W.HANDLE],W.BOOL),('OpenProcess',[W.DWORD,W.BOOL,W.DWORD],W.HANDLE),('CloseHandle',[W.HANDLE],W.BOOL),('TerminateJobObject',[W.HANDLE,W.UINT],W.BOOL)]:
        f=getattr(k,name); f.argtypes=args; f.restype=ret
    return k

class Job:
    def __init__(self):
        self.k=kernel(); self.handle=self.k.CreateJobObjectW(None,None)
        if not self.handle: raise IsolationError('Cannot create job')
        info=Extended(); info.BasicLimitInformation.LimitFlags=0x2000 # KILL_ON_JOB_CLOSE only
        if not self.k.SetInformationJobObject(self.handle,9,C.byref(info),C.sizeof(info)):
            self.close(); raise IsolationError('Cannot enforce job cleanup')
    def assign_handle(self,h):
        if not self.handle or not self.k.AssignProcessToJobObject(self.handle,h):
            raise IsolationError("Cannot isolate worker")
    def assign(self,pid):
        h=self.k.OpenProcess(0x0100|0x0001,False,pid)
        if not h: raise IsolationError('Cannot open worker')
        try:
            self.assign_handle(h)
        finally: self.k.CloseHandle(h)
    def close(self):
        if self.handle:
            self.k.TerminateJobObject(self.handle,1)
            self.k.CloseHandle(self.handle); self.handle=None

def tcp_rows():
    # IPv4 TCP_TABLE_OWNER_PID_ALL. Each row has six DWORDs.
    api=C.WinDLL('iphlpapi',use_last_error=True).GetExtendedTcpTable
    api.argtypes=[C.c_void_p,C.POINTER(W.DWORD),W.BOOL,W.ULONG,C.c_int,W.ULONG]; api.restype=W.DWORD
    size=W.DWORD(0)
    api(None,C.byref(size),False,2,5,0)
    for _ in range(4):
        buf=C.create_string_buffer(size.value)
        rc=api(buf,C.byref(size),False,2,5,0)
        if rc==122: continue
        if rc: raise IsolationError('Cannot verify TCP ownership')
        count=struct.unpack_from('=I',buf)[0]
        return [struct.unpack_from('=6I',buf,4+i*24) for i in range(count)]
    raise IsolationError('TCP ownership table unstable')

def verify_peer(sock,pid):
    local=sock.getsockname(); remote=sock.getpeername()
    def ip(s): return struct.unpack('=I',socket.inet_aton(s))[0]
    for state,la,lp,ra,rp,owner in tcp_rows():
        if (la,socket.ntohs(lp & 65535),ra,socket.ntohs(rp & 65535))==(ip(remote[0]),remote[1],ip(local[0]),local[1]):
            if owner==pid and state==5: return
    raise IsolationError('Connected peer is not the owned server')

class Server:
    def __init__(self,exe,stop):
        self.exe=exe; self.stop=stop; self.proc=None
    def __enter__(self):
        if os.name!='nt': raise IsolationError('Windows required')
        k=kernel(); k.GetCurrentProcess.restype=W.HANDLE
        k.IsProcessInJob.argtypes=[W.HANDLE,W.HANDLE,C.POINTER(W.BOOL)]; k.IsProcessInJob.restype=W.BOOL
        inside=W.BOOL()
        if not k.IsProcessInJob(k.GetCurrentProcess(),None,C.byref(inside)) or not inside.value:
            raise IsolationError('Server requires isolated worker')
        with socket.socket() as s:
            s.bind(('127.0.0.1',0)); self.port=s.getsockname()[1]
        env=os.environ.copy(); env.update(OLLAMA_HOST=f'127.0.0.1:{self.port}',OLLAMA_NO_CLOUD='1',OLLAMA_NUM_PARALLEL='1',OLLAMA_MAX_LOADED_MODELS='1',OLLAMA_KEEP_ALIVE='0')
        self.proc=subprocess.Popen([self.exe,'serve'],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            if self.stop.is_set() or self.proc.poll() is not None: raise IsolationError('Owned server stopped')
            try:
                tags=self.request('/api/tags')
            except (ConnectionRefusedError,TimeoutError): time.sleep(.2); continue
            if not any(m.get('name')=='qwen3:1.7b' for m in tags.get('models',[])): raise IsolationError('Required local model missing; no download attempted')
            return self
        raise IsolationError('Owned server startup timed out')
    def request(self,path,payload=None):
        if self.proc.poll() is not None: raise IsolationError('Owned server exited')
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=90 if payload else 2)
        try:
            c.connect(); c.auto_open=0; verify_peer(c.sock,self.proc.pid)
            if self.proc.poll() is not None: raise IsolationError('Owned server exited during verification')
            c.request('POST' if payload is not None else 'GET',path,body=None if payload is None else json.dumps(payload),headers={'Content-Type':'application/json','Connection':'close'})
            r=c.getresponse(); raw=r.read(8_000_001)
            if r.status!=200 or len(raw)>8_000_000: raise IsolationError('Owned server request failed')
            return json.loads(raw)
        finally: c.close()
    def __exit__(self,*args):
        # Parent job is the authoritative cleanup, including orphaned runners.
        if self.proc and self.proc.poll() is None: self.proc.terminate()
