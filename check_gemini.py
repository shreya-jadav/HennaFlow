"""One-time setup check for the Gemini free-tier key. Never prints the key.

Usage:  .venv/bin/python check_gemini.py
Makes ONE model-list request and ONE extraction request with a SYNTHETIC message.
"""

import os
import sys
import tomllib
from pathlib import Path

import extraction as ex

SECRETS = Path(__file__).with_name(".streamlit") / "secrets.toml"
SYNTHETIC = ("Hi! I'm Test Customer. Birthday party in McKinney on December 19 from 2-4 PM, about 15 guests, "
             "simple designs. My number is (469) 555-0199. How much would you charge?")


def load():
    key, model = os.environ.get("GEMINI_API_KEY"), os.environ.get("GEMINI_MODEL")
    if SECRETS.exists():
        data = tomllib.loads(SECRETS.read_text())
        key, model = key or data.get("GEMINI_API_KEY"), model or data.get("GEMINI_MODEL")
    return key, model or ex.DEFAULT_MODEL


def main() -> int:
    key, model = load()
    if not key or key.startswith("paste-your"):
        print("No API key found. Create .streamlit/secrets.toml (see secrets.toml.example).")
        return 1
    print(f"Key found (length {len(key)}, not shown). Model to use: {model}")

    from google import genai
    client = genai.Client(api_key=key)
    try:
        names = sorted(m.name.removeprefix("models/") for m in client.models.list()
                       if "generateContent" in (m.supported_actions or []) and "gemini" in m.name)
    except Exception as err:  # noqa: BLE001
        print(f"Could not list models: {type(err).__name__} (code {getattr(err, 'code', '?')})")
        return 1
    print("Gemini models available to this key:", ", ".join(n for n in names if "flash" in n) or names)
    if model not in names:
        print(f"WARNING: '{model}' is not in the list above — choose one and set GEMINI_MODEL in secrets.toml.")

    print("Running one synthetic extraction…")
    try:
        raw = ex._gemini_caller(key, model)(ex.build_prompt(SYNTHETIC))
        res = ex.validate_output(raw, SYNTHETIC)
    except Exception as err:  # noqa: BLE001
        print(f"Extraction failed: {type(err).__name__} (code {getattr(err, 'code', '?')}) — {ex._categorize(err)[1]}")
        return 1
    for k, v in res.fields.items():
        if v not in (None, ""):
            print(f"  {k}: {v}")
    print("  flagged for review:", res.needs_review or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
