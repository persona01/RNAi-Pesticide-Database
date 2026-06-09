import json
import sys
sys.path.insert(0, '/app')

from services.ai_service import get_ai_response_stream

messages = [{'role': 'user', 'content': 'Can you pull up the SIGS data for Spodoptera exigua?'}]
result = None
for event in get_ai_response_stream(messages):
    if event.get("type") == "result":
        result = event.get("data")

print('=== RESPONSE ===')
print('Intent:', result.get('intent'))
print('Mode:', result.get('mode'))
answer = result.get('answer', '')
print('Answer:', answer[:300])
print()

metadata = result.get('metadata', {})
print('Metadata:')
print('  row_count:', metadata.get('row_count'))
print('  tables:', metadata.get('tables'))
print('  answer_mode:', metadata.get('answer_mode'))
print()

sql = result.get('sql_query', '')
if sql:
    print('SQL:', sql)
print()

sr = result.get('sql_result')
if sr:
    print('SQL Result:')
    print('  columns:', sr.get('columns'))
    print('  row_count:', sr.get('row_count'))
