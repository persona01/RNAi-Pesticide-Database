import os
import json

def load_schema_registry():
    # Find config/schema_registry.json based on current file location
    current_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(os.path.dirname(current_dir), 'config', 'schema_registry.json')
    if os.path.exists(config_path):
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    print(f"Warning: Could not find schema_registry at {config_path}")
    return {"base_fields": {}, "specific_fields": {}}

_REGISTRY = load_schema_registry()

def map_extracted_to_db(category, extracted_record, new_id):
    """
    将 LLM 提取的字典映射为数据库表字段。
    读取集中式的 schema_registry 从而避免硬编码和数据漂移。
    """
    db_record = {}
    
    # 1. 应用基础映射
    base_fields = _REGISTRY.get("base_fields", {})
    for ex_key, info in base_fields.items():
        if ex_key in extracted_record:
            db_record[info["db_column"]] = extracted_record[ex_key]
            
    # 2. 应用专属映射
    specific_fields = _REGISTRY.get("specific_fields", {}).get(category, {})
    for ex_key, info in specific_fields.items():
        if ex_key in extracted_record:
            db_record[info["db_column"]] = extracted_record[ex_key]
                
    # 3. 设置生成的自定义 ID
    db_record["ID"] = new_id
        
    return db_record
