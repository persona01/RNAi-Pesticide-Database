import os
import sys
import json

# Add backend directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from services.ai_service import get_ai_response, classify_intent

def test_ai_queries():
    test_cases = [
        {
            "name": "HIGS Search Query (English)",
            "messages": [{"role": "user", "content": "Search for HIGS data targeting Myzus persicae"}]
        },
        {
            "name": "SIGS Search Query (Chinese)",
            "messages": [{"role": "user", "content": "查找棉铃虫的 SIGS 数据"}]
        },
        {
            "name": "SQL Statistics Query",
            "messages": [{"role": "user", "content": "How many records are in the MIGS database?"}]
        },
        {
            "name": "General QA Query",
            "messages": [{"role": "user", "content": "What is RNAi?"}]
        }
    ]

    for case in test_cases:
        print(f"\n--- Testing: {case['name']} ---")
        intent = classify_intent(case['messages'])
        print(f"Detected Intent: {intent}")
        
        response = get_ai_response(case['messages'])
        content = response['choices'][0]['message']['content']
        print(f"AI Response:\n{content}")

if __name__ == "__main__":
    # Check if API key is set
    from dotenv import load_dotenv
    load_dotenv()
    
    if not os.environ.get('DEEPSEEK_API_KEY'):
        print("Error: DEEPSEEK_API_KEY not found in environment.")
        sys.exit(1)
        
    test_ai_queries()
