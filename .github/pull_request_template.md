## What changes and why

## Checks

- [ ] `ruff check . && ruff format --check . && mypy && pytest` passes
- [ ] New logic has a test, and a fault in `tools/faults.py` that the test notices
- [ ] It still writes nothing, opens no connection and runs nothing from the environment
