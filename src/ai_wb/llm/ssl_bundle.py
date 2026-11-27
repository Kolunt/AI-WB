from __future__ import annotations

import os
from pathlib import Path


def httpx_verify() -> str | bool:
    """CA bundle for httpx (GigaChat / Russian TLS). Env vars, then Docker default."""
    for key in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
        path = (os.environ.get(key) or "").strip()
        if path and Path(path).is_file():
            return path
    default = Path("/app/data/ca-bundle.pem")
    if default.is_file():
        return str(default)
    return True
