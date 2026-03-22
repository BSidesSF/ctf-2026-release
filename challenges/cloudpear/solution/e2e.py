import json
import re
import ssl
import subprocess
import sys
import time
from http.cookiejar import CookieJar
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OG_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:2.0) Gecko/20100101 Firefox/4.0"
OG_UA_SHA1 = "69f2eb446388b356ebdf30e4a82e3c38f044e7a7"


def run(cmd):
    subprocess.run(cmd, cwd=ROOT, check=True)


def cleanup_container(name):
    subprocess.run(
        ["docker", "rm", "-f", name],
        cwd=ROOT,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wait_http(url, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(1)
    raise RuntimeError("Timed out waiting for {}".format(url))


def wait_browser_title(title_fragment, timeout=90):
    deadline = time.time() + timeout
    while time.time() < deadline:
        proc = subprocess.run(
            [
                "docker",
                "exec",
                "og_browser",
                "bash",
                "-lc",
                'DISPLAY=:99 xdotool search --onlyvisible --name "{}" getwindowname'.format(title_fragment),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if proc.returncode == 0 and title_fragment in proc.stdout:
            return proc.stdout.strip()
        time.sleep(2)
    raise RuntimeError("Timed out waiting for browser title containing {}".format(title_fragment))


def extract_token(html):
    match = re.search(r'"token":\s*"([^"]+)"', html)
    if not match:
        raise RuntimeError("Could not find session token in firewall page")
    return match.group(1)


def build_opener(context=None):
    handlers = [urllib.request.HTTPCookieProcessor(CookieJar())]
    if context is not None:
        handlers.insert(0, urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*handlers)


def fetch(url, headers=None, opener=None):
    request = urllib.request.Request(url, headers=headers or {})
    active_opener = opener or urllib.request.build_opener()
    with active_opener.open(request, timeout=10) as response:
        return response.status, response.read().decode("utf-8")


def fetch_status(token, opener=None):
    _, body = fetch("http://127.0.0.1:18080/api/status?token={}".format(token), opener=opener)
    return json.loads(body)


def run_wrong_client_test():
    insecure = ssl._create_unverified_context()
    opener = build_opener(context=insecure)

    _, html = fetch("http://127.0.0.1:18080/", opener=opener)
    token = extract_token(html)

    headers = {
        "User-Agent": OG_UA,
        "Accept": "*/*",
        "Accept-Language": "en-us,en;q=0.5",
        "Referer": "http://127.0.0.1:18080/",
    }

    http_url = "http://127.0.0.1:18080/api/check/http?token={}&ua_sha1={}".format(
        urllib.parse.quote(token),
        urllib.parse.quote(OG_UA_SHA1),
    )
    fetch(http_url, headers=headers, opener=opener)

    tls_url = "https://127.0.0.1:18443/api/check/tls.js?token={}&cb=ogTLSResult".format(
        urllib.parse.quote(token)
    )
    fetch(tls_url, headers=headers, opener=opener)

    state = fetch_status(token, opener=opener)
    if state["ready"]:
        raise RuntimeError("Spoofed modern client should not pass the challenge")

    blocked_request = urllib.request.Request("http://127.0.0.1:18080/congratulations?token={}".format(token))
    try:
        opener.open(blocked_request, timeout=10)
        raise RuntimeError("Blocked page unexpectedly returned success")
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise


def main():
    run(["docker", "compose", "down", "-v", "--remove-orphans"])
    cleanup_container("ja4_challenge")
    cleanup_container("og_browser")
    run(["docker", "compose", "up", "-d", "--build"])

    wait_http("http://127.0.0.1:18080/")
    wait_http("http://127.0.0.1:6080/vnc.html")
    title = wait_browser_title("Congratulations")
    print("Correct browser passed with title:", title)

    run_wrong_client_test()
    print("Spoofed modern client remained blocked.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("e2e failure:", exc)
        sys.exit(1)
