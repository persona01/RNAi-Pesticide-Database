import pathlib, sys
p = pathlib.Path(r"D:\Profession\RNAi_Database\project\quasar-main\backend\services\ai_service.py")
text = p.read_text(encoding="utf-8", errors="replace")
lines = text.split("\n")
for i in range(195, min(210, len(lines))):
    safe = lines[i].encode("ascii", "replace").decode("ascii")
    sys.stdout.write(f"L{i+1}: {safe}\n")
