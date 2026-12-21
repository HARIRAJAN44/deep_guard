"""Fetch the pinned public evaluation files into the ignored local data directory."""
import hashlib
import json
from pathlib import Path
from time import sleep
from urllib.parse import urlparse

import httpx

HERE = Path(__file__).parent
TARGET = HERE.parent / "data" / "benchmark"


def main():
    TARGET.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "DeepGuardEvaluation/1.0 (https://github.com/HARIRAJAN44/deep_guard)"}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=60) as client:
        for item in json.loads((HERE / "manifest.json").read_text()):
            url = item["url"]
            if urlparse(url).hostname not in {"upload.wikimedia.org", "huggingface.co"}:
                raise ValueError("Unexpected data source")
            path = TARGET / (hashlib.sha256(url.encode()).hexdigest()[:16] + ".img")
            if path.name != item["file"]:
                raise ValueError("Unexpected file name")
            if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]:
                continue
            sleep(1)
            response = client.get(url)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != item["sha256"]:
                raise ValueError(f"Source changed: {url}")
            path.write_bytes(response.content)


if __name__ == "__main__":
    main()
