import json, time, requests, sys, os
os.environ['PYTHONUNBUFFERED'] = '1'
from concurrent.futures import ThreadPoolExecutor, as_completed

# API_URL removed - now using stream_ai_chat from sse_client
TIMEOUT = 90
WORKERS = 4
OUT_PATH = 'docs/query_test/probe_results_v11.json'
PROGRESS_PATH = 'docs/query_test/probe_results_v11_progress.jsonl'

def extract_questions(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if isinstance(data, list):
        return [(c.get('id', ''), c['question']) for c in data if 'question' in c]
    elif isinstance(data, dict) and 'cases' in data:
        return [(c.get('id', ''), c['question']) for c in data['cases'] if 'question' in c]
    return []

def run_one(args):
    i, case_id, question = args
    t0 = time.perf_counter()
    try:
        resp = requests.post(API_URL, json={
            'messages': [{'role': 'user', 'content': question}],
            'session_id': 'probe-v11-%d' % i,
        }, timeout=TIMEOUT)
        dt = round((time.perf_counter() - t0) * 1000)
        data = resp.json() if resp.ok else {}
        mode = data.get('mode', 'unknown')
        error = data.get('error', '')
        metadata = data.get('metadata', {})
        status = 'ok' if resp.ok and mode != 'error' else 'error'
        return {
            'idx': i, 'id': case_id, 'question': question[:100], 'status': status,
            'mode': mode, 'answer_mode': metadata.get('answer_mode', ''),
            'ms': dt, 'row_count': metadata.get('row_count', 0),
            'has_sql': bool(data.get('sql_query')),
            'error': str(error)[:150] if error else '',
        }
    except Exception as e:
        dt = round((time.perf_counter() - t0) * 1000)
        return {
            'idx': i, 'id': case_id, 'question': question[:100], 'status': 'exception',
            'error': str(e)[:150], 'ms': dt,
        }

filepath = 'docs/query_test/operation_detection_probe_cases_v11.json'
cases = extract_questions(filepath)

# Clear progress file
with open(PROGRESS_PATH, 'w') as f:
    pass

print('v11: %d cases, %d workers' % (len(cases), WORKERS))
sys.stdout.flush()

tasks = [(i, cid, q) for i, (cid, q) in enumerate(cases)]
results = []
ok_count = 0
err_count = 0
done_count = 0
start_time = time.perf_counter()

progress_file = open(PROGRESS_PATH, 'a', encoding='utf-8')

with ThreadPoolExecutor(max_workers=WORKERS) as pool:
    futures = {pool.submit(run_one, t): t[0] for t in tasks}
    for future in as_completed(futures):
        result = future.result()
        results.append(result)
        done_count += 1
        if result['status'] == 'ok':
            ok_count += 1
        else:
            err_count += 1
        # Write each result immediately
        progress_file.write(json.dumps(result, ensure_ascii=False) + '\n')
        progress_file.flush()
        elapsed = round(time.perf_counter() - start_time)
        print('[%d/%d] %dms %s %s' % (done_count, len(cases), result['ms'], result['status'], result.get('answer_mode', '')[:25]))
        sys.stdout.flush()

progress_file.close()
elapsed_total = round(time.perf_counter() - start_time)

# Sort results by idx
results.sort(key=lambda r: r.get('idx', 0))

print('')
print('DONE %ds: ok=%d err=%d total=%d' % (elapsed_total, ok_count, err_count, len(cases)))
print('Rate: %.1f%%' % (ok_count / max(len(cases), 1) * 100))
avg_ms = sum(r.get('ms', 0) for r in results) / max(len(results), 1)
print('Avg: %dms' % round(avg_ms))
sys.stdout.flush()

error_types = {}
for r in results:
    if r['status'] != 'ok':
        err_key = r.get('error', 'unknown')[:80]
        error_types[err_key] = error_types.get(err_key, 0) + 1
print('')
print('ERRORS:')
for k, v in sorted(error_types.items(), key=lambda x: -x[1]):
    print('  %d: %s' % (v, k))

mode_dist = {}
for r in results:
    if r['status'] == 'ok':
        am = r.get('answer_mode', 'unknown')
        mode_dist[am] = mode_dist.get(am, 0) + 1
print('')
print('MODES:')
for k, v in sorted(mode_dist.items(), key=lambda x: -x[1]):
    print('  %d: %s' % (v, k))

with open(OUT_PATH, 'w', encoding='utf-8') as f:
    json.dump({
        'version': 'v11', 'run_at': time.strftime('%%Y-%%m-%%d %%H:%%M:%%S'),
        'total': len(cases), 'ok': ok_count, 'error': err_count,
        'rate': round(ok_count / max(len(cases), 1) * 100, 1),
        'avg_ms': round(avg_ms), 'elapsed': elapsed_total,
        'modes': mode_dist, 'results': results,
    }, f, ensure_ascii=False, indent=2)
print('Saved %s' % OUT_PATH)
