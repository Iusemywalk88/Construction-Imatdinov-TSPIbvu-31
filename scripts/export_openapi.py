import json
import sys
from pathlib import Path

from app.api.main import app

DEFAULT_TARGET = Path("docs/api/openapi.json")


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    text = json.dumps(schema, ensure_ascii=False, indent=2) + "\n"
    target.write_bytes(text.encode("utf-8"))
    print(f"OpenAPI {schema.get('openapi')} -> {target}")


if __name__ == "__main__":
    main()
