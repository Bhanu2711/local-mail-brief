import unittest, threading, tempfile
from pathlib import Path
from contextlib import closing
import agent

def mail(mid,t):
    return dict(id=mid,received=t,sender='fixture@example.invalid',subject=mid,body='synthetic')

class ReportTests(unittest.TestCase):
    def test_two_launches(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'db'
            with closing(agent.database(path)) as db:
                a,b=agent.interval(db,100,0)
                agent.run_batch(db,lambda *_:[mail('old',50)],agent.demo_classify,a,b,threading.Event())
                self.assertEqual(agent.report(db,a,b)[1:],(1,0,0))
            with closing(agent.database(path)) as db:
                a,b=agent.interval(db,200,None)
                self.assertEqual((a,b),(100,200))
                self.assertEqual(agent.report(db,a,b),([],0,0,0))
                agent.run_batch(db,lambda *_:[mail('new',100)],agent.demo_classify,a,b,threading.Event())
                self.assertEqual([r[0] for r in agent.report(db,a,b)[0]],['new'])
                self.assertEqual(db.execute('select count(*) from results').fetchone()[0],2)
    def test_boundaries(self):
        with closing(agent.database(':memory:')) as db:
            agent.run_batch(db,lambda *_:[mail(str(t),t) for t in (9,10,19,20)],agent.demo_classify,0,21,threading.Event())
            self.assertEqual([r[1] for r in agent.report(db,10,20)[0]],[19,10])
            self.assertEqual(agent.report(db,20,20),([],0,0,0))
    def test_retry(self):
        with closing(agent.database(':memory:')) as db:
            agent.interval(db,100,0)
            def classify(m):
                if m['id']=='bad': raise ValueError('fixture')
                return dict(summary='fixture',category='Other',importance=5)
            self.assertFalse(agent.run_batch(db,lambda *_:[mail('good',10),mail('bad',20)],classify,0,100,threading.Event()))
            self.assertEqual(agent.report(db,0,100)[1:],(1,1,1))
            a,b=agent.interval(db,200,None)
            self.assertEqual((a,b),(0,200))
            agent.run_batch(db,lambda *_:[],agent.demo_classify,a,b,threading.Event())
            self.assertEqual(agent.report(db,a,b)[1:],(2,1,0))
            self.assertEqual(agent.report(db,200,300),([],0,0,0))
