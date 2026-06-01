import sys
sys.path.insert(0, "backend")
from database import get_db
conn = get_db()
rows = conn.execute(
    "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name"
).fetchall()
for r in rows:
    print(r[0])
conn.close()
