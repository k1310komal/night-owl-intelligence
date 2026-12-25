#!/usr/bin/env python3
"""Safe stdin/stdout JSON bridge for the Node/Express AI Assistant backend.

Reads a JSON payload from stdin and writes a JSON response to stdout.
Never interpolates user input into shell commands.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_assistant import ZipptoAIAssistant  # noqa: E402
from src.sql_safety import SQLValidationError  # noqa: E402


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON request: {exc}"}))
        return

    mode = payload.get("mode", "ask")
    assistant = ZipptoAIAssistant(root_dir=ROOT)

    try:
        if mode == "schema":
            print(json.dumps({"ok": True, "schema": assistant.get_schema_info()}))
        elif mode == "exec-sql":
            sql = str(payload.get("sql", ""))
            res = assistant.run_safe_sql(sql)
            print(json.dumps({"ok": True, "result": res}))
        elif mode == "rag":
            query = str(payload.get("query", ""))
            hits = assistant.rag.retrieve(query, top_k=int(payload.get("top_k", 4)))
            print(json.dumps({"ok": True, "chunks": hits, "stats": assistant.rag.stats()}))
        elif mode == "ask":
            question = str(payload.get("question", ""))
            context_state = payload.get("context_state") or {}
            result = assistant.ask(question, context_state=context_state)
            print(json.dumps({"ok": True, "response": result}))
        else:
            print(json.dumps({"ok": False, "error": f"Unsupported mode: {mode}"}))
    except SQLValidationError as exc:
        print(json.dumps({"ok": False, "error": str(exc), "error_type": "validation"}))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc), "error_type": "runtime"}))


if __name__ == "__main__":
    main()
