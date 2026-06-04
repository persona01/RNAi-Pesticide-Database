import re
import sys
sys.path.insert(0, '/app')

from services.ai_indexes._common import normalize_text, tokenize
from services.ai_indexes.gene_index import GeneIndex

# Test different matching strategies
gene_index = GeneIndex()

# Current behavior (substring matching)
def current_match(alias_norm, query_norm):
    if len(alias_norm) >= 3 and (alias_norm in query_norm or query_norm in alias_norm):
        return 0.94 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.04
    return 0.0

# Option A: Whole-word regex matching
def whole_word_match(alias_norm, query_norm):
    if len(alias_norm) < 3:
        return 0.0
    pattern = r'\b' + re.escape(alias_norm) + r'\b'
    if re.search(pattern, query_norm):
        return 0.94 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.04
    return 0.0

# Option B: Token-based matching with stopwords
ENGLISH_STOPWORDS = {
    'can', 'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'had',
    'her', 'was', 'one', 'our', 'out', 'day', 'get', 'has', 'him', 'his',
    'how', 'its', 'may', 'new', 'now', 'old', 'see', 'way', 'who', 'did',
    'got', 'let', 'say', 'she', 'too', 'use', 'big', 'few', 'run', 'set',
    'try', 'ask', 'men', 'own', 'put', 'end', 'top', 'red', 'eye', 'sit',
    'do', 'is', 'it', 'be', 'we', 'he', 'me', 'my', 'no', 'so', 'up',
    'if', 'or', 'an', 'at', 'on', 'in', 'to', 'of', 'as', 'by',
    'what', 'when', 'how', 'with', 'from', 'this', 'that', 'they',
    'been', 'have', 'will', 'more', 'some', 'than', 'them', 'very',
    'just', 'like', 'long', 'much', 'such', 'each', 'pull', 'show',
    'find', 'give', 'tell', 'help', 'want', 'need', 'look', 'make',
    'take', 'come', 'data', 'gene', 'list', 'table', 'record',
}

def token_match(alias_norm, query_norm):
    if len(alias_norm) < 3:
        return 0.0
    if alias_norm in ENGLISH_STOPWORDS:
        return 0.0
    query_tokens = set(tokenize(query_norm))
    if alias_norm in query_tokens:
        return 0.94 + min(len(alias_norm), len(query_norm)) / max(len(alias_norm), len(query_norm)) * 0.04
    return 0.0

# Test queries
test_queries = [
    ('Can you pull up the SIGS data for Spodoptera exigua?', 'CaN'),
    ('Show me the target genes for Spodoptera exigua', 'CaN'),
    ('What genes are in the SIGS table?', 'CaN'),
    ('Find genes with high knockdown efficiency', 'CaN'),
    ('Do not show records', 'Not'),
    ('What is the default value?', 'def'),
    ('Show the error message', 'err'),
    ('What method was used?', 'met'),
    ('Give me the data for CaN gene', 'CaN'),
    ('Tell me about Spodoptera exigua', 'CaN'),
]

print(f'{"Query":<55} {"Gene":<6} {"Current":>8} {"WordReg":>8} {"Token":>8}')
print('-' * 90)
for query, gene_name in test_queries:
    query_norm = normalize_text(query)
    alias_norm = normalize_text(gene_name)
    
    c = current_match(alias_norm, query_norm)
    w = whole_word_match(alias_norm, query_norm)
    t = token_match(alias_norm, query_norm)
    
    print(f'{query:<55} {gene_name:<6} {c:>8.3f} {w:>8.3f} {t:>8.3f}')
