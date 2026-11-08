"""Print paper 1's extraction verbatim: every field, position and outcome, in English."""
import hashlib
import json

path = "output/paper_extraction_v7/1.json"
raw = open(path, "rb").read()
data = json.loads(raw.decode("utf-8"))

print("file:", path)
print("sha256:", hashlib.sha256(raw).hexdigest())
print("prompt_version:", data.get("prompt_version"))
print("records:", len(data.get("records") or []),
      "| display_records:", len(data.get("display_records") or []))
print()

for index, record in enumerate(data.get("records") or []):
    print(f"===== record {index} =====")
    print("fields:")
    for name, value in (record.get("fields") or {}).items():
        print(f"  {name}: {value}")
    print("positions:")
    for name, value in (record.get("positions") or {}).items():
        print(f"  {name}: {value}")
    print("outcomes:")
    for outcome in record.get("outcomes") or []:
        print(f"  field={outcome.get('field')} label={outcome.get('label')!r} "
              f"status={outcome.get('status')}")
        print(f"    text: {outcome.get('text')}")
        print(f"    position: {outcome.get('position')}")
    print()

print("===== mixed / unattached =====")
print("mixed entries:",
      [row.get("mixed") for row in data.get("display_records") or [] if row.get("mixed")])
print("unattached:", data.get("unattached"))
