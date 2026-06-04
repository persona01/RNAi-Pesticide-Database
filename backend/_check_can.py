from database import get_db
conn = get_db()
rows = conn.execute('SELECT COUNT(*) as cnt FROM others WHERE "Target Gene" = %s', ['CaN']).fetchone()
print(f'others: {rows["cnt"]} rows with Target Gene = CaN')

rows = conn.execute('SELECT * FROM others WHERE "Target Gene" = %s LIMIT 3', ['CaN']).fetchall()
for r in rows:
    print(f'  Target Pest: {r["Target Pest"]}, Gene: {r["Target Gene"]}')
conn.close()
