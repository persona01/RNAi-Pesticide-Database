import json, time, requests, sys

# API_URL removed - now using stream_ai_chat from sse_client
TIMEOUT = 90

test_files = [
    ('v5', 'docs/query_test/complex_logic_probe_cases_v5.json'),
    ('v6', 'docs/query_test/ai_assistant_full_chain_probe_cases_v6.json'),
    ('v7', 'docs/query_test/ai_assistant_pressure_probe_cases_v7.json'),
    ('v8', 'docs/query_test/ai_assistant_slot_coverage_cases_v8.json'),
    ('v9', 'docs/query_test/semantic_frame_policy_probe_cases_v9.json'),
    ('v10', 'docs/query_test/semantic_frame_policy_probe_cases_v10.json'),
    ('v11', 'docs/query_test/operation_detection_probe_cases_v11.json'),
]

def extract_questions(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if isinstance(data, list):
        return [(c.get('id', ''), c['question']) for c in data if 'question' in c]
    elif isinstance(data, dict) and 'cases' in data:
        return [(c.get('id', ''), c['question']) for c in data['cases'] if 'question' in c]
    return []

all_results = {}
total_cases = 0
total_success = 0
total_error = 0
total_time = 0

for version, filepath in test_files:
    cases = extract_questions(filepath)
    print('')
    print('=== %s: %d cases ===' % (version, len(cases)))
    sys.stdout.flush()
    version_results = []
    v_success = 0
    v_error = 0
    v_time = 0

    for i, (case_id, question) in enumerate(cases):
        t0 = time.perf_counter()
        try:
            resp = requests.post(API_URL, json={
                'messages': [{'role': 'user', 'content': question}],
                'session_id': 'probe-%s-%d' % (version, i),
            }, timeout=TIMEOUT)
            dt = round((time.perf_counter() - t0) * 1000)
            data = resp.json() if resp.ok else {}
            mode = data.get('mode', 'unknown')
            error = data.get('error', '')
            metadata = data.get('metadata', {})
            answer_mode = metadata.get('answer_mode', '')
            sql_query = data.get('sql_query', '')
            row_count = metadata.get('row_count', 0)

            status = 'ok' if resp.ok and mode != 'error' else 'error'
            if status == 'ok':
                v_success += 1
            else:
                v_error += 1

            version_results.append({
                'id': case_id,
                'question': question[:80],
                'status': status,
                'mode': mode,
                'answer_mode': answer_mode,
                'ms': dt,
                'row_count': row_count,
                'has_sql': bool(sql_query),
                'error': str(error)[:100] if error else '',
            })
        except Exception as e:
            dt = round((time.perf_counter() - t0) * 1000)
            v_error += 1
            version_results.append({
                'id': case_id,
                'question': question[:80],
                'status': 'exception',
                'error': str(e)[:100],
                'ms': dt,
            })

        v_time += dt
        if (i + 1) % 20 == 0:
            print('  [%d/%d] ok=%d err=%d' % (i+1, len(cases), v_success, v_error))
            sys.stdout.flush()

    avg_ms = round(v_time / max(len(cases), 1))
    print('  DONE: ok=%d err=%d avg=%dms' % (v_success, v_error, avg_ms))
    sys.stdout.flush()
    total_cases += len(cases)
    total_success += v_success
    total_error += v_error
    total_time += v_time
    all_results[version] = version_results

print('')
print('=' * 60)
print('TOTAL: %d cases, %d ok, %d error' % (total_cases, total_success, total_error))
print('Avg latency: %dms' % round(total_time / max(total_cases, 1)))
print('Success rate: %.1f%%' % (total_success / max(total_cases, 1) * 100))
sys.stdout.flush()

out_path = 'docs/query_test/probe_results_v5_v11.json'
with open(out_path, 'w', encoding='utf-8') as f:
    json.dump({
        'run_at': time.strftime('%%Y-%%m-%%d %%H:%%M:%%S'),
        'total_cases': total_cases,
        'total_success': total_success,
        'total_error': total_error,
        'success_rate': round(total_success / max(total_cases, 1) * 100, 1),
        'avg_latency_ms': round(total_time / max(total_cases, 1)),
        'results': all_results,
    }, f, ensure_ascii=False, indent=2)
print('Results saved to %s' % out_path)

print('')
print('=' * 60)
print('ERRORS BY VERSION:')
for version, results in all_results.items():
    errors = [r for r in results if r['status'] != 'ok']
    if errors:
        print('')
        print('%s: %d errors' % (version, len(errors)))
        for e in errors[:5]:
            print('  %s | %s | %s' % (e.get('id',''), e['question'][:50], e.get('error','')[:60]))
        if len(errors) > 5:
            print('  ... and %d more' % (len(errors)-5))
