import unittest, threading, sqlite3
from unittest.mock import Mock
import agent
from contextlib import closing
class Regressions(unittest.TestCase):
    def test_no_unowned_adapter(self):
        with self.assertRaises(ValueError): agent.OllamaClassifier(1234)
    def test_bad_responses(self):
        server=Mock(); model=agent.OllamaClassifier(1234,server); mail=next(agent.demo_source(0,10))
        for result in [{'done':False},{'done':True,'done_reason':'length','response':'{}'},{'done':True,'response':'{"summary":"x","summary":"y","category":"Other","importance":2}'},{'done':True,'response':'{"summary":"  ","category":"Other","importance":2}'}]:
            server.request.return_value=result
            with self.subTest(result=result), self.assertRaises(ValueError): model(mail)
    def test_stale_checkpoint(self):
        with closing(agent.database(':memory:')) as db:
            agent.put(db,'checkpoint',100)
            with self.assertRaises(ValueError): agent.run_batch(db,agent.demo_source,agent.demo_classify,0,50,threading.Event())
            self.assertEqual(agent.get(db,'checkpoint'),100)
