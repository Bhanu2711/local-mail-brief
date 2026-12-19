import json
import threading
import unittest
from contextlib import closing
from unittest.mock import Mock
import agent
from windows_owner import IsolationError

GOOD = dict(done=True, done_reason='stop', response=json.dumps(dict(summary='Synthetic meeting.', category='Work', importance=3)))

def mail(mid='a', received=1, body='Synthetic meeting'):
    return dict(id=mid, received=received, sender='fixture@example.invalid', subject='Synthetic', body=body)

class RecoveryTests(unittest.TestCase):
    def test_retry_length_even_with_valid_json(self):
        server=Mock(); server.request.side_effect=[dict(GOOD,done_reason='length'),GOOD]
        result=agent.OllamaClassifier(1,server)(mail(body='x'*12000))
        self.assertIn(agent.MODEL_TRUNCATED,result['summary'])
        first,second=[c.args[1] for c in server.request.call_args_list]
        self.assertEqual((first['options']['num_predict'],second['options']['num_predict']),(256,512))
        self.assertLessEqual(len(first['prompt'].encode()),900)
        self.assertLessEqual(len(second['prompt'].encode()),450)
        for payload in (first,second):
            self.assertEqual(payload['keep_alive'],0); self.assertFalse(payload['think'])
    def test_invalid_never_accepted(self):
        for bad in (dict(GOOD,done=False),dict(GOOD,done_reason='length'),dict(GOOD,response='{'),dict(GOOD,response='{"summary":"x","category":"Other","importance":true}'),dict(GOOD,response='{"summary":"x","summary":"y","category":"Other","importance":2}')):
            with self.subTest(bad=bad):
                server=Mock(); server.request.return_value=bad
                with self.assertRaises(agent.ModelOutputError): agent.OllamaClassifier(1,server)(mail())
                self.assertEqual(server.request.call_count,2)
    def test_unicode_and_escaped_input(self):
        m=mail(body='😀\n\\"'*3000); m['subject']='界'*1000
        for budget in (450,900):
            prompt,short=agent.model_prompt(m,budget)
            self.assertTrue(short); self.assertLessEqual(len(prompt.encode()),budget)
            for key,value in json.loads(prompt).items(): self.assertTrue(m[key].startswith(value))
        server=Mock(); server.request.return_value=GOOD
        self.assertNotIn(agent.MODEL_TRUNCATED,agent.OllamaClassifier(1,server)(mail())['summary'])
    def test_continue_and_retry(self):
        with closing(agent.database(':memory:')) as db:
            stop=threading.Event(); agent.put(db,'checkpoint',0); db.commit()
            server=Mock(); server.request.side_effect=[dict(GOOD,done=False),dict(GOOD,done_reason='length'),GOOD]
            events=[]
            self.assertFalse(agent.run_batch(db,lambda *_:[mail('bad',1),mail('good',2)],agent.OllamaClassifier(1,server,stop),0,3,stop,events.append))
            self.assertEqual(agent.get(db,'checkpoint'),0)
            self.assertEqual(agent.report(db,0,3)[1:],(1,0,1))
            self.assertTrue(any('retained pending' in v for k,v in events if k=='status'))
            server.request.side_effect=None; server.request.return_value=GOOD; server.request.reset_mock()
            self.assertTrue(agent.run_batch(db,lambda *_:[],agent.OllamaClassifier(1,server,stop),0,4,stop))
            self.assertEqual(server.request.call_count,1); self.assertEqual(agent.get(db,'checkpoint'),4)
    def test_cancel_between_attempts(self):
        stop=threading.Event(); server=Mock()
        def reply(*args): stop.set(); return dict(GOOD,done=False)
        server.request.side_effect=reply
        with closing(agent.database(':memory:')) as db:
            self.assertFalse(agent.run_batch(db,lambda *_:[mail()],agent.OllamaClassifier(1,server,stop),0,2,stop))
            self.assertEqual(server.request.call_count,1); self.assertIsNone(agent.get(db,'checkpoint'))
            self.assertEqual(agent.report(db,0,2)[3],1)
    def test_isolation_failure_aborts(self):
        server=Mock(); server.request.side_effect=IsolationError('fixture')
        with closing(agent.database(':memory:')) as db:
            with self.assertRaises(IsolationError): agent.run_batch(db,lambda *_:[mail()],agent.OllamaClassifier(1,server),0,2,threading.Event())
            self.assertEqual(server.request.call_count,1); self.assertIsNone(agent.get(db,'checkpoint'))
            self.assertEqual(agent.report(db,0,2)[3],1)
    def test_notice_survives_persistence(self):
        server=Mock(); server.request.return_value=GOOD
        m=mail(body='x'*12000); m['coverage']='[Attachments not read.]'
        with closing(agent.database(':memory:')) as db:
            self.assertTrue(agent.run_batch(db,lambda *_:[m],agent.OllamaClassifier(1,server),0,2,threading.Event()))
            summary=db.execute('select summary from results').fetchone()[0]
            self.assertIn(agent.MODEL_TRUNCATED,summary); self.assertIn(m['coverage'],summary)
