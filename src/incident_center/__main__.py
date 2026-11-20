"""`uv run python -m incident_center`: a setup check (step 0.1).

It proves three things before any agent exists:
  1. the package is installed in .venv (the import works),
  2. dependencies came from the lock file (python-dotenv imports),
  3. the API key is reachable from .env, without ever printing it.
"""

import os

# load_dotenv copies the lines of .env into os.environ. It does not overwrite variables
# already set in the shell, so a key exported in the terminal wins over the file.
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    # Only report whether the key exists. Secrets never go to stdout, logs or traces
    # (class 5 will apply the same idea to personal data in logs).
    has_key = bool(os.getenv("OPENAI_API_KEY"))
    print(f"incident_center ok. OPENAI_API_KEY set: {'yes' if has_key else 'no (copy .env.example to .env)'}")


if __name__ == "__main__":
    main()
