import os
import requests
import json
import re
import copy

RAG_CONTEXT_CACHE = {}

def get_api_config():
    api_key = os.environ.get('DEEPSEEK_API_KEY', os.environ.get('OPENAI_API_KEY'))
    api_base = os.environ.get('DEEPSEEK_API_BASE', 'https://api.deepseek.com/v1')
    model = os.environ.get('DEEPSEEK_MODEL', 'deepseek-chat')
    return api_key, api_base, model

def call_llm(messages, temperature=0.7, require_json=False):
    api_key, api_base, model = get_api_config()
    if not api_key:
        raise ValueError("API Key not configured.")
        
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature
    }
    if require_json:
        payload["response_format"] = {"type": "json_object"}

    response = requests.post(
        f"{api_base}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=60
    )
    response.raise_for_status()
    return response.json()

def load_rag_file(filename):
    if filename in RAG_CONTEXT_CACHE:
        return RAG_CONTEXT_CACHE[filename]
        
    services_dir = os.path.dirname(os.path.abspath(__file__))
    backend_dir = os.path.dirname(services_dir)
    project_root = os.path.dirname(backend_dir)
    file_path = os.path.join(project_root, 'public', 'RAGdictionary', filename)
    
    if os.path.exists(file_path):
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Append Metadata for Source Tracing and chunk representation
            chunk = f"\n--- [KNOWLEDGE CHUNK SOURCE: {filename}] ---\n{content}\n"
            RAG_CONTEXT_CACHE[filename] = chunk
            return chunk
    print(f"Warning: RAG dictionary file not found at {file_path}")
    return ""

def get_sources_for_intent(intent):
    if intent == "ui_route":
        return ["text-to-structure.md", "pest_name_mapping.md"]
    if intent == "sql_generation":
        return ["text-to-SQL.md", "database_schema_mapping.md", "pest_name_mapping.md"]
    return ["database_schema_mapping.md", "text-to-structure.md"]

def extract_sql_from_content(content):
    if not content:
        return None

    code_block_match = re.search(r"```sql\s*\n([\s\S]*?)\n\s*```", content, re.IGNORECASE)
    if code_block_match:
        return code_block_match.group(1).strip()

    select_match = re.search(r"(?is)\bselect\b[\s\S]*", content)
    if select_match:
        return select_match.group(0).strip().rstrip("`")

    return None

def detect_search_mode(query):
    normalized = " ".join((query or "").strip().split())
    if not normalized:
        return "entity_query"

    word_count = len(normalized.split())
    char_count = len(normalized)

    long_sentence_markers = [
        " of ",
        " with ",
        " by ",
        " in ",
        " for ",
        " to ",
        " and ",
        " using ",
        " mediated",
        " interference",
        " interference by",
        " recombinant",
        " development",
        " dual effects",
    ]
    if char_count > 80 or word_count > 8:
        return "sentence_query"
    if any(marker in f" {normalized.lower()} " for marker in long_sentence_markers):
        return "sentence_query"
    return "entity_query"

def should_force_ui_route(text):
    normalized = " ".join((text or "").strip().split())
    if not normalized or normalized.endswith("?"):
        return False

    if detect_search_mode(normalized) != "sentence_query":
        return False

    scientific_markers = [
        "recombinant",
        "baculovirus",
        "interference",
        "rnai",
        "v-atpase",
        "fall armyworm",
        "spodoptera",
        "development",
        "mediated",
        "dual effects",
        "mediate",
    ]
    has_scientific_marker = any(marker in normalized.lower() for marker in scientific_markers)
    has_binomial = re.search(r"\b[A-Z][a-z]+\s+[a-z]+\b", normalized) is not None
    return has_scientific_marker or has_binomial

def extract_json_block(content):
    if not content:
        return None

    code_block_match = re.search(r"```json\s*\n([\s\S]*?)\n\s*```", content, re.IGNORECASE)
    if code_block_match:
        return code_block_match.group(1).strip()

    return None

