import pandas as pd
import os

def smart_read_csv(file_path, **kwargs):
    """
    Robustly reads a CSV file by trying multiple encodings (UTF-8-SIG then GB18030).
    UTF-8-SIG handles both standard UTF-8 and UTF-8 with BOM.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"CSV file not found: {file_path}")

    try:
        # Try UTF-8-SIG first (strict check for most modern files)
        df = pd.read_csv(file_path, encoding='utf-8-sig', **kwargs)
    except (UnicodeDecodeError, TypeError):
        try:
            # Fallback to GB18030 (standard for Chinese Excel exports)
            df = pd.read_csv(file_path, encoding='gb18030', **kwargs)
        except UnicodeDecodeError as e:
            raise UnicodeDecodeError(
                e.encoding, e.object, e.start, e.end, 
                f"Failed to decode {file_path} with both UTF-8-SIG and GB18030. "
                "Please check the file encoding."
            )

    # Clean up column names (strip whitespace and remove BOM artifacts if any)
    df.columns = [str(col).strip().replace('\ufeff', '') for col in df.columns]
    
    return df
