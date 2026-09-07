# Tests

`backend/` contains the Python unit and contract tests for the Flask services, AI Reader, and AI Assistant.

The PDF fixtures and frozen evaluation outputs remain under `test/` for compatibility with historical manifests. They are data, not executable tests.

Examples:

```text
python -m pytest -q tests/backend
python -m unittest discover -s tests/backend -p "test_*.py"
```
