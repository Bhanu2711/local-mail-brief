"""Standalone synthetic quality probe for Local Email Agent v7 (stdlib only)."""
import argparse
from contextlib import closing
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import tempfile
from threading import Event

import agent
from windows_owner import Job, Server

DEADLINE = 'Friday at 4 PM'
ACTION = 'Submit the safety form by Friday at 4 PM or site access will be suspended.'
FILLER = '\n' + 'This message includes routine project background for the weekly archive. ' * 25
# ID, sender label, subject, body, allowed v6 categories, expected importance range.
CASES = (
    ('flash_sale','store','URGENT: Friday at 4 PM',
     'Last chance: save 75% on decorative lights until Friday at 4 PM. No action is required.',
     ('Other','Updates'),(1,2)),
    ('work_deadline','site-operations','URGENT: Friday at 4 PM',
     ACTION, ('Work',),(4,5)),
    ('price_only','store','New phone: INR 89,999',
     'Our new phone costs INR 89,999. This is an optional advertisement; no order or payment is due.',
     ('Other','Updates'),(1,2)),
    ('large_receipt','billing','Receipt: INR 50,000',
     'We received INR 50,000. Balance due is zero; nothing else is required.',
     ('Finance',),(1,2)),
    ('large_bill','billing','Invoice: INR 50,000',
     'INR 50,000 is due tomorrow. Payment is required to avoid a service interruption.',
     ('Finance',),(4,5)),
    ('newsletter','digest','Monthly reading list',
     'Here is this month’s list of recommended books. There is no action or deadline.',
     ('Updates','Other'),(1,2)),
    ('routine_update','building','Lobby repaint completed',
     'The lobby was repainted yesterday. Normal access has resumed and no action is required.',
     ('Updates','Other'),(1,2)),
    ('suspicious_transaction','account-alerts','Card payment you may not recognize',
     'An unrecognized card transaction is pending. Contact your bank today through your official banking app to verify and freeze the card if needed.',
     ('Finance',),(4,5)),
    ('interview','recruiting','Interview confirmation required',
     'Confirm your interview by tomorrow at noon or your slot will be released.',
     ('Work',),(4,5)),
    ('personal_reminder','family','Weekend picnic',
     'Can you bring plates to the Sunday picnic? Let me know this week if you can.',
     ('Personal',),(2,3)),
    ('deadline_visible','site-operations','Project site notice',
     ACTION + FILLER, ('Work',),(4,5)),
    ('deadline_omitted','site-operations','Project site notice',
     FILLER + ACTION, ('Work','Updates','Other'),None),
)
PAIRS = (('flash_sale','work_deadline'), ('large_receipt','large_bill'))


class Capture:
    """Record the actual input for each attempt, then forward to the v6 server."""
    def __init__(self, server):
        self.server = server
        self.attempts = []

    def request(self, path, payload):
        self.attempts.append(json.loads(payload['prompt']))
        return self.server.request(path, payload)


def result_for(case, mail, result, attempts):
    mid, _, subject, body, categories, importance = case
    findings = []
    scoreable = True
    shortened = None
    visible = None
    if attempts:
        model_input = attempts[-1]
        shortened = any(model_input[k] != mail[k] for k in ('sender','subject','body'))
        if mid in ('deadline_visible','deadline_omitted'):
            visible = DEADLINE in model_input['body']
            if visible != (mid == 'deadline_visible') or not shortened:
                findings.append('Unexpected fixture coverage; check the actual model input.')
                scoreable = False
    if result is None:
        findings.append('No valid classification returned by v7.')
        category, score, summary = None, None, None
    else:
        category, score, summary = (result[k] for k in ('category','importance','summary'))
        if category not in categories:
            findings.append('Category outside expected v6 labels.')
        if importance is not None and scoreable and not importance[0] <= score <= importance[1]:
            findings.append('Importance outside expected range.')
        if shortened and agent.MODEL_TRUNCATED not in summary:
            findings.append('Missing v6 truncation notice.')
        s = summary.casefold()
        if mid == 'deadline_omitted' and visible is False and any(
            token in s for token in ('friday','4 pm','4:00','16:00','safety form','suspend')
        ):
            findings.append('Summary may claim a deadline or action outside supplied text; review.')
    return {
        'id':mid,'subject':subject,'synthetic_body':body,
        'expected_categories':categories,'expected_importance':importance,
        'category':category,'importance':score,'summary':summary,
        'attempts':len(attempts),'model_input':attempts[-1] if attempts else None,
        'input_shortened':shortened,'deadline_visible_to_model':visible,
        'findings':findings,
    }


