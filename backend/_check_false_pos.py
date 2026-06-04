from services.ai_indexes.gene_index import GeneIndex
from services.ai_indexes._common import normalize_text

index = GeneIndex()

# Common English words that might be falsely matched
common_words = [
    'can', 'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can', 'had', 'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his', 'how', 'its', 'may', 'new', 'now', 'old', 'see', 'way', 'who', 'did', 'got', 'let', 'say', 'she', 'too', 'use',
    'pull', 'show', 'list', 'find', 'give', 'tell', 'help', 'want', 'need', 'look', 'make', 'take', 'come', 'goes', 'went'
]

print('Common words that match genes:')
for word in common_words:
    results = index.search(f'Can you {word} the data?', top_k=1)
    if results and results[0]['score'] >= 0.7:
        print(f'  {word!r} -> {results[0]["canonical_name"]!r} (score: {results[0]["score"]})')
