import json, time, requests, sys, os, re
os.environ['PYTHONUNBUFFERED'] = '1'
from concurrent.futures import ThreadPoolExecutor, as_completed

# API_URL removed - now using stream_ai_chat from sse_client
TIMEOUT = 90
WORKERS = 4
OUT_PATH = 'docs/query_test/probe_results_v12.json'

with open('docs/query_test/answer_mode_branch_cases_v12.json', 'r', encoding='utf-8') as f:
    suite = json.load(f)
cases = suite['cases']

VALID_TABLES = {'higs', 'migs', 'sigs', 'vigs', 'others'}
TABLE_COLUMNS = {}

def get_table_columns():
    global TABLE_COLUMNS
    if TABLE_COLUMNS:
        return
    try:
        resp = requests.get('http://localhost:5000/api/schema', timeout=10)
        if resp.ok:
            data = resp.json()
            for table, info in data.items():
                if isinstance(info, dict):
                    TABLE_COLUMNS[table] = set(info.get('columns', []))
    except:
        pass
    if not TABLE_COLUMNS:
        TABLE_COLUMNS = {
            'higs': {'row_id','ID','Transgenic Plant','Plant Taxonomy ID','Transgenic Site','Transformation Method','Expression System','Vector','Target Pest','Pest Taxonomy ID','Pest Order','Pest Developmental Stage','RNA Type','RNA Length','GC Content','RNA Pesticide sequence','mRNA Sequence','MFE Secondary Structure','Centroid Secondary Structure','Target Gene','Accession','Gene Type','Gene Function','Experimental Environment','Duration','Knockdown Efficiency','Relative mRNA Level','Phenotype','RNAi Efficiency on Phenotype','Phenotypic Result','Notes','Reference','DOI'},
            'migs': {'row_id','ID','Microbe','Microbe Taxonomy ID','Microbe Category','Vector','Yield','Target Pest','Pest Taxonomy ID','Pest Order','Pest Developmental Stage','RNA Type','RNA Length','GC Content','RNA Pesticide sequence','mRNA Sequence','MFE Secondary Structure','Centroid Secondary Structure','Target Gene','Accession','Gene Type','Gene Function','Experimental Environment','Application Method','Feeding Material','Dosage','Duration','Knockdown Efficiency','Relative mRNA Level','Phenotype','RNAi Efficiency on Phenotype','Phenotypic Result','Notes','Reference','DOI'},
            'others': {'row_id','ID','Target Pest','Pest Taxonomy ID','Pest Order','Pest Developmental Stage','RNA Type','RNA Production Method','RNA Length','GC Content','mRNA Sequence','MFE Secondary Structure','Centroid Secondary Structure','Target Gene','Accession','Gene Type','Gene Function','Experimental Environment','Application Method','Delivery Material','Feeding Material','Dosage','Duration','Knockdown Efficiency','Relative mRNA Level','Phenotype','RNAi Efficiency on Phenotype','Phenotypic Result','Notes','Reference','DOI','RNA Pesticide sequence'},
            'sigs': {'row_id','ID','Target Pest','Pest Taxonomy ID','Pest Order','Pest Developmental Stage','RNA Type','RNA Production Method','RNA Length','GC Content','RNA Pesticide sequence','mRNA Sequence','MFE Secondary Structure','Centroid Secondary Structure','Target Gene','Accession','Gene Type','Gene Function','Experimental Environment','Delivery Material','Feeding Material','Dosage','Duration','Knockdown Efficiency','Relative mRNA Level','Phenotype','RNAi Efficiency on Phenotype','Phenotypic Result','Notes','Reference','DOI'},
            'vigs': {'row_id','ID','Virus','Virus Taxonomy ID','Vector','Target Pest','Pest Taxonomy ID','Pest Order','Pest Developmental Stage','RNA Type','RNA Length','GC Content','RNA Pesticide sequence','Target mRNA Sequence','MFE Secondary Structure','Centroid Secondary Structure','Target Gene','GenBank/Accession','Gene Type','Gene Function','Experimental Environment','Application Method','Feeding Material','Duration','Knockdown Efficiency','Relative mRNA Level','Phenotype','RNAi Efficiency on Phenotype','Phenotypic Result','Notes','Reference','DOI'},
        }

get_table_columns()

def extract_tables_from_sql(sql):
    found = set()
    for t in VALID_TABLES:
        if re.search(r'\b' + t + r'\b', sql, re.IGNORECASE):
            found.add(t)
    return found

def extract_columns_from_sql(sql):
    cols = set()
    for m in re.findall(r'"([A-Z][a-zA-Z ]+?)"', sql):
        cols.add(m)
    return cols

