import pandas as pd
import os

files = ['SIGS_update_1.csv', 'HIGS_update_1.csv', 'MIGS_update_1.csv', 'OTHERS_update_1.csv']
data_dir = 'outer_reference/data'

for f in files:
    path = os.path.join(data_dir, f)
    if os.path.exists(path):
        try:
            df = pd.read_csv(path, encoding='gb18030')
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding='utf-8-sig')
        print(f"{f}: {len(df)}")
    else:
        print(f"{f}: Not found")