def normalize_ui_route_intents(user_query, content):
    raw_json = extract_json_block(content)
    if not raw_json:
        return content, None

    try:
        intents = json.loads(raw_json)
    except Exception:
        return content, None

    if not isinstance(intents, list):
        return content, None

    normalized_query = " ".join((user_query or "").strip().split())
    search_mode = detect_search_mode(normalized_query)
    normalized_intents = []

    for item in intents:
        if not isinstance(item, dict):
            continue

        route = str(item.get("route", "")).strip()
        search = str(item.get("search", "")).strip()
        normalized_entity = str(item.get("normalized_entity", "")).strip()

        if not route:
            continue

        if search_mode == "sentence_query":
            search = normalized_query
        elif not search and normalized_entity:
            search = normalized_entity

        if not search:
            search = normalized_query

        normalized_intents.append({
            "route": route,
            "search": search,
            "normalized_entity": normalized_entity,
            "search_mode": search_mode,
            "original_query": normalized_query
        })

    if not normalized_intents:
        return content, None

    rewritten_content = "```json\n" + json.dumps(normalized_intents, ensure_ascii=False, indent=2) + "\n```"
    return rewritten_content, normalized_intents

def classify_intent(messages):
    """
    Classify user intent into: ui_route, sql_generation, chat_qa
    """
    last_raw_msg = messages[-1]['content']
    last_msg = last_raw_msg.lower()

    if should_force_ui_route(last_raw_msg):
        return "ui_route"
    
    # Keyword-based override for reliability
    route_keywords = ['search', 'show', 'find', 'lookup', 'sigs', 'higs', 'migs', 'vigs', 'others', '数据', '查找', '搜索']
    if any(k in last_msg for k in route_keywords):
        # Additional check to see if it's a simple 'how many' question (SQL)
        if any(sk in last_msg for sk in ['how many', 'count', '统计', '多少']):
            return "sql_generation"
        return "ui_route"

    sys_prompt = (
        "You are an intent classifier for the RNAi Pesticide Database AI Assistant.\n"
        "Analyze the user's latest message to determine their goal.\n"
        "CATEGORIES:\n"
        "1. 'ui_route': The user wants to SEE, SEARCH, or BROWSE specific data. Keywords: 'Search', 'Show', 'Find', 'Lookup', '数据', '查找', '搜索'. If a pest name or category (SIGS/HIGS/MIGS/VIGS/Others) is mentioned, it MUST be 'ui_route'.\n"
        "2. 'sql_generation': Analytical questions starting with 'How many...', 'Count...', 'Average...', 'Sum...'.\n"
        "3. 'chat_qa': Greetings, general RNAi knowledge (e.g. 'What is RNAi?'), or 'How to use...' non-search questions.\n\n"
        "EXAMPLES:\n"
        "- 'Search for HIGS data': {\"intent\": \"ui_route\", \"reasoning\": \"Explicit search request\"}\n"
        "- '查找棉铃虫': {\"intent\": \"ui_route\", \"reasoning\": \"Species search\"}\n"
        "- 'How many records?': {\"intent\": \"sql_generation\", \"reasoning\": \"Statistical count\"}\n"
        "- 'Hello': {\"intent\": \"chat_qa\", \"reasoning\": \"Greeting\"}\n\n"
        "Return EXCLUSIVELY a JSON object: {\"intent\": \"...\", \"reasoning\": \"...\"}"
    )
    
    classifier_messages = [
        {"role": "system", "content": sys_prompt}
    ]
    # Append the last up to 3 messages to give context
    classifier_messages.extend(messages[-3:])
    
    try:
        res = call_llm(classifier_messages, temperature=0.1, require_json=True)
        content = res['choices'][0]['message']['content']
        print(f"Raw Intent Response: {content}")
        data = json.loads(content)
        intent = data.get('intent', 'chat_qa').strip().lower()
        print(f"Reasoning: {data.get('reasoning')}")
        if intent not in ['ui_route', 'sql_generation', 'chat_qa']:
            intent = 'chat_qa'
        return intent
    except Exception as e:
        print(f"Intent classification failed: {e}. Falling back to chat_qa.")
        return "chat_qa"

