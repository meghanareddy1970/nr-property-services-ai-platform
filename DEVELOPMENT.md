# NR Property Services - Development Guide

This guide details the conventions, rules, and safety mechanisms for database management, testing, and debugging.

## Database Management & Safety Safeguards

### 1. Production Database
The production SQLite database is located at the project root as `bookings.db`.
* **Important**: To protect real client bookings, this database must never be deleted, unlinked, or overwritten during automated tests or manual debugging sessions.

### 2. Safeguard Mechanism
We have implemented a safeguard function `enforce_db_safety(db_path: Path)` in [app/tools.py](file:///Users/meghana/AI_Roadmap_Project/everhome-experts/app/tools.py).
* This check determines if the target database path points to `bookings.db` at the project root.
* If it is the production database, the code checks the execution context. If it detects it is running in a **standalone debug script** (not inside `pytest` or a standard web server `uvicorn`), it will block execution and exit with a clear error message.
* **To bypass this check during manual database maintenance, set the environment variable `FORCE_PROD_DB=1`**:
  ```bash
  FORCE_PROD_DB=1 uv run python script.py
  ```

---

## Testing Rules

1. **Isolation**: Tests must never write to or read from the production database.
2. **Setup**: Every pytest file that interacts with database tools must use an `autouse` fixture that monkeypatches the current working directory (`CWD`) to a temporary directory (`tmp_path`). This guarantees that `Path("bookings.db")` references a path inside the temporary directory.
   ```python
   @pytest.fixture(autouse=True)
   def setup_temp_dir(tmp_path, monkeypatch):
       # Change CWD to the temporary directory to isolate test database files
       monkeypatch.chdir(tmp_path)
   ```
3. **Execution**: Run all tests via pytest:
   ```bash
   uv run pytest tests/unit tests/integration
   ```

---

## Debugging Rules

When writing one-off/standalone diagnostic scripts or running inline Python snippets:
1. **Never** hardcode deletion commands such as `Path("bookings.db").unlink()` or `os.remove("bookings.db")` in scripts running at the project root.
2. **Always** use either:
   - `tempfile.TemporaryDirectory()`, or
   - `pytest`'s `tmp_path` (inside tests), or
   - A dedicated temporary database file name (like `temp_debug.db`) to perform write operations.
3. If you absolutely need to modify the production database via a standalone Python script, prefix the command execution with `FORCE_PROD_DB=1`.
