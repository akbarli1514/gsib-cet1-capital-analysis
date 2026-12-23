"""HTTP helpers with declared User-Agent headers and simple retries."""

from __future__ import annotations

import time
from pathlib import Path

import requests

from gsib_cet1.config import DEFAULT_USER_AGENT, SEC_USER_AGENT


def session_for(url: str) -> requests.Session:
    sess = requests.Session()
    ua = SEC_USER_AGENT if "sec.gov" in url else DEFAULT_USER_AGENT
    sess.headers.update(
        {
            "User-Agent": ua,
            "Accept-Encoding": "gzip, deflate",
            "Accept": "*/*",
        }
    )
    return sess


def download(url: str, dest: Path, pause: float = 0.2, retries: int = 4) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    last_err: Exception | None = None
    sess = session_for(url)
    for attempt in range(retries):
        try:
            resp = sess.get(url, timeout=120)
            if resp.status_code == 200 and resp.content:
                dest.write_bytes(resp.content)
                time.sleep(pause)
                return dest
            last_err = RuntimeError(f"HTTP {resp.status_code} for {url}")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to download {url}: {last_err}")


def get_text(url: str, pause: float = 0.2, retries: int = 4) -> str:
    last_err: Exception | None = None
    sess = session_for(url)
    for attempt in range(retries):
        try:
            resp = sess.get(url, timeout=120)
            if resp.status_code == 200:
                time.sleep(pause)
                return resp.text
            last_err = RuntimeError(f"HTTP {resp.status_code} for {url}")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to GET {url}: {last_err}")


def get_json(url: str, pause: float = 0.2) -> dict:
    import json

    return json.loads(get_text(url, pause=pause))
