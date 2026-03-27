import sqlite3, json

conn = sqlite3.connect('rnai.db')
cursor = conn.cursor()

tables = ['sigs', 'higs', 'migs', 'vigs', 'others']
result = {}

for table in tables:
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    count = cursor.fetchone()[0]
    
    # Get distinct values for key categorical columns
    key_cols = {
        'sigs': ['Pest Order', 'Target Pest', 'Gene Type', 'Target Gene', 'Pest Developmental Stage', 'RNA Type', 'Experimental Environment', 'Knockdown Efficiency', 'Phenotype', 'Delivery Material'],
        'higs': ['Pest Order', 'Target Pest', 'Transgenic Plant', 'Transformation Method', 'Target Gene', 'Gene Type', 'Expression System', 'Knockdown Efficiency', 'Phenotype'],
        'migs': ['Pest Order', 'Target Pest', 'Microbe', 'Microbe Category', 'Target Gene', 'Gene Type', 'Application Method', 'Knockdown Efficiency', 'Phenotype'],
        'vigs': ['Pest Order', 'Target Pest', 'Virus', 'Target Gene', 'Gene Type', 'Application Method', 'Knockdown Efficiency', 'Phenotype'],
        'others': ['Pest Order', 'Target Pest', 'Target Gene', 'Gene Type', 'Application Method', 'Knockdown Efficiency', 'Phenotype', 'Delivery Material']
    }
    
    col_data = {}
    for col in key_cols[table]:
        try:
            cursor.execute(f'SELECT DISTINCT "{col}" FROM {table} WHERE "{col}" IS NOT NULL AND "{col}" != "" LIMIT 15')
            vals = [r[0] for r in cursor.fetchall()]
            col_data[col] = vals
        except:
            col_data[col] = []
    
    result[table] = {'count': count, 'sample_values': col_data}

with open('db_analysis.json', 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print("Done")
conn.close()