def validate(result, case):
    tags = case.get('validation_tags', [])
    errors = []
    sql = result.get('sql_query', '')
    mode = result.get('answer_mode', '') or result.get('mode', '')
    resp_error = result.get('error', '')

    for tag in tags:
        if tag == 'has_sql':
            if not sql:
                errors.append('expected has_sql but no sql_query')
        elif tag == 'sql_columns_valid':
            if sql:
                tables = extract_tables_from_sql(sql)
                cols = extract_columns_from_sql(sql)
                for t in tables:
                    if t in TABLE_COLUMNS:
                        invalid = cols - TABLE_COLUMNS[t] - {'count', 'source'}
                        if invalid:
                            errors.append('columns %s not in %s' % (invalid, t))
        elif tag == 'row_count_positive':
            rc = result.get('row_count', 0)
            if rc == 0:
                errors.append('expected row_count > 0, got 0')
        elif tag == 'sql_has_group_by':
            if sql and 'GROUP BY' not in sql.upper():
                errors.append('expected GROUP BY in SQL')
        elif tag == 'sql_has_order':
            if sql and 'ORDER BY' not in sql.upper():
                errors.append('expected ORDER BY in SQL')
        elif tag == 'no_error':
            if resp_error:
                errors.append('unexpected error: %s' % str(resp_error)[:80])
        elif tag == 'no_crash':
            if result.get('status') == 'error':
                errors.append('request crashed')
        elif tag == 'context_valid':
            if 'context' in str(resp_error).lower() and 'not associated' in str(resp_error).lower():
                errors.append('context UnboundLocalError')

    return errors

def run_one(args):
    i, case = args
    t0 = time.perf_counter()
    question = case['question']
    try:
        resp = requests.post(API_URL, json={
            'messages': [{'role': 'user', 'content': question}],
            'session_id': 'probe-v12-%d' % i,
        }, timeout=TIMEOUT)
        dt = round((time.perf_counter() - t0) * 1000)
        data = resp.json() if resp.ok else {}
        data['_http_status'] = resp.status_code
        data['_ms'] = dt
        data['_status'] = 'ok' if resp.ok and data.get('mode') != 'error' else 'error'
        data['_validation_errors'] = validate(data, case)
        return data
    except Exception as e:
        dt = round((time.perf_counter() - t0) * 1000)
        return {'_http_status': 0, '_ms': dt, '_status': 'exception', 'error': str(e)[:150], '_validation_errors': ['exception: %s' % str(e)[:80]]}

print('v12: %d cases, %d workers' % (len(cases), WORKERS))
sys.stdout.flush()

tasks = list(enumerate(cases))
results = [None] * len(tasks)
ok_count = 0
err_count = 0
valid_count = 0
invalid_count = 0
done_count = 0
start_time = time.perf_counter()

with ThreadPoolExecutor(max_workers=WORKERS) as pool:
    futures = {pool.submit(run_one, t): t[0] for t in tasks}
    for future in as_completed(futures):
        idx = futures[future]
        result = future.result()
        results[idx] = result
        done_count += 1
        if result['_status'] == 'ok':
            ok_count += 1
        else:
            err_count += 1
        verrs = result.get('_validation_errors', [])
        if verrs:
            invalid_count += 1
        else:
            valid_count += 1
        v_flag = 'VALID' if not verrs else 'INVALID: %s' % '; '.join(verrs[:2])
        mode = result.get('answer_mode', '') or result.get('mode', '')
        print('[%d/%d] %dms %s %s | %s' % (done_count, len(cases), result['_ms'], result['_status'], mode[:20], v_flag))
        sys.stdout.flush()

elapsed_total = round(time.perf_counter() - start_time)
print('')
print('=' * 60)
print('DONE %ds' % elapsed_total)
print('HTTP: ok=%d err=%d' % (ok_count, err_count))
print('Validation: valid=%d invalid=%d' % (valid_count, invalid_count))

mode_dist = {}
for r in results:
    if r:
        m = r.get('answer_mode', '') or r.get('mode', 'unknown')
        mode_dist[m] = mode_dist.get(m, 0) + 1
print('')
print('ANSWER MODES:')
for k, v in sorted(mode_dist.items(), key=lambda x: -x[1]):
    print('  %d: %s' % (v, k))

print('')
print('VALIDATION FAILURES:')
failures = []
for i, r in enumerate(results):
    if r and r.get('_validation_errors'):
        failures.append((cases[i]['id'], cases[i]['question'][:50], r['_validation_errors']))
for fid, fq, errs in failures[:15]:
    print('  %s | %s | %s' % (fid, fq, '; '.join(errs)[:80]))
if len(failures) > 15:
    print('  ... and %d more' % (len(failures) - 15))

merged = []
for i, (case, result) in enumerate(zip(cases, results)):
    merged.append({**case, 'result': result})

with open(OUT_PATH, 'w', encoding='utf-8') as f:
    json.dump({
        'version': 'v12', 'run_at': time.strftime('%%Y-%%m-%%d %%H:%%M:%%S'),
        'total': len(cases), 'ok': ok_count, 'error': err_count,
        'valid': valid_count, 'invalid': invalid_count,
        'rate': round(ok_count / max(len(cases), 1) * 100, 1),
        'validation_rate': round(valid_count / max(len(cases), 1) * 100, 1),
        'avg_ms': round(sum(r['_ms'] for r in results if r) / max(len(results), 1)),
        'elapsed': elapsed_total,
        'modes': mode_dist, 'results': merged,
    }, f, ensure_ascii=False, indent=2)
print('Saved %s' % OUT_PATH)