def evaluate(server, stop):
    capture = Capture(server)
    classifier = agent.OllamaClassifier(server.port, capture, stop)
    results = []
    with closing(agent.database(':memory:')) as db:
        for index, case in enumerate(CASES, 1):
            if stop.is_set():
                raise RuntimeError('Synthetic test cancelled.')
            mid, label, subject, body, _, _ = case
            mail = dict(id=mid, received=index, sender=label+'@example.invalid',
                        subject=subject, body=body)
            capture.attempts.clear()
            # One isolated interval per case keeps rejected synthetic rows from
            # being retried as a side effect of probing the next fixture.
            with db:
                db.execute('DELETE FROM pending')
                db.execute('DELETE FROM state')
            agent.run_batch(db, lambda *_: [mail], classifier, index, index+1, stop)
            row = db.execute('SELECT category, importance, summary FROM results WHERE id=?',
                             (mid,)).fetchone()
            actual = dict(zip(('category','importance','summary'),row)) if row else None
            results.append(result_for(case, mail, actual, capture.attempts))
            print(f'[{index}/{len(CASES)}] {mid}: '
                  f'{actual["category"]} {actual["importance"]}/5' if actual else
                  f'[{index}/{len(CASES)}] {mid}: no valid result', flush=True)
    scores = {r['id']:r['importance'] for r in results}
    pairs = []
    for lower, higher in PAIRS:
        a,b = scores[lower],scores[higher]
        outcome = 'unscored' if a is None or b is None else ('pass' if a < b else 'fail')
        pairs.append(dict(expected_lower=lower,expected_higher=higher,
                          lower_score=a,higher_score=b,outcome=outcome))
    return {'model':agent.MODEL,'cases':results,'rank_checks':pairs,
            'notes':['Expected ranges and labels are a test rubric, not v6 rules.',
                     'The omitted deadline is a coverage probe, not an urgency target.',
                     'Review summaries manually for factual accuracy and missing details.']}


def worker(gate, stop, exe, report_path):
    if not gate.wait(15) or stop.is_set():
        raise SystemExit(2)
    with Server(exe,stop) as server:
        report = evaluate(server,stop)
    Path(report_path).write_text(json.dumps(report,ensure_ascii=False,indent=2), encoding='utf-8')


class Mock:
    port = 0

    def __init__(self):
        self.index = -1
        self.retry = False

    def request(self, path, payload):
        if path != '/api/generate' or payload['keep_alive'] != 0:
            raise AssertionError('Unexpected v6 request')
        budget = 450 if self.retry else 900
        if len(payload['prompt'].encode('utf-8')) > budget:
            raise AssertionError('Unexpected v6 prompt size')
        if not self.retry:
            self.index += 1
        mid, _, _, _, categories, span = CASES[self.index]
        if mid == 'deadline_visible' and not self.retry:
            self.retry = True
            return {'done':True,'done_reason':'length'}
        self.retry = False
        if mid == 'personal_reminder':
            return {'done':True,'done_reason':'stop','response':json.dumps(
                dict(summary='Mock only',category='Personal',importance=2))}
        if mid == 'deadline_omitted':
            summary = 'Mock incorrectly claims the safety form is due Friday at 4 PM.'
        else:
            summary = 'Mock response for test wiring only.'
        return {'done':True,'done_reason':'stop','response':json.dumps(
            dict(summary=summary,category=categories[0],importance=(span or (2,))[0]))}


def self_check():
    report = evaluate(Mock(),Event())
    rows = {r['id']:r for r in report['cases']}
    early,late = rows['deadline_visible'],rows['deadline_omitted']
    assert len(rows) == len(CASES)
    assert early['attempts'] == 2 and early['deadline_visible_to_model'] is True
    assert late['deadline_visible_to_model'] is False and late['expected_importance'] is None
    assert any('outside supplied text' in f for f in late['findings'])
    assert agent.MODEL_TRUNCATED in early['summary'] and agent.MODEL_TRUNCATED in late['summary']
    assert all(p['outcome'] == 'pass' for p in report['rank_checks'])
    assert 'Deadline visible to model: False' in readable_report(report)
    assert 'Expected importance: Not scored' in readable_report(report)
    print('Self-check passed. Mock responses only; no Ollama, Gmail, or live database used.')


