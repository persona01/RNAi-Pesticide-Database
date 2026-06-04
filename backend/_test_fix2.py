import re
import sys
sys.path.insert(0, '/app')

from services.ai_indexes._common import normalize_text
from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes.entity_index import EntityIndex

def whole_word_score(alias_norm, query_norm):
    if len(alias_norm) < 3:
        return 0.0
    pattern = r'\b' + re.escape(alias_norm) + r'\b'
    if re.search(pattern, query_norm):
        return 0.94 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.04
    return 0.0

def fmt(result, key='canonical_name'):
    if result is None:
        return 'None'
    return result[key] + ' (' + str(round(result['score'], 3)) + ')'

gene_index = GeneIndex()
entity_index = EntityIndex()

test_queries = [
    'Can you pull up the SIGS data for Spodoptera exigua?',
    'Do not show records',
    'What is the default value?',
    'Show the error message',
    'What method was used?',
    'Give me the data for CaN gene',
    'Find genes with high knockdown efficiency',
    'Show me dsRNA data',
    'List all high efficiency records',
]

print('GeneIndex: Current vs Whole-word (regex \\b)')
print('-' * 90)
for query in test_queries:
    qn = normalize_text(query)
    cm = gene_index.search(query, top_k=1)
    cm = cm[0] if cm and cm[0]['score'] >= 0.7 else None
    ww = []
    for rec in gene_index.records:
        for alias in rec.all_terms():
            s = whole_word_score(normalize_text(alias), qn)
            if s > 0:
                ww.append({'canonical_name': rec.canonical_name, 'score': s})
    ww.sort(key=lambda x: -x['score'])
    wm = ww[0] if ww else None
    changed = ' <-- FIXED' if cm and not wm else ''
    print(query[:52].ljust(54) + 'Cur=' + fmt(cm).ljust(20) + 'WW=' + fmt(wm) + changed)

print()
print('EntityIndex: Current vs Whole-word (regex \\b)')
print('-' * 90)
for query in test_queries:
    qn = normalize_text(query)
    cm = entity_index.search(query, top_k=1, entity_type='species')
    cm = cm[0] if cm and cm[0]['score'] >= 0.6 else None
    ww = []
    for rec in entity_index.records:
        if rec.entity_type != 'species':
            continue
        for alias in rec.all_terms():
            s = whole_word_score(normalize_text(alias), qn)
            if s > 0:
                ww.append({'canonical_name': rec.canonical_name, 'score': s})
    ww.sort(key=lambda x: -x['score'])
    wm = ww[0] if ww else None
    changed = ' <-- CHANGED' if (cm is None) != (wm is None) else ''
    print(query[:52].ljust(54) + 'Cur=' + fmt(cm).ljust(25) + 'WW=' + fmt(wm) + changed)
