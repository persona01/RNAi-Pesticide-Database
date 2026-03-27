import sqlite3
import os
import json
from openai import OpenAI

def get_unique_species():
    db_path = 'rnai.db'
    tables = ['sigs', 'higs', 'migs', 'vigs', 'others']
    species = set()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    for table in tables:
        try:
            # Using double quotes for column name with space
            cursor.execute(f'SELECT DISTINCT "Target Pest" FROM {table}')
            rows = cursor.fetchall()
            for row in rows:
                if row[0]:
                    species.add(row[0].strip())
        except Exception as e:
            print(f"Error reading table {table}: {e}")
            
    conn.close()
    return sorted(list(species))

def translate_species(species_list):
    api_key = os.environ.get('DEEPSEEK_API_KEY')
    if not api_key:
        print("Error: DEEPSEEK_API_KEY not set.")
        return []
    
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com/v1")
    
    prompt = """You are a biological taxonomy expert. Translate the following list of insect/pest scientific names into Chinese. 
Return a JSON array of objects, where each object has 'english' and 'chinese' keys.
Example: [{"english": "Helicoverpa armigera", "chinese": "棉铃虫"}]"""
    
    batch_size = 50
    results = []
    
    for i in range(0, len(species_list), batch_size):
        batch = species_list[i:i+batch_size]
        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(batch)}
                ],
                # response_format={"type": "json_object"}, # Removing this to avoid issues if not supported
                temperature=0.1
            )
            content = response.choices[0].message.content
            # Clean possible markdown code blocks
            content = content.replace('```json', '').replace('```', '').strip()
            batch_results = json.loads(content)
            
            if isinstance(batch_results, dict):
                for key in batch_results:
                    if isinstance(batch_results[key], list):
                        results.extend(batch_results[key])
                        break
            else:
                results.extend(batch_results)
        except Exception as e:
            print(f"Error in translation batch {i}: {e}")
            
    return results

def save_as_markdown(mapping):
    output_path = '../public/RAGdictionary/pest_name_mapping.md'
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("# Species Name Mapping Dictionary (Chinese to English)\n\n")
        f.write("| 中文俗名/学名 | 数据库标准学名 (Target Pest) |\n")
        f.write("| --- | --- |\n")
        # Deduplicate results if any
        seen = set()
        for item in mapping:
            en = item.get('english', 'N/A')
            cn = item.get('chinese', 'N/A')
            if en not in seen:
                f.write(f"| {cn} | {en} |\n")
                seen.add(en)
    
    print(f"Saved {len(mapping)} mappings to {output_path}")

if __name__ == "__main__":
    print("Extracting unique species...")
    species = get_unique_species()
    print(f"Found {len(species)} unique species.")
    
    if not species:
        print("No species found.")
    else:
        print("Translating via DeepSeek...")
        mapping = translate_species(species)
        
        if mapping:
            save_as_markdown(mapping)
            print("Done.")
        else:
            print("Failed to generate mapping.")
