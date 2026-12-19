"""Explicit opt-in Windows smoke test; never imported by unittest discovery."""
import argparse, multiprocessing as mp, os, shutil, time
from pathlib import Path
from contextlib import closing
import agent
from windows_owner import Job, Server

def smoke_worker(gate,stop,exe):
    if not gate.wait(10) or stop.is_set(): raise SystemExit(2)
    with closing(agent.database(':memory:')) as db:
        with Server(exe,stop) as server:
            mail=dict(id='smoke',received=1,sender='fixture@example.invalid',subject='Synthetic meeting',body='A fictional team meeting is scheduled for Monday at 10 AM. '*200)
            if not agent.run_batch(db,lambda *_:[mail],agent.OllamaClassifier(server.port,server,stop),0,2,stop): raise SystemExit(3)
            if agent.report(db,0,2)[1:] not in ((1,0,0),(1,1,0)): raise RuntimeError('Unexpected report')
            if agent.MODEL_TRUNCATED not in db.execute('SELECT summary FROM results').fetchone()[0]: raise RuntimeError('Missing truncation notice')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--run',action='store_true'); p.add_argument('--ollama'); p.add_argument('--timeout',type=int,default=120); args=p.parse_args()
    if not args.run or os.name!='nt': p.error('Requires Windows and explicit --run')
    if not 5<=args.timeout<=180: p.error('Timeout must be 5–180 seconds')
    exe=args.ollama or shutil.which('ollama.exe')
    if not exe: p.error('Existing Ollama executable required')
    exe=str(Path(exe).resolve(strict=True)); ctx=mp.get_context('spawn'); gate=ctx.Event(); stop=ctx.Event(); job=Job(); proc=ctx.Process(target=smoke_worker,args=(gate,stop,exe))
    try:
        proc.start(); job.assign_handle(proc.sentinel); gate.set()
        proc.join(args.timeout)
        if proc.is_alive(): raise TimeoutError('Synthetic smoke timed out')
        if proc.exitcode!=0: raise RuntimeError(f'Synthetic smoke failed: exit {proc.exitcode}')
    finally:
        stop.set(); job.close()
        if proc.pid is not None:
            if proc.is_alive(): proc.terminate()
            proc.join(5)
            if proc.is_alive(): raise RuntimeError('Worker cleanup not confirmed')
            proc.close()
    print('PASS: one synthetic email classified; owned job closed.')

if __name__=='__main__':
    mp.freeze_support(); main()
