import unittest
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
import agent

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.db=agent.database(Path(self.tmp.name)/'test.db'); self.stop=threading.Event()
    def tearDown(self):
        self.db.close(); self.tmp.cleanup()
    def test_success_and_dedup(self):
        self.assertEqual(agent.interval(self.db,100,0),(0,100))
        self.assertTrue(agent.run_batch(self.db,agent.demo_source,agent.demo_classify,0,100,self.stop))
        self.assertEqual(agent.get(self.db,'checkpoint'),100)
        agent.run_batch(self.db,agent.demo_source,agent.demo_classify,100,200,self.stop)
        self.assertEqual(self.db.execute('select count(*) from results').fetchone()[0],3)
    def test_partial_retry(self):
        agent.interval(self.db,100,0)
        def fail(mail):
            if mail['id']=='demo-1': raise RuntimeError('synthetic')
            return agent.demo_classify(mail)
        with self.assertRaises(RuntimeError): agent.run_batch(self.db,agent.demo_source,fail,0,100,self.stop)
        self.assertIsNone(agent.get(self.db,'checkpoint'))
        self.assertEqual(agent.interval(self.db,200,None),(0,200))
        self.assertEqual(self.db.execute('select count(*) from results').fetchone()[0],1)
        self.assertTrue(agent.run_batch(self.db,agent.demo_source,agent.demo_classify,0,200,self.stop))
    def test_cancel(self):
        self.stop.set(); self.assertFalse(agent.run_batch(self.db,agent.demo_source,agent.demo_classify,0,100,self.stop)); self.assertIsNone(agent.get(self.db,'checkpoint'))
    def test_boundary(self):
        agent.run_batch(self.db,agent.demo_source,agent.demo_classify,0,1,self.stop)
        self.assertEqual(self.db.execute('select count(*) from results').fetchone()[0],1)
    def test_invalid(self):
        with self.assertRaises(ValueError): agent.validate({'summary':'x','category':'Other','importance':True})
    def test_gmail_mock(self):
        client=agent.GmailReadOnly('synthetic-not-a-token')
        with patch.object(client,'get',side_effect=[{'messages':[{'id':'a'}],'nextPageToken':'p'},{'internalDate':'5','payload':{'headers':[],'mimeType':'text/plain','body':{'data':'aGk'}}},{'messages':[]}]) as mock:
            self.assertEqual(list(client(0,10))[0]['body'],'hi'); self.assertEqual(mock.call_count,3)
    def test_model_mock(self):
        from unittest.mock import Mock
        server=Mock(); server.request.return_value={'done':True,'response':'{"summary":"fixture","category":"Other","importance":2}'}
        agent.OllamaClassifier(12345,server)(next(agent.demo_source(0,10)))
        self.assertEqual(server.request.call_args.args[1]['keep_alive'],0)

if __name__=='__main__': unittest.main()
