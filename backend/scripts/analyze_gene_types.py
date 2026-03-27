import sqlite3
import collections

db_path = 'rnai.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute('SELECT [Gene Type] FROM sigs')
rows = cursor.fetchall()

all_types = []
for row in rows:
    val = row[0]
    if val:
        # Split by comma or semicolon
        if ',' in val:
            parts = [p.strip() for p in val.split(',')]
        elif ';' in val:
            parts = [p.strip() for p in val.split(';')]
        else:
            parts = [val.strip()]
        
        all_types.extend(parts)

counter = collections.Counter(all_types)
sorted_types = sorted(counter.items(), key=lambda x: x[1], reverse=True)

with open('gene_type_report.txt', 'w', encoding='utf-8') as f:
    f.write(f"Total entries analyzed: {len(rows)}\n")
    f.write(f"Total unique Gene Type elements found: {len(counter)}\n\n")
    f.write("| Element | Count |\n")
    f.write("| --- | --- |\n")
    for t, c in sorted_types:
        f.write(f"| {t} | {c} |\n")

print(f"Report generated: gene_type_report.txt")
print(f"Unique count: {len(counter)}")
conn.close()
