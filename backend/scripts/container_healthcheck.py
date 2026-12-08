"""Container readiness requires both the HTTP app and its database."""
import json
import os
from urllib.request import urlopen


def is_ready(port: int) -> bool:
    try:
        with urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=3) as response:
            health = json.loads(response.read(4096))
    except (OSError, ValueError):
        return False
    return (isinstance(health, dict)
            and health.get("status") == "healthy"
            and health.get("database") == "connected")


if __name__ == "__main__":
    raise SystemExit(0 if is_ready(int(os.environ.get("PORT") or "8000")) else 1)
