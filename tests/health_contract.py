"""Independent acceptance check against an already-running local DEV-001 backend."""
import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def request(base, path, method="GET"):
    try:
        with urlopen(Request(base + path, method=method), timeout=5) as response:
            return response.status, response.headers, response.read()
    except HTTPError as response:
        return response.code, response.headers, response.read()


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    code, headers, body = request(base, "/healthz")
    require(code == 200, f"GET /healthz: expected 200, got {code}")
    require(headers.get_content_type() == "application/json", "Expected application/json")
    require(json.loads(body) == {"status": "ok"}, "Unexpected JSON response")
    code, headers, _ = request(base, "/healthz", "POST")
    require(code == 405, f"POST /healthz: expected 405, got {code}")
    require(headers.get("Allow") == "GET", "Expected Allow: GET")
    code, _, _ = request(base, "/not-found")
    require(code == 404, f"Unknown path: expected 404, got {code}")
    print("PASS: independent HTTP contract")


if __name__ == "__main__":
    main()
