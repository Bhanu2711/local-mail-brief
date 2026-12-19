import unittest, threading, tempfile, json, socket
from pathlib import Path
from unittest.mock import patch, Mock
import agent, oauth, windows_owner as owner

class LiveTests(unittest.TestCase):
    def test_pending_survives_source_disappearance(self):
        with tempfile.TemporaryDirectory() as d:
            db=agent.database(Path(d)/'db'); stop=threading.Event()
            agent.interval(db,100,0)
            self.assertFalse(agent.run_batch(db,agent.demo_source,lambda m: {},0,100,stop))
            self.assertEqual(db.execute('select count(*) from pending').fetchone()[0],3)
            self.assertIsNone(agent.get(db,'checkpoint'))
            self.assertTrue(agent.run_batch(db,lambda a,b: [],agent.demo_classify,0,200,stop))
            self.assertEqual(db.execute('select count(*) from results').fetchone()[0],3); db.close()
    def test_refresh_readonly(self):
        with patch('oauth.exchange',return_value={'access_token':'synthetic'}) as call:
            self.assertEqual(oauth.refresh(dict(scope=oauth.SCOPE,client_id='fixture',client_secret='fixture',refresh_token='fixture')),'synthetic')
            self.assertEqual(call.call_args.args[0]['grant_type'],'refresh_token')
            with self.assertRaises(ValueError): oauth.refresh({'scope':'wrong'})
    def test_peer_mismatch(self):
        sock=Mock(); sock.getsockname.return_value=('127.0.0.1',1234); sock.getpeername.return_value=('127.0.0.1',5678)
        import struct
        ip=struct.unpack('=I',socket.inet_aton('127.0.0.1'))[0]
        row=(5,ip,socket.htons(5678),ip,socket.htons(1234),99)
        with patch('windows_owner.tcp_rows',return_value=[row]):
            owner.verify_peer(sock,99)
            with self.assertRaises(owner.IsolationError): owner.verify_peer(sock,100)
    def test_no_request_to_unowned_peer(self):
        server=owner.Server('fixture',threading.Event()); server.port=1234; server.proc=Mock(); server.proc.poll.return_value=None
        with patch('windows_owner.http.client.HTTPConnection') as conn, patch('windows_owner.verify_peer',side_effect=owner.IsolationError):
            with self.assertRaises(owner.IsolationError): server.request('/api/generate',{'body':'fixture'})
            conn.return_value.request.assert_not_called(); conn.return_value.close.assert_called_once()
    def test_job_assignment_failure(self):
        k=Mock(); k.CreateJobObjectW.return_value=1; k.SetInformationJobObject.return_value=True; k.OpenProcess.return_value=2; k.AssignProcessToJobObject.return_value=False
        with patch('windows_owner.kernel',return_value=k):
            job=owner.Job()
            with self.assertRaises(owner.IsolationError): job.assign(123)
            job.close(); k.TerminateJobObject.assert_called_once_with(1,1)
    def test_owned_model_adapter(self):
        server=Mock(); server.request.return_value={'done':True,'response':json.dumps({'summary':'fixture','category':'Other','importance':2})}
        with patch('agent.request_json') as shared:
            agent.OllamaClassifier(1234,server)(next(agent.demo_source(0,10)))
            shared.assert_not_called(); self.assertEqual(server.request.call_args.args[1]['keep_alive'],0)
