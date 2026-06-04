import re
import sys
sys.path.insert(0, '/app')

from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes.entity_index import EntityIndex
from services.ai_indexes.value_index import ValueIndex
from services.ai_indexes._common import normalize_text

print('=' * 70)
print('AUDIT 1: GeneIndex - substring matching')
print('=' * 70)

gene_index = GeneIndex()
gene_map = {}
for record in gene_index.records:
    norm = normalize_text(record.canonical_name)
    if norm:
        gene_map.setdefault(norm, []).append(record.canonical_name)

common_words_3 = ['can', 'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'had',
    'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his',
    'how', 'its', 'may', 'new', 'now', 'old', 'see', 'way', 'who', 'did',
    'got', 'let', 'say', 'she', 'too', 'use', 'big', 'few', 'run', 'set',
    'try', 'ask', 'men', 'own', 'put', 'end', 'top', 'red', 'eye', 'sit']

common_words_4 = ['data', 'gene', 'list', 'show', 'find', 'give', 'tell', 'help', 'want',
    'need', 'look', 'make', 'take', 'come', 'what', 'when', 'with', 'from',
    'this', 'that', 'they', 'been', 'have', 'will', 'more', 'some', 'than',
    'them', 'very', 'just', 'like', 'long', 'much', 'such', 'each', 'pull']

print('\nGenes that ARE common 3-letter English words:')
for word in common_words_3:
    if word in gene_map:
        print(f'  {word!r} -> {gene_map[word]}')

print('\nGenes that ARE common 4-letter English words:')
for word in common_words_4:
    if word in gene_map:
        print(f'  {word!r} -> {gene_map[word]}')

print('\n' + '=' * 70)
print('AUDIT 2: EntityIndex (pest/species) - substring matching')
print('=' * 70)

entity_index = EntityIndex()
print(f'Total entity records: {len(entity_index.records)}')

# Check for short species aliases
print('\nSpecies aliases with length <= 4:')
for record in entity_index.records:
    for alias in record.all_terms():
        norm = normalize_text(alias)
        if len(norm) <= 4 and len(norm) >= 2:
            print(f'  {alias!r} (norm: {norm!r}) -> {record.canonical_name}')

# Test common query patterns
test_queries = [
    'Can you pull up the SIGS data for Spodoptera exigua?',
    'Show me the target genes for Spodoptera exigua',
    'What genes are in the SIGS table?',
    'List all records for Spodoptera exigua',
    'Find genes with high knockdown efficiency',
    'How many genes are in the database?',
    'Give me the data for CaN gene',
    'Tell me about Spodoptera exigua',
    'I want to see the gene list',
    'Please show me the results',
    'What is the knockdown efficiency?',
    'Show me dsRNA data',
    'List all high efficiency records',
]

print('\nEntity matches for common queries:')
for query in test_queries:
    results = entity_index.search(query, top_k=2)
    if results:
        matches = [(r['canonical_name'], r['score'], r['matched_alias'], r['entity_type']) for r in results if r['score'] >= 0.6]
        if matches:
            print(f'  Query: {query!r}')
            for name, score, alias, etype in matches:
                print(f'    -> {name!r} (score: {score}, alias: {alias!r}, type: {etype})')

print('\n' + '=' * 70)
print('AUDIT 3: ValueIndex - substring matching')
print('=' * 70)

value_index = ValueIndex()
print(f'Total value records: {len(value_index.records)}')

# Check for short value aliases
print('\nValue aliases with length <= 3:')
for record in value_index.records:
    for alias in record.all_terms():
        norm = normalize_text(alias)
        if len(norm) <= 3 and len(norm) >= 1:
            print(f'  {alias!r} (norm: {norm!r}) -> column={record.column}, value={record.canonical_value}')

print('\nValue matches for common queries:')
for query in test_queries:
    results = value_index.search(query, top_k=2)
    if results:
        matches = [(r['canonical_value'], r['score'], r['matched_alias'], r['column']) for r in results if r['score'] >= 0.6]
        if matches:
            print(f'  Query: {query!r}')
            for val, score, alias, col in matches:
                print(f'    -> {val!r} (score: {score}, alias: {alias!r}, column: {col})')
