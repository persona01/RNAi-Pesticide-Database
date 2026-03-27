import sqlite3

def verify():
    conn = sqlite3.connect('rnai.db')
    c = conn.cursor()
    
    # Check MIGS
    c.execute("SELECT * FROM migs WHERE Microbe LIKE '%Metarhizium anisopliae%'")
    migs_result = c.fetchall()
    print(f"MIGS Metarhizium records: {len(migs_result)}")
    if migs_result:
        print(f"  First result ID: {migs_result[0][1]}") # ID is at index 1
        
    # Check HIGS
    c.execute("SELECT * FROM higs WHERE `Transgenic Plant` LIKE '%Oryza sativa%'")
    higs_result = c.fetchall()
    print(f"HIGS Oryza records: {len(higs_result)}")
    if higs_result:
        print(f"  First result ID: {higs_result[0][1]}")
    
    # Check total counts
    tables = ['sigs', 'higs', 'migs', 'others']
    for t in tables:
        c.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"{t} total: {c.fetchone()[0]}")
        
    conn.close()

if __name__ == "__main__":
    verify()
