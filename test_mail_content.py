import unittest, base64, threading
from unittest.mock import patch, Mock
import agent
from mail_content import extract_body, received_message, MISSING, ATTACHMENTS

def part(mime, text='', **kw):
    return dict(mimeType=mime, body={'data':base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')}, **kw)

def multi(mime,*parts): return dict(mimeType='multipart/'+mime,parts=parts)

class MailTests(unittest.TestCase):
    def test_direction(self):
        for labels, delivery, expected in [(['SENT'],False,False),(['DRAFT','INBOX'],True,False),(['SENT','INBOX'],False,True),(['SENT'],True,True),(['SENT','TRASH'],False,False),(['SPAM'],False,True),(['TRASH'],False,True),([],False,True),(['SENT','SPAM'],True,True)]:
            raw={'labelIds':labels,'payload':{'headers':[{'name':'To','value':'me@example.invalid'}]+([{'name':'Delivered-To','value':'ME@example.invalid'}] if delivery else [])}}
            with self.subTest(labels=labels,delivery=delivery): self.assertEqual(received_message(raw,'me@example.invalid'),expected)
    def test_listing(self):
        c=agent.GmailReadOnly('fixture',account='me@example.invalid')
        def raw(labels): return {'labelIds':labels,'internalDate':'5','payload':part('text/plain','hello')}
        with patch.object(c,'get',side_effect=[{'messages':[{'id':x} for x in 'abcd']},raw(['SENT']),raw(['DRAFT']),raw(['SPAM']),raw(['TRASH'])]) as get:
            self.assertEqual([x['id'] for x in c(0,10)],['c','d'])
            self.assertEqual(get.call_args_list[0].args[1]['includeSpamTrash'],'true')
    def test_html(self):
        html='<head><title>hidden</title></head><p>Hello &amp; welcome</p><script>bad()</script><style>bad</style><img src="https://example.invalid/pixel"><div>Next<br>line</div><a href="https://example.invalid">Link</a>'
        with patch('urllib.request.urlopen',side_effect=AssertionError('network forbidden')):
            self.assertEqual(extract_body(part('text/html',html)),('Hello & welcome\nNext\nline\nLink',False,False))
    def test_alternative(self):
        self.assertEqual(extract_body(multi('alternative',part('text/html','<p>HTML</p>'),part('text/plain','Plain')))[0],'Plain')
        self.assertEqual(extract_body(multi('alternative',part('text/plain',' '),part('text/html','<p>HTML</p>')))[0],'HTML')
    def test_duplicate_and_attachment(self):
        p=part('text/plain','same'); a=part('text/plain','secret',filename='file.txt')
        self.assertEqual(extract_body(multi('mixed',p,p,a)),('same',True,False))
        self.assertEqual(extract_body({'mimeType':'text/plain','body':{'attachmentId':'fixture'}}),('',True,False))
    def test_related(self):
        self.assertEqual(extract_body(multi('related',part('text/html','<p>body</p>'),part('image/png','fake'))),('body',True,False))
    def test_missing_and_coverage_persist(self):
        c=agent.GmailReadOnly('fixture'); raw={'internalDate':'5','snippet':'invented fallback','payload':part('application/pdf','fake')}
        with patch.object(c,'get',side_effect=[{'messages':[{'id':'a'}]},raw]):
            mails=list(c(0,10))
        self.assertEqual(mails[0]['body'],''); self.assertIn(MISSING,mails[0]['coverage'])
        db=agent.database(':memory:'); classify=Mock(side_effect=AssertionError('must not invent summary'))
        try:
            agent.run_batch(db,lambda a,b:mails,classify,0,10,threading.Event())
            summary=db.execute('select summary from results').fetchone()[0]
            self.assertIn(MISSING,summary); self.assertIn(ATTACHMENTS,summary); classify.assert_not_called()
        finally: db.close()
    def test_charset_and_limit(self):
        p={'mimeType':'text/plain','headers':[{'name':'Content-Type','value':'text/plain; charset=iso-8859-1'}],'body':{'data':'6Q'}}
        self.assertEqual(extract_body(p)[0],'é')
        self.assertTrue(extract_body(part('text/plain','x'*12001))[2])
