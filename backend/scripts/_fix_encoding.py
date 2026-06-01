import pathlib
p = pathlib.Path(r"D:\Profession\RNAi_Database\project\quasar-main\backend\services\ai_service.py")
content = p.read_bytes()
print(f"size={len(content)}")
print(f"has_null_bytes={b'\x00' in content[:500]}")
# Try to find line 201
text = content.decode("utf-8", errors="replace")
lines = text.split("\n")
for i in range(195, min(210, len(lines))):
    print(f"L{i+1}: {lines[i]!r}")
