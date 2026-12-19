"""Real Windows kernel/TCP tests; no Gmail, credentials or Ollama."""
import ctypes as C
from ctypes import wintypes as W
import os, sys, subprocess, tempfile, time, json, unittest, threading
from pathlib import Path
from windows_owner import Job, Server, IsolationError, kernel

HELPER=Path(__file__).with_name('acceptance_helper.py')
@unittest.skipUnless(os.name=='nt','Windows kernel acceptance only')
class WindowsAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name); self.k=kernel(); self.k.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD]; self.k.WaitForSingleObject.restype=W.DWORD
        self.guard=Job(); self.addCleanup(self.guard.close)
    def launch(self,role,*args):
        p=subprocess.Popen([sys.executable,str(HELPER),role,str(self.d),*args],stdin=subprocess.PIPE,text=True)
        self.addCleanup(self.reap,p)
        self.guard.assign_handle(int(p._handle)); p.stdin.write("GO\n"); p.stdin.flush(); return p
    def reap(self,p):
        if p.poll() is None: p.kill()
        p.wait(timeout=5)
        if p.stdin: p.stdin.close()
    def read(self,name):
        end=time.monotonic()+10
        while time.monotonic()<end:
            try: return json.loads((self.d/name).read_text())
            except FileNotFoundError: time.sleep(.05)
        self.fail('Timed out waiting for '+name)
    def handle(self,pid):
        h=self.k.OpenProcess(0x100000,False,pid)
        self.assertTrue(h); self.addCleanup(self.k.CloseHandle,h)
        self.assertEqual(self.k.WaitForSingleObject(h,0),258); return h
    def tree(self,mode):
        unrelated=self.launch('unrelated'); owner=self.launch('owner','allow')
        ids=self.read('tree.json'); handles=[self.handle(pid) for pid in ids.values()]
        if mode=='crash': owner.kill()
        else: (self.d/mode).touch()
        owner.wait(timeout=8)
        for h in handles: self.assertEqual(self.k.WaitForSingleObject(h,5000),0)
        self.assertIsNone(unrelated.poll())
    def test_normal_completion(self): self.tree('finish')
    def test_close(self): self.tree('close')
    def test_abrupt_owner_death(self): self.tree('crash')
    def test_assignment_failure(self):
        p=self.launch('owner','reject'); self.assertTrue(self.read('rejected.json')); p.wait(timeout=8)
        self.assertFalse((self.d/'tree.json').exists())
    def test_port_collision(self):
        unrelated=self.launch('server'); port=self.read('port.json'); expected=self.launch('unrelated')
        server=Server('unused',threading.Event()); server.port=port; server.proc=expected
        with self.assertRaises(IsolationError): server.request('/api/generate',{'body':'synthetic'})
        self.assertFalse((self.d/'request').exists()); self.assertIsNone(unrelated.poll())
if __name__=='__main__': unittest.main()
