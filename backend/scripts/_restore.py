import subprocess, pathlib
result = subprocess.run(
    ["git", "show", "HEAD:backend/services/ai_service.py"],
    capture_output=True, cwd=r"D:\Profession\RNAi_Database\project\quasar-main"
)
if result.returncode == 0:
    p = pathlib.Path(r"D:\Profession\RNAi_Database\project\quasar-main\backend\services\ai_service.py")
    p.write_bytes(result.stdout)
    print(f"restored {len(result.stdout)} bytes")
else:
    print(f"git failed: {result.stderr.decode('utf-8', errors='replace')[:200]}")
