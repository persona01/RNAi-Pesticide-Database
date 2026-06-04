import re
import sys
sys.path.insert(0, '/app')

from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes._common import normalize_text

index = GeneIndex()

# 1. Get all unique gene names and their normalized forms
gene_map = {}  # normalized -> original
for record in index.records:
    norm = normalize_text(record.canonical_name)
    if norm:
        gene_map.setdefault(norm, []).append(record.canonical_name)

print(f'Total unique genes (normalized): {len(gene_map)}')
print()

# 2. Common English words (3-6 letters) that might match
common_words = [
    # 3-letter words
    'can', 'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'had',
    'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his',
    'how', 'its', 'may', 'new', 'now', 'old', 'see', 'way', 'who', 'did',
    'got', 'let', 'say', 'she', 'too', 'use', 'big', 'few', 'run', 'set',
    'try', 'ask', 'men', 'own', 'put', 'end', 'top', 'red', 'eye', 'sit',
    # 4-letter words
    'data', 'gene', 'list', 'show', 'find', 'give', 'tell', 'help', 'want',
    'need', 'look', 'make', 'take', 'come', 'what', 'when', 'how', 'with',
    'from', 'this', 'that', 'they', 'been', 'have', 'will', 'more', 'some',
    'than', 'them', 'very', 'just', 'like', 'long', 'much', 'such', 'each',
    # 5-letter words
    'about', 'after', 'again', 'being', 'below', 'could', 'every', 'first',
    'found', 'great', 'house', 'large', 'learn', 'never', 'other', 'place',
    'plant', 'point', 'right', 'small', 'sound', 'spell', 'still', 'study',
    'their', 'there', 'these', 'thing', 'think', 'three', 'water', 'where',
    'which', 'world', 'would', 'write',
    # 6-letter words
    'around', 'before', 'change', 'during', 'family', 'follow', 'important',
    'number', 'people', 'should', 'system', 'always', 'animal', 'answer',
    'become', 'before', 'between', 'change', 'children', 'course', 'during',
]

# 3. Common query patterns
query_patterns = [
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
]

print('=' * 60)
print('PART 1: Gene names that are common English words')
print('=' * 60)
for word in common_words:
    if word in gene_map:
        print(f'  {word!r} -> genes: {gene_map[word]}')

print()
print('=' * 60)
print('PART 2: Gene names that are substrings of common words')
print('=' * 60)
# Find genes that are substrings of common words
for norm, originals in sorted(gene_map.items()):
    if len(norm) < 3:
        continue
    for word in common_words:
        if norm in word and norm != word:
            print(f'  gene {norm!r} ({originals[0]}) is substring of word {word!r}')
            break

print()
print('=' * 60)
print('PART 3: Common query patterns that match genes')
print('=' * 60)
for query in query_patterns:
    results = index.search(query, top_k=3)
    if results:
        matches = [(r['canonical_name'], r['score'], r['matched_alias']) for r in results if r['score'] >= 0.7]
        if matches:
            print(f'  Query: {query!r}')
            for name, score, alias in matches:
                print(f'    -> {name!r} (score: {score}, alias: {alias!r})')
            print()
