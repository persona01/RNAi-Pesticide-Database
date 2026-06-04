from services.ai_indexes._common import normalize_text, tokenize

# Test tokenization of various inputs
tests = [
    'Can you pull up the SIGS data for Spodoptera exigua?',
    'Show me the target genes for Spodoptera exigua',
    'What genes are in the SIGS table?',
    'Find genes with high knockdown efficiency',
    'Can you pull up the SIGS data for Spodoptera exigua?',
    'Do not show records',
    'What is the default value?',
    'Show the error message',
    'What method was used?',
    'Important note about genes',
]

for q in tests:
    norm = normalize_text(q)
    tokens = tokenize(q)
    print(f'Query: {q!r}')
    print(f'  normalized: {norm!r}')
    print(f'  tokens: {tokens}')
    print()
