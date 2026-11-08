"""Verify the static-caching contract of a deployed SPA.

Run it from anywhere; it only uses the public HTTP surface:

    python scripts/ops/check_static_cache.py --base https://rnaipesticide.tech

It checks:
  * a hashed /assets/ file answers with a long, immutable Cache-Control;
  * the same file revalidates to 304 when the client sends If-None-Match;
  * index.html is not cached;
  * the homepage aggregate endpoint is cacheable and revalidates to 304.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request

USER_AGENT = "rnaipesticide-cache-check/1"
TIMEOUT_SECONDS = 30


def _request(url: str, headers: dict[str, str] | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), b""


def _fail(problems: list[str], message: str) -> None:
    problems.append(message)
    print(f"FAIL  {message}")


def _ok(message: str) -> None:
    print(f"ok    {message}")


def _asset_path(base: str) -> str:
    """Return one hashed asset referenced by the shell."""
    status, _, body = _request(f"{base}/index.html")
    if status != 200:
        raise SystemExit(f"cannot read index.html (status {status})")
    match = re.search(rb'src="(/assets/[^"]+\.js)"', body)
    if not match:
        raise SystemExit("index.html does not reference a hashed /assets/*.js")
    return match.group(1).decode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="https://rnaipesticide.tech", help="site origin")
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    problems: list[str] = []

    asset = _asset_path(base)
    status, headers, _ = _request(f"{base}{asset}")
    cache_control = headers.get("Cache-Control", "")
    if status != 200:
        _fail(problems, f"{asset} answered {status}")
    elif "immutable" in cache_control and "max-age=31536000" in cache_control:
        _ok(f"{asset} is immutable for a year")
    else:
        _fail(problems, f"{asset} Cache-Control is {cache_control!r}, expected immutable max-age=31536000")

    etag = headers.get("ETag")
    if etag:
        revalidated, _, _ = _request(f"{base}{asset}", {"If-None-Match": etag})
        if revalidated == 304:
            _ok(f"{asset} revalidates to 304")
        else:
            _fail(problems, f"{asset} revalidation answered {revalidated}, expected 304")
    else:
        _fail(problems, f"{asset} has no ETag")

    status, headers, _ = _request(f"{base}/index.html")
    index_cache = headers.get("Cache-Control", "")
    if status == 200 and ("no-store" in index_cache or "no-cache" in index_cache):
        _ok("index.html is not cached")
    else:
        _fail(problems, f"index.html Cache-Control is {index_cache!r}, expected no-store or no-cache")

    status, headers, _ = _request(f"{base}/api/stats/homepage")
    if status != 200:
        _fail(problems, f"/api/stats/homepage answered {status}")
    else:
        api_cache = headers.get("Cache-Control", "")
        api_etag = headers.get("ETag")
        if "public" in api_cache and "max-age" in api_cache:
            _ok(f"/api/stats/homepage is cacheable ({api_cache})")
        else:
            _fail(problems, f"/api/stats/homepage Cache-Control is {api_cache!r}, expected public max-age")
        if api_etag:
            revalidated, _, _ = _request(f"{base}/api/stats/homepage", {"If-None-Match": api_etag})
            if revalidated == 304:
                _ok("/api/stats/homepage revalidates to 304")
            else:
                _fail(problems, f"/api/stats/homepage revalidation answered {revalidated}, expected 304")
        else:
            _fail(problems, "/api/stats/homepage has no ETag")

    print()
    if problems:
        print(f"{len(problems)} check(s) failed")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
