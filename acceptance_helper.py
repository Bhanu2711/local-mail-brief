"""Synthetic processes only; invoked by test_windows_acceptance."""
import sys, subprocess, time, json, os
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from windows_owner import Job

def publish(path, value):
    tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(value)); tmp.replace(path)

def main():
    role, directory=sys.argv[1:3]; d=Path(directory)
    if role in ('owner','server','unrelated') and sys.stdin.readline().strip()!='GO': return
    if role in ('leaf','unrelated'):
        time.sleep(45); return
    if role=='child':
        if sys.stdin.readline().strip()!='GO': return
        p=subprocess.Popen([sys.executable,__file__,'leaf',directory])
        publish(d/'tree.json',{'child':os.getpid(),'leaf':p.pid})
        time.sleep(40); return
    if role=='server':
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                (d/'request').write_text('unexpected request'); self.send_response(200); self.end_headers()
            def log_message(self,*args): pass
        with HTTPServer(('127.0.0.1',0),Handler) as server:
            publish(d/'port.json',server.server_port); server.timeout=.2
            end=time.monotonic()+40
            while time.monotonic()<end: server.handle_request()
        return
    if role=='owner':
        job=Job(); p=None
        try:
            p=subprocess.Popen([sys.executable,__file__,'child',directory],stdin=subprocess.PIPE,text=True)
            if sys.argv[3]=='reject':
                # Actual invalid handle assignment, before releasing the gate.
                try: job.assign_handle(0)
                except Exception: publish(d/'rejected.json',True); return
                raise AssertionError('Invalid handle accepted')
            job.assign_handle(int(p._handle)); p.stdin.write('GO\n'); p.stdin.flush()
            deadline=time.monotonic()+35
            while time.monotonic()<deadline:
                if (d/'finish').exists(): return
                if (d/'close').exists(): return
                time.sleep(.05)
        finally:
            job.close()
            if p is not None:
                if p.poll() is None: p.terminate()
                p.wait(timeout=5)
if __name__=='__main__': main()
