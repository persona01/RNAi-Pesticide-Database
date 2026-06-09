import json, time, requests, sys, os
os.environ['PYTHONUNBUFFERED'] = '1'
from concurrent.futures import ThreadPoolExecutor, as_completed

# API_URL removed - now using stream_ai_chat from sse_client
TIMEOUT = 90
WORKERS = 4

with open('docs/query_test/probe_v11_remaining.json', 'r', encoding='utf-8') as f:
    cases = json.load(f)

print('Remaining: %d cases, %d workers' % (len(cases), WORKERS))
sys.stdout.flush()

def run_one(args):
    i, case_id, question = args
    t0 = time.perf_counter()
    try:
        resp = requests.post(API_URL, json={
            'messages': [{'role': 'user', 'content': question}],
            'session_id': 'probe-v11-retry-%d' % i,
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
            'http_status': resp.status_code,
        }
    except Exception as e:
        dt = round((time.perf_counter() - t0) * 1000)
        return {
            'idx': i, 'id': case_id, 'question': question[:100], 'status': 'exception',
            'error': str(e)[:150], 'ms': dt, 'http_status': 0,
        }

tasks = [(i, c['id'], c['question']) for i, c in enumerate(cases)]
results = []
ok_count = 0
err_count = 0
done_count = 0
start_time = time.perf_counter()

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
        print('[%d/%d] %dms HTTP%d %s %s' % (done_count, len(cases), result['ms'], result.get('http_status',0), result['status'], result.get('answer_mode','')[:25]))
        sys.stdout.flush()

elapsed_total = round(time.perf_counter() - start_time)
results.sort(key=lambda r: r.get('idx', 0))

print('')
print('DONE %ds: ok=%d err=%d' % (elapsed_total, ok_count, err_count))

# Merge with original results
with open('docs/query_test/probe_results_v11.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

retry_map = {}
for r in results:
    retry_map[r['id']] = r

merged = []
for r in data['results']:
    if r['id'] in retry_map and r['status'] != 'ok':
        merged.append(retry_map[r['id']])
    else:
        merged.append(r)

ok_total = sum(1 for r in merged if r['status'] == 'ok')
err_total = sum(1 for r in merged if r['status'] != 'ok')
all_ms = [r.get('ms', 0) for r in merged]
avg_ms = round(sum(all_ms) / max(len(all_ms), 1))

mode_dist = {}
for r in merged:
    if r['status'] == 'ok':
        am = r.get('answer_mode', '') or r.get('mode', 'unknown')
        mode_dist[am] = mode_dist.get(am, 0) + 1

print('')
print('FINAL: ok=%d err=%d total=%d rate=%.1f%% avg=%dms' % (ok_total, err_total, len(merged), ok_total / max(len(merged), 1) * 100, avg_ms))
print('MODES:')
for k, v in sorted(mode_dist.items(), key=lambda x: -x[1]):
    print('  %d: %s' % (v, k))

# Show remaining errors
final_errors = [r for r in merged if r['status'] != 'ok']
if final_errors:
    print('')
    print('REMAINING ERRORS (%d):' % len(final_errors))
    for r in final_errors[:10]:
        print('  %s | %s | HTTP%d | %s' % (r.get('id',''), r['question'][:45], r.get('http_status',0), r.get('error','')[:50]))

data['ok'] = ok_total
data['error'] = err_total
data['rate'] = round(ok_total / max(len(merged), 1) * 100, 1)
data['avg_ms'] = avg_ms
data['modes'] = mode_dist
data['results'] = merged
data['retry_run_at'] = time.strftime('%%Y-%%m-%%d %%H:%%M:%%S')

with open('docs/query_test/probe_results_v11.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print('Saved updated results')
