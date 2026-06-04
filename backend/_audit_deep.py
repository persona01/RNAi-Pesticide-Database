import re
import sys
sys.path.insert(0, '/app')

from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes._common import normalize_text

index = GeneIndex()

# Check specific problematic genes
problem_genes = ['CaN', 'Not', 'Y-g', 'ACE', 'Chi', 'tan']
print('=== Problematic gene details ===')
for gene_name in problem_genes:
    for record in index.records:
        if record.canonical_name == gene_name:
            print(f'{gene_name}: aliases={record.aliases}, tables={record.table_scope}')
            break

print()
print('=== All genes with normalized length <= 3 ===')
short_genes = {}
for record in index.records:
    norm = normalize_text(record.canonical_name)
    if len(norm) <= 3:
        short_genes.setdefault(norm, []).append(record.canonical_name)

for norm, originals in sorted(short_genes.items()):
    print(f'  {norm!r} -> {originals}')

print()
print('=== Substring matching: all genes that match inside common 4-6 letter words ===')
common_4_6 = [
    'data', 'gene', 'list', 'show', 'find', 'give', 'tell', 'help', 'want',
    'need', 'look', 'make', 'take', 'come', 'what', 'when', 'with', 'from',
    'this', 'that', 'they', 'been', 'have', 'will', 'more', 'some', 'than',
    'them', 'very', 'just', 'like', 'long', 'much', 'such', 'each', 'pull',
    'about', 'after', 'again', 'being', 'below', 'could', 'every', 'first',
    'found', 'great', 'house', 'large', 'learn', 'never', 'other', 'place',
    'plant', 'point', 'right', 'small', 'sound', 'spell', 'still', 'study',
    'their', 'there', 'these', 'thing', 'think', 'three', 'water', 'where',
    'which', 'world', 'would', 'write', 'query', 'search', 'result', 'table',
    'record', 'column', 'filter', 'value', 'number', 'count', 'total',
]

for record in index.records:
    norm = normalize_text(record.canonical_name)
    if len(norm) < 3:
        continue
    for word in common_4_6:
        if norm in word and norm != word:
            print(f'  gene {record.canonical_name!r} (norm: {norm!r}) matches inside {word!r}')
            break