def build_system_prompt(intent):
    """
    Build the specific system prompt and retrieve accurate chunks based on intent.
    """
    context = ""
    prompt = ""
    
    if intent == "ui_route":
        context += load_rag_file("text-to-structure.md")
        context += load_rag_file("pest_name_mapping.md")
        prompt = (
            "You are a UI Routing Assistant for the RNAi Pesticide Database.\n"
            "Your task is to convert the user's search query into a specific JSON route array.\n"
            "DO NOT answer in natural language. DO NOT provide SQL.\n"
            "You MUST output ONLY a JSON code block matching the exact structure from the knowledge base.\n"
            "Preserve the user's original long sentence in the `search` field when the input is a title or description.\n"
            "Do not shorten a long query to only a species name.\n"
            "Use `normalized_entity` only for the standardized organism or keyword form.\n"
            "Set `search_mode` to `sentence_query` for long title-like input, and `entity_query` for short entity-only input.\n"
            "VALID ROUTES: 'sigs', 'higs', 'migs', 'vigs', 'potential-target-genes' (use 'potential-target-genes' for 'others' or non-specific methods).\n"
            "Example valid JSON output:\n"
            "```json\n"
            "[\n"
            "  { \"route\": \"higs\", \"search\": \"Myzus persicae\", \"normalized_entity\": \"Myzus persicae\", \"search_mode\": \"entity_query\" }\n"
            "]\n"
            "```\n"
            "If the user query is in Chinese, translate the species or keyword into `normalized_entity`, but keep the full original long sentence in `search` when the input is title-like.\n"
            "Use the knowledge base below to understand how to map terms to routes.\n"
            f"\n### KNOWLEDGE BASE ###\n{context}"
        )
        
    elif intent == "sql_generation":
        context += load_rag_file("text-to-SQL.md")
        context += load_rag_file("database_schema_mapping.md")
        context += load_rag_file("pest_name_mapping.md")
        prompt = (
            "You are an SQL Generation Assistant for the RNAi Pesticide Database SQLite database.\n"
            "Your task is to write accurate SQL queries based on the user's analytical question.\n"
            "You MUST output the SQL query inside a ```sql code block.\n"
            "Before writing SQL, analyze the request. If it's ambiguous, explain your assumptions.\n"
            "Ensure queries are safe (SELECT only) and strictly follow the database schema provided in the KB.\n"
            f"\n### KNOWLEDGE BASE ###\n{context}"
        )
        
    else: # chat_qa
        context += load_rag_file("database_schema_mapping.md")
        context += load_rag_file("text-to-structure.md")
        prompt = (
            "You are a professional AI Knowledge Assistant for the RNAi Pesticide Database.\n"
            "Your task is to answer user questions about RNAi concepts, how to use the database platform, or explain the database structure.\n"
            "CRITICAL INSTRUCTION: Since you are a RAG system, you MUST ALWAYS suffix your final answer with the exact source files you used from the Knowledge Base (e.g., '来源: [database_schema_mapping.md]').\n"
            "If the answer is not in the knowledge base, state that clearly and suggest what you can answer.\n"
            f"\n### KNOWLEDGE BASE ###\n{context}"
        )
        
    return prompt

def get_ai_response(messages):
    """
    【模块 3：传递与答复】
    通过 Intent Router -> Knowledge Retrieval -> Specific Generation 架构处理请求
    """
    api_key, _, _ = get_api_config()
    if not api_key:
        content = "Hello! Please configure `DEEPSEEK_API_KEY` or `OPENAI_API_KEY` in the backend to enable AI responses."
        return {
            "intent": "chat_qa",
            "mode": "chat_qa",
            "content": content,
            "sources": [],
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": content
                }
            }]
        }
        
    # 1. Intent Classification
    intent = classify_intent(messages)
    print(f"-> Detected Intent: {intent}")
    
    # 2. Retrieval & Prompt Building
    system_content = build_system_prompt(intent)
    
    system_prompt = {
        "role": "system",
        "content": system_content
    }
    
    llm_messages = [system_prompt] + messages
    
    # 3. Generation
    try:
        # Use lower temperature for deterministic tasks like UI route and SQL mapping
        temp = 0.1 if intent in ["ui_route", "sql_generation"] else 0.7
        res = call_llm(llm_messages, temperature=temp)
        content = res['choices'][0]['message']['content']
        normalized_intents = None
        if intent == "ui_route":
            content, normalized_intents = normalize_ui_route_intents(messages[-1]['content'], content)
        payload = {
            "intent": intent,
            "mode": intent,
            "content": content,
            "sources": get_sources_for_intent(intent),
            "choices": res.get("choices", [])
        }
        if normalized_intents is not None:
            payload["route_intents"] = normalized_intents
            if payload["choices"]:
                payload["choices"][0]["message"]["content"] = content
        if intent == "sql_generation":
            payload["sql_query"] = extract_sql_from_content(content)
        return payload
    except Exception as e:
        raise Exception(f"AI Service Error: {str(e)}")
