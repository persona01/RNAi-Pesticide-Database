import subprocess, pathlib
root = pathlib.Path(r"D:\Profession\RNAi_Database\project\quasar-main")
for f in ["backend/services/tool_executor.py", "backend/database.py"]:
    result = subprocess.run(["git", "show", f"HEAD:{f}"], capture_output=True, cwd=str(root))
    if result.returncode == 0:
        (root / f).write_bytes(result.stdout)
        print(f"restored {f}: {len(result.stdout)} bytes")
    else:
        print(f"FAILED {f}: {result.stderr[:200]}")
