import sqlite3

def check_counts():
    db_path = 'rnai.db'
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    tables = ['sigs', 'higs', 'migs', 'others']
    with open('db_status.txt', 'w', encoding='utf-8') as f:
        f.write("TABLE_NAME | COUNT | LAST_ID\n")
        f.write("-" * 40 + "\n")
        for t in tables:
            try:
                c.execute(f"SELECT COUNT(*) FROM {t}")
                count = c.fetchone()[0]
                c.execute(f"SELECT ID FROM {t} ORDER BY row_id DESC LIMIT 1")
                last_id_row = c.fetchone()
                last_id = last_id_row[0] if last_id_row else "None"
                f.write(f"{t:10} | {count:5} | {last_id}\n")
            except Exception as e:
                f.write(f"Error checking {t}: {e}\n")
    conn.close()

if __name__ == "__main__":
    check_counts()
