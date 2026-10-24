"""One explicitly enabled live reading timing run. No report or accuracy evaluation."""
import json
import os
from pathlib import Path
import time
import uuid
from email.utils import parsedate_to_datetime

import pytest
import requests


@pytest.mark.skipif(os.getenv('RUN_READER_SPEED_TEST') != '1', reason='Live model calls require explicit speed-test opt-in')
def test_one_paper_reading_speed():
    root = Path(__file__).resolve().parents[2]
    folder = root / 'output' / ('reader_speed_' + time.strftime('%Y%m%d_%H%M%S'))
    folder.mkdir(parents=True, exist_ok=True)
    base = os.getenv('READER_SPEED_BASE_URL', 'http://127.0.0.1:5000/api/AI_article_search')
    headers = {'X-AI-Article-Search-Session': 'reader-speed-' + uuid.uuid4().hex}
    paper = root / 'data' / 'fixtures' / 'ai_reader' / '9.pdf'
    report = {'paper': str(paper), 'analysis_executed': False, 'accuracy_evaluated': False}
    task_id = None
    started = time.perf_counter()
    terminal = False
    try:
        with requests.Session() as session:
            with paper.open('rb') as handle:
                response = session.post(base + '/extract', headers=headers,
                    files={'file': (paper.name, handle, 'application/pdf')}, timeout=(10, 30))
            response.raise_for_status()
            task_id = response.json()['task_id']
            report.update(task_id=task_id, upload_seconds=round(time.perf_counter()-started, 3))
            print(f'NEW_READER_SPEED_TASK={task_id}; paper={paper.name}', flush=True)
            deadline = time.monotonic() + 780
            last_stage = None
            while time.monotonic() < deadline:
                response = session.get(f'{base}/tasks/{task_id}', headers=headers, timeout=(10, 15))
                response.raise_for_status()
                task = response.json()
                if task['stage'] != last_stage:
                    print(f"elapsed={time.perf_counter()-started:.1f}s; {task['status']}; {task['stage']}", flush=True)
                    last_stage = task['stage']
                if task['status'] in {'done', 'failed', 'cancelled', 'reviewed'}:
                    terminal = True
                    report.update(status=task['status'], total_seconds=round(time.perf_counter()-started, 3),
                                  error=task.get('error_message'), started_at=task.get('started_at'), finished_at=task.get('finished_at'))
                    if task.get('started_at') and task.get('finished_at'):
                        report['reading_seconds'] = round((parsedate_to_datetime(task['finished_at']) - parsedate_to_datetime(task['started_at'])).total_seconds(), 3)
                    (folder / 'result.json').write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding='utf-8')
                    assert task['status'] in {'done', 'reviewed'}, task.get('error_message')
                    return
                time.sleep(1)
            raise TimeoutError('Reading did not finish within the speed-test deadline')
    finally:
        if task_id is not None and not terminal:
            requests.post(f'{base}/tasks/{task_id}/cancel', headers=headers, timeout=(10, 15))
        report.setdefault('total_seconds', round(time.perf_counter()-started, 3))
        (folder / 'timing.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print('READER_SPEED_REPORT=' + str(folder / 'timing.json'), flush=True)