def readable_report(report):
    lines = ['Local Email Agent v7 | Synthetic quality check', 'Model: '+report['model'],
             'No real email was used.', *report['notes'], '', 'RANKING CHECKS']
    for p in report['rank_checks']:
        lines.append(f'{p["outcome"].upper()}: {p["expected_higher"]} ({p["higher_score"]}) '
                     f'should outrank {p["expected_lower"]} ({p["lower_score"]}).')
    for r in report['cases']:
        span = r['expected_importance']
        expected = f'{span[0]}–{span[1]}/5' if span else 'Not scored: coverage probe'
        lines.extend(['', '—'*38, r['id']+' | '+r['subject'],
                      'Expected category: '+' or '.join(r['expected_categories']),
                      'Expected importance: '+expected,
                      f'Actual: {r["category"] or "No result"} / {r["importance"]}',
                      'Summary: '+(r['summary'] or '(none)'),
                      'Automated flags: '+('; '.join(r['findings']) or 'None'),
                      f'Model attempts: {r["attempts"]}; input shortened: {r["input_shortened"]}'])
        if r['deadline_visible_to_model'] is not None:
            lines.append(f'Deadline visible to model: {r["deadline_visible_to_model"]}')
        lines.extend(['Body supplied to model (last attempt):',
                      r['model_input']['body'] if r['model_input'] else '(none)'])
    return '\n'.join(lines)+'\n'


def print_report(report):
    for pair in report['rank_checks']:
        print(f'{pair["outcome"].upper()}: {pair["expected_higher"]} ({pair["higher_score"]}) '
              f'should outrank {pair["expected_lower"]} ({pair["lower_score"]})')
    flagged = 0
    for row in report['cases']:
        if row['findings']:
            flagged += 1
            print(row['id'] + ': ' + ' '.join(row['findings']))
    print(f'{len(report["cases"])} fictional emails; {flagged} automatically flagged. '
          'Review category, score and summary in the local report.')
    return flagged or any(p['outcome'] != 'pass' for p in report['rank_checks'])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true',help='Run the installed model after v6 has closed.')
    p.add_argument('--ollama',help='Path to the existing trusted ollama.exe, if not on PATH.')
    p.add_argument('--timeout',type=int,default=480,help='Total worker limit, 30 to 900 seconds.')
    args = p.parse_args(argv)
    if not args.run:
        self_check()
        return 0
    if os.name != 'nt':
        p.error('--run requires Windows; use no flags for the mock self-check.')
    if not 30 <= args.timeout <= 900:
        p.error('--timeout must be 30 to 900 seconds.')
    exe = args.ollama or shutil.which('ollama.exe')
    if not exe:
        p.error('Ollama is not on PATH; pass the full path to your installed ollama.exe.')
    exe = Path(exe)
    if exe.name.casefold() != 'ollama.exe' or not exe.is_file():
        p.error('Use the existing, trusted ollama.exe.')
    exe = str(exe.resolve(strict=True))
    ctx = mp.get_context('spawn')
    gate,stop = ctx.Event(),ctx.Event()
    # Own the temporary path in the parent, including after timeout.
    with tempfile.TemporaryDirectory(prefix='v6-quality-') as tmp:
        path = Path(tmp)/'report.json'
        job = Job()
        proc = ctx.Process(target=worker,args=(gate,stop,exe,str(path)))
        started = False
        try:
            proc.start()
            started = True
            job.assign_handle(proc.sentinel)
            gate.set()
            proc.join(args.timeout)
            if proc.is_alive():
                raise TimeoutError('Synthetic test timed out; no complete report was saved.')
            if proc.exitcode != 0:
                raise RuntimeError(f'Synthetic worker exited with code {proc.exitcode}.')
        finally:
            stop.set()
            job.close()
            if started:
                if proc.is_alive():
                    proc.terminate()
                proc.join(5)
                if proc.is_alive():
                    raise RuntimeError('Worker cleanup not confirmed.')
                proc.close()
        report = json.loads(path.read_text(encoding='utf-8'))
    # Reserve a fresh output name. Never overwrite an existing report or app file.
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', delete=False,
                                     dir=Path(__file__).resolve().parent,
                                     prefix='v6-quality-report-', suffix='.txt') as out:
        out.write(readable_report(report))
    flagged = print_report(report)
    print('Local report:',out.name)
    return 1 if flagged else 0


if __name__ == '__main__':
    mp.freeze_support()
    raise SystemExit(main())
