"""Explicitly enabled live UI-API flow: fresh PDF, report, network, questions."""
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

import pytest
import requests


@pytest.mark.skipif(os.getenv('RUN_WORKBENCH_LIVE_FLOW') != '1', reason='Explicit live-flow opt-in required')
def test_workbench_live_flow():
    root = Path(__file__).resolve().parents[2]
    folder = root / 'output' / ('workbench_full_flow_' + time.strftime('%Y%m%d_%H%M%S'))
    resume = os.getenv('WORKBENCH_LIVE_RESUME_FOLDER')
    if resume:
        folder = Path(resume).resolve()
        assert folder.parent == (root / 'output').resolve(), 'Resume folder must be in output'
    else:
        folder.mkdir(parents=True)
    wid = '1e0e44de-9719-44a9-8de8-03c201972922'
    # Recover the current local workspace session without logging or saving it.
    lookup = ("from backend_operator.ai_article_search_db import get_ai_article_search_db; "
              "c=get_ai_article_search_db(); "
              f"print(c.execute('SELECT owner_session_id FROM ai_workspaces WHERE id=%s', ('{wid}',)).fetchone()['owner_session_id']); c.close()")
    owner = subprocess.run(['docker', 'exec', 'rnai-backend', 'python', '-c', lookup],
                           capture_output=True, text=True, check=True).stdout.strip()
    session = requests.Session()
    session.headers['X-AI-Article-Search-Session'] = owner
    base = os.getenv('WORKBENCH_FLOW_BASE_URL', 'http://127.0.0.1:8100/api')
    summary = {'workspace_id': wid, 'paper': 'data/fixtures/ai_reader/9.pdf', 'steps': {}}
    if resume:
        summary = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
        (folder / 'first_attempt_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
        summary.pop('error', None)
        summary['resumed_after_excerpt_fix'] = True
    all_started = time.perf_counter() - (summary.get('elapsed_seconds', 0) if resume else 0)

    def save(name, value):
        (folder / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

    def progress(stage):
        summary['stage'] = stage
        summary['elapsed_seconds'] = round(time.perf_counter() - all_started, 3)
        save('summary.json', summary)

    def api(method, path, **kwargs):
        r = session.request(method, base + path, timeout=(10, 90), **kwargs)
        assert r.ok, f'{method} {path}: HTTP {r.status_code}: {r.text[:350]}'
        return r.json()

    def stream(name, payload):
        started = time.perf_counter()
        terminal = None
        with session.post(base + '/ai/chat/stream', json=payload, stream=True, timeout=(10, 660)) as r:
            assert r.ok, f'{name}: HTTP {r.status_code}: {r.text[:350]}'
            with (folder / (name + '_events.jsonl')).open('w', encoding='utf-8') as log:
                for line in r.iter_lines():
                    if not line.startswith(b'data:'):
                        continue
                    raw = line[5:].strip()
                    if raw == b'[DONE]':
                        continue
                    event = json.loads(raw)
                    log.write(json.dumps(event, ensure_ascii=False) + '\n')
                    log.flush()
                    if event.get('event') in {'complete', 'failed'}:
                        terminal = event
        result = {'seconds': round(time.perf_counter() - started, 3), 'terminal': terminal}
        save(name + '.json', result)
        assert terminal is not None, name + ': no terminal event'
        return result

    try:
        if resume:
            rid = summary['report_id']
            artifact = api('GET', f'/ai/workspaces/{wid}/reports/{rid}')
            report = artifact['report']
        else:
            progress('reading')
            started = time.perf_counter()
            with (root / 'data/fixtures/ai_reader/9.pdf').open('rb') as f:
                uploaded = api('POST', '/AI_article_search/extract', files={'file': ('9.pdf', f, 'application/pdf')})
            sid = uploaded['task_id']
            summary['submission_id'] = sid
            progress('reading')
            deadline = time.monotonic() + 780
            while time.monotonic() < deadline:
                task = api('GET', f'/AI_article_search/tasks/{sid}')
                if task['status'] in {'done', 'reviewed', 'failed', 'cancelled'}:
                    break
                time.sleep(1)
            else:
                api('POST', f'/AI_article_search/tasks/{sid}/cancel')
                raise AssertionError('Reader timed out')
            save('reader_result.json', task)
            summary['steps']['reading'] = {'seconds': round(time.perf_counter() - started, 3), 'status': task['status']}
            assert task['status'] in {'done', 'reviewed'}, task.get('error_message')

            workspace = api('GET', f'/ai/workspaces/{wid}')
            state = workspace['state']
            mid = 'm-' + str(uuid.uuid4())
            state['materials'].append({'id': mid, 'kind': 'paper', 'title': '9.pdf · 完整流程测试', 'source': {'submission_id': sid}})
            state['selection'] = {'material_ids': [mid], 'request_ids': []}
            workspace = api('PUT', f'/ai/workspaces/{wid}', json={
                'expected_revision': workspace['revision'], 'title': workspace['title'], 'state': state})
            question = ('根据所选论文已经提取的实验记录，生成中文分析报告：概述研究对象、靶基因、递送方式和实测结果；'
                        '检索公共数据库中的相关实验案例，比较共同点和差异，并形成有证据支持的关联分析。'
                        '只使用本次取得的证据，不推断未报告的实验值，不将相似性解释为已验证药效。')
            created = api('POST', f'/ai/workspaces/{wid}/reports', json={
                'expected_revision': workspace['revision'], 'material_ids': [mid], 'request_ids': [], 'question': question})
            rid = created['report_id']
            summary['report_id'] = rid
            progress('report')
            started = time.perf_counter()
            queued = api('POST', f'/ai/workspaces/{wid}/reports/{rid}/run')
            assert queued['status'] in {'pending', 'running'}, queued
            deadline = time.monotonic() + 660
            while time.monotonic() < deadline:
                artifact = api('GET', f'/ai/workspaces/{wid}/reports/{rid}')
                if artifact['status'] in {'completed', 'failed', 'cancelled', 'interrupted'}:
                    break
                time.sleep(2)
            else:
                api('POST', f'/ai/workspaces/{wid}/reports/{rid}/cancel')
                raise AssertionError('Report timed out')
            summary['steps']['report'] = {'seconds': round(time.perf_counter() - started, 3),
                                          'status': artifact['status']}
            save('artifact.json', artifact)
            assert artifact['status'] == 'completed', artifact.get('error')
            report = artifact['report']
            (folder / 'report.md').write_text(artifact.get('markdown', ''), encoding='utf-8')
            summary['scientific_status'] = report['status']
            summary['findings'] = len(report.get('findings', []))

        progress('association')
        started = time.perf_counter()
        papers = [(uid, entry) for uid, entry in report['evidence_index'].items() if entry['source_kind'] == 'reader']
        assert papers, 'No paper evidence in report'
        # Prefer an explicitly returned Latin species name; never invent an alias.
        preferred = next((uid for uid, entry in papers if 'Nilaparvata lugens' in json.dumps(entry, ensure_ascii=False)), papers[0][0])
        network = api('GET', f'/ai/workspaces/{wid}/reports/{rid}/match-network', params={'source_evidence_unit_id': preferred})
        save('association.json', network)
        summary['association_evidence_id'] = preferred
        summary['steps']['association'] = {'seconds': round(time.perf_counter() - started, 3),
                                          'candidates': network['total_candidates']}

        questions = [
            '这份报告研究了哪些害虫和靶基因？请根据报告概括，不添加报告以外的实验结果。',
            '报告中的关联结果是否足以证明药效？还缺少哪些验证？',
            '根据报告，如果只能补做一项实验，你建议优先做什么？请说明依据和限制。',
        ]
        summary['questions'] = []
        for index, question in enumerate(questions, 1):
            progress('question_' + str(index))
            result = stream('question_' + str(index), {'messages': [{'role': 'user', 'content': question}],
                'session_id': 'full-flow-question-' + str(uuid.uuid4()),
                'report_followup': {'workspace_id': wid, 'report_id': rid, 'evidence_unit_ids': []}})
            payload = result['terminal'].get('payload', {})
            summary['questions'].append({'question': question, 'seconds': result['seconds'],
                'event': result['terminal']['event'], 'pipeline': payload.get('metadata', {}).get('pipeline'),
                'terminal': payload.get('metadata', {}).get('terminal'),
                'answer': payload.get('markdown') or payload.get('content') or payload.get('message')})
        assert all(q['event'] == 'complete' and q['answer'] for q in summary['questions']), 'Question failed; see saved responses'
        progress('completed')
    except Exception as exc:
        summary['error'] = str(exc)
        progress('failed')
        raise
