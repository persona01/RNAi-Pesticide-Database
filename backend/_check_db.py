from database import get_db
conn = get_db()
for table in ['sigs', 'migs', 'others', 'higs', 'vigs']:
    rows = conn.execute(f'SELECT COUNT(*) as cnt FROM "{table}" WHERE "Target Pest" = %s', ['Spodoptera exigua']).fetchone()
    print(f'{table}: {rows["cnt"]} rows with Target Pest = Spodoptera exigua')
# Also check with LIKE
for table in ['sigs', 'migs', 'others']:
    rows = conn.execute(f'SELECT COUNT(*) as cnt FROM "{table}" WHERE "Target Pest" LIKE %s', ['%Spodoptera%']).fetchone()
    print(f'{table}: {rows["cnt"]} rows with Target Pest LIKE %Spodoptera%')
conn.close()
