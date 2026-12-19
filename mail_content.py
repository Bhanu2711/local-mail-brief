"""Conservative Gmail direction inference and inert MIME-to-text extraction."""
import base64
import re
from email.message import Message
from email.utils import getaddresses
from html.parser import HTMLParser

LIMIT = 12000
MISSING = '[No readable message body available.]'
ATTACHMENTS = '[Attachments or unsupported MIME parts not read.]'

def headers(part, name):
    return [h['value'] for h in part.get('headers', []) if h['name'].lower() == name.lower()]

def received_message(raw, account):
    labels = set(raw.get('labelIds', []))
    if 'DRAFT' in labels:
        return False
    if 'SENT' not in labels or 'INBOX' in labels:
        return True
    # Recipient headers alone are not evidence of delivery. Gmail may merge
    # sent and received copies; delivery headers are a heuristic, not proof.
    values = headers(raw.get('payload', {}), 'Delivered-To')
    return bool(account and any(addr.casefold() == account.casefold()
                                for _, addr in getaddresses(values)))

class InertHTML(HTMLParser):
    hidden = {'script','style','head','title','template','noscript','iframe','object','svg','canvas'}
    blocks = {'p','div','br','li','ul','ol','tr','table','section','article','blockquote','h1','h2','h3','h4','hr','pre'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.stack = []
    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.stack.append(tag)
        elif not self.stack:
            if tag in self.blocks: self.parts.append('\n')
            elif tag in {'td','th'}: self.parts.append(' ')
    def handle_startendtag(self, tag, attrs):
        if tag not in self.hidden: self.handle_starttag(tag, attrs)
    def handle_endtag(self, tag):
        if self.stack:
            if tag == self.stack[-1]: self.stack.pop()
        elif tag in self.blocks: self.parts.append('\n')
    def handle_data(self, data):
        if not self.stack: self.parts.append(data)
    def text(self):
        return '\n'.join(line for line in (re.sub(r'\s+', ' ', x).strip() for x in ''.join(self.parts).splitlines()) if line)

def extract_body(part):
    """Return body and explicit coverage flags; never fetch attachment IDs."""
    def walk(p):
        mime = p.get('mimeType','').lower()
        body = p.get('body', {})
        meta = Message()
        for name in ('Content-Type','Content-Disposition'):
            values = headers(p,name)
            if values: meta[name] = values[0]
        if p.get('filename') or meta.get_content_disposition() == 'attachment' or body.get('attachmentId'):
            return '', True, False
        if mime.startswith('multipart/'):
            children = [(c, walk(c)) for c in p.get('parts', [])]
            unsupported = any(r[1] for _,r in children)
            if mime == 'multipart/alternative':
                chosen = next((r for _,r in children if r[0] and r[2]), None)
                if chosen is None: chosen = next((r for _,r in children if r[0]), ('',False,False))
                return chosen[0], unsupported, chosen[2]
            if mime == 'multipart/related':
                # Root is identified by start parameter, otherwise first part.
                start = meta.get_param('start')
                root = next((r for c,r in children if start and start in headers(c,'Content-ID')), None)
                if root is None: root = children[0][1] if children else ('',False,False)
                return root[0], unsupported or len(children)>1, root[2]
            texts = list(dict.fromkeys(r[0] for _,r in children if r[0]))
            return '\n\n'.join(texts), unsupported, any(r[2] for _,r in children)
        if mime not in ('text/plain','text/html'):
            return '', bool(mime), False
        data = body.get('data','')
        try:
            decoded = base64.b64decode(data + '='*(-len(data)%4), altchars=b'-_', validate=True)
            text = decoded.decode(meta.get_content_charset() or 'utf-8', errors='replace')
        except (ValueError, LookupError):
            return '', True, False
        if mime == 'text/html':
            parser = InertHTML(); parser.feed(text); parser.close(); text = parser.text()
        return text.strip(), False, mime == 'text/plain'
    text, unsupported, _ = walk(part)
    truncated = len(text)>LIMIT
    return text[:LIMIT], unsupported, truncated

def coverage_note(text, unsupported, truncated):
    return ' '.join(x for x in (MISSING if not text else '', ATTACHMENTS if unsupported else '', '[Body truncated.]' if truncated else '') if x)
