import pandas as pd
import re
import os

# 路径配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# zoteroData.csv 位于 backend 目录
CSV_PATH_ZOTERO = os.path.join(BASE_DIR, 'zoteroData.csv')
# missing_references.txt 位于 backend 目录
TXT_PATH_MISSING = os.path.join(BASE_DIR, 'missing_references.txt')
# 输出文件
OUTPUT_PATH = os.path.join(BASE_DIR, 'new_missing_references.txt')

def normalize_ref(text):
    if pd.isna(text) or not isinstance(text, str):
        return ""
    # 保持与 update_doi.py 一致的清洗逻辑
    text = re.sub(r'<i>', '', text, flags=re.IGNORECASE)
    return re.sub(r'[^a-z0-9]', '', text.lower())[:25]

def main():
    print(f"Loading Zotero Data: {CSV_PATH_ZOTERO}")
    try:
        df_zotero = pd.read_csv(CSV_PATH_ZOTERO, encoding='utf-8')
    except Exception:
        df_zotero = pd.read_csv(CSV_PATH_ZOTERO, encoding='gb18030')
    
    # 构建 Zotero 的标准化集合
    zotero_set = set(df_zotero['Title'].apply(normalize_ref).unique())
    print(f"Loaded {len(zotero_set)} unique normalized titles from Zotero.")

    print(f"Reading Missing References: {TXT_PATH_MISSING}")
    if not os.path.exists(TXT_PATH_MISSING):
        print("Error: missing_references.txt not found!")
        return

    with open(TXT_PATH_MISSING, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # 过滤掉前两行说明文字，并去除空白符
    original_missing = [line.strip() for line in lines[2:] if line.strip()]
    
    new_missing = []
    match_count = 0

    for ref in original_missing:
        norm = normalize_ref(ref)
        if norm in zotero_set:
            match_count += 1
        else:
            new_missing.append(ref)

    print(f"Matched {match_count} references in Zotero.")
    print(f"Still missing {len(new_missing)} references. Exporting to {OUTPUT_PATH}")

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(f"此文件列出了在 zoteroData.csv 中也无法找到匹配的 Reference (剩余 {len(new_missing)} 条)：\n\n")
        idx = 1
        for ref in new_missing:
            f.write(f"{ref}\n")
            idx += 1

    print("Done!")

if __name__ == '__main__':
    main()