import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import select
import socket
import ssl
import subprocess
import threading
import time
import fcntl
import math
import multiprocessing
from contextlib import contextmanager
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from og_browser import (
    EXPECTED_HTTP_JA4H,
    EXPECTED_TLS_JA4,
    EXPECTED_UA_MD5,
    EXPECTED_UA_SHA1,
    EXPECTED_USER_AGENT,
)


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
DEFAULT_FLAG_VALUE = "CTF{oldschool_cool_browser}"
HTTP_PORT = int(os.environ.get("HTTP_PORT", "8080"))
HTTPS_PORT = int(os.environ.get("HTTPS_PORT", "8443"))
PUBLIC_HTTPS_PORT = int(os.environ.get("PUBLIC_HTTPS_PORT", str(HTTPS_PORT)))
CALIBRATE = os.environ.get("CALIBRATE", "0") == "1"
FLAG_PATH = Path(os.environ.get("FLAG_PATH", "/home/ctf/flag.txt"))
CERTS_DIR = Path(os.environ.get("CERTS_DIR", "/certs"))
CA_CERT_PATH = CERTS_DIR / "challenge-ca.crt"
CA_KEY_PATH = CERTS_DIR / "challenge-ca.key"
DEFAULT_CERT_PATH = CERTS_DIR / "challenge.crt"
TLS_KEY_PATH = CERTS_DIR / "challenge.key"
CERT_CACHE_DIR = Path(os.environ.get("CERT_CACHE_DIR", "/tmp/cloudpear-certs"))
DEFAULT_CERT_HOSTNAME = os.environ.get("DEFAULT_CERT_HOSTNAME", "challenge")
WILDCARD_CERT_DOMAIN = os.environ.get("WILDCARD_CERT_DOMAIN", "*.challenges.bsidessf.net").strip().lower()
ALLOW_DYNAMIC_CERTS = os.environ.get("ALLOW_DYNAMIC_CERTS", "0") == "1"
TLS_CLIENT_HELLO_TIMEOUT = float(os.environ.get("TLS_CLIENT_HELLO_TIMEOUT", "0.25"))
TLS_HANDSHAKE_TIMEOUT = float(os.environ.get("TLS_HANDSHAKE_TIMEOUT", "3.0"))
CLIENT_SOCKET_TIMEOUT = float(os.environ.get("CLIENT_SOCKET_TIMEOUT", "10.0"))
SESSION_TTL_SECONDS = int(os.environ.get("SESSION_TTL_SECONDS", "900"))
STATE_TOKEN_VERSION = 1
STATE_FLOW_KIND = "flow"
STATE_HTTP_PROOF_KIND = "http"
STATE_TLS_PROOF_KIND = "tls"
STATE_SIGNING_SECRET = os.environ.get("STATE_SIGNING_SECRET", "")

LOG = logging.getLogger("challenge")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(message)s")

TLS_CONTEXTS = {}
TLS_CONTEXTS_LOCK = threading.Lock()
HOSTNAME_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$")
LOCAL_CERT_HOSTNAMES = {"challenge", "localhost", "127.0.0.1"}

GREASE_VALUES = {
    0x0A0A,
    0x1A1A,
    0x2A2A,
    0x3A3A,
    0x4A4A,
    0x5A5A,
    0x6A6A,
    0x7A7A,
    0x8A8A,
    0x9A9A,
    0xAAAA,
    0xBABA,
    0xCACA,
    0xDADA,
    0xEAEA,
    0xFAFA,
}

TLS_VERSION_MAP = {
    0x0002: "s2",
    0x0300: "s3",
    0x0301: "10",
    0x0302: "11",
    0x0303: "12",
    0x0304: "13",
}


def cpu_quota_core_limit():
    try:
        cpu_max_path = Path("/sys/fs/cgroup/cpu.max")
        if cpu_max_path.exists():
            quota_text = cpu_max_path.read_text(encoding="utf-8").strip()
            if quota_text:
                quota, period = quota_text.split()
                if quota != "max":
                    quota_value = int(quota)
                    period_value = int(period)
                    if quota_value > 0 and period_value > 0:
                        return max(1, math.ceil(float(quota_value) / float(period_value)))
    except (OSError, ValueError):
        pass

    try:
        quota_path = Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
        period_path = Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
        if quota_path.exists() and period_path.exists():
            quota_value = int(quota_path.read_text(encoding="utf-8").strip())
            period_value = int(period_path.read_text(encoding="utf-8").strip())
            if quota_value > 0 and period_value > 0:
                return max(1, math.ceil(float(quota_value) / float(period_value)))
    except (OSError, ValueError):
        pass

    return None


def available_cpu_cores():
    candidates = []

    try:
        affinity_count = len(os.sched_getaffinity(0))
        if affinity_count > 0:
            candidates.append(affinity_count)
    except (AttributeError, OSError):
        pass

    quota_limit = cpu_quota_core_limit()
    if quota_limit is not None:
        candidates.append(quota_limit)

    cpu_count = os.cpu_count()
    if cpu_count:
        candidates.append(cpu_count)

    if not candidates:
        return 1
    return max(1, min(candidates))


def configured_worker_processes():
    value = os.environ.get("WORKER_PROCESSES")
    if value is None:
        return available_cpu_cores()

    requested = int(value)
    if requested <= 0:
        return available_cpu_cores()
    return max(1, requested)


WORKER_PROCESSES = configured_worker_processes()


def load_flag_value():
    try:
        return FLAG_PATH.read_text(encoding="utf-8").strip() or DEFAULT_FLAG_VALUE
    except OSError:
        return DEFAULT_FLAG_VALUE


FLAG_VALUE = load_flag_value()


def load_state_signing_key():
    if STATE_SIGNING_SECRET:
        return STATE_SIGNING_SECRET.encode("utf-8")

    try:
        key_material = TLS_KEY_PATH.read_bytes()
    except OSError:
        key_material = FLAG_VALUE.encode("utf-8")

    return hashlib.sha256(b"cloudpear-state-v1:" + key_material).digest()


STATE_SIGNING_KEY = load_state_signing_key()


def sha12(values):
    if isinstance(values, list):
        payload = ",".join(values)
    else:
        payload = values
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def normalize_language(value):
    if not value:
        return "0000"
    normalized = value.replace("-", "").replace(";", ",").lower().split(",")[0]
    normalized = normalized[:4]
    return normalized + ("0" * (4 - len(normalized)))


def parse_cookie_header(value):
    fields = []
    values = []
    if not value:
        return fields, values
    parts = value.split(";")
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        fields.append(cleaned.split("=", 1)[0].strip())
        values.append(cleaned)
    return fields, values


def compute_http_ja4h(method, header_pairs):
    method_prefix = method.lower()[:2]
    cookie_present = "n"
    referer_present = "n"
    header_names = []
    language = ""
    cookie_fields = []
    cookie_values = []

    for name, value in header_pairs:
        lowered = name.lower()
        if lowered == "accept-language" and not language:
            language = value
        if lowered == "cookie":
            cookie_present = "c"
            fields, values = parse_cookie_header(value)
            cookie_fields.extend(fields)
            cookie_values.extend(values)
            continue
        if lowered == "referer":
            referer_present = "r"
            continue
        if not lowered:
            continue
        header_names.append(lowered)

    header_len = "{:02d}".format(min(len(header_names), 99))
    headers_hash = sha12(header_names)
    cookie_hash = "0" * 12
    cookie_value_hash = "0" * 12
    if cookie_fields:
        cookie_fields.sort()
        cookie_values.sort()
        cookie_hash = sha12(cookie_fields)
        cookie_value_hash = sha12(cookie_values)

    ja4h = "{}11{}{}{}{}_{}_{}_{}".format(
        method_prefix,
        cookie_present,
        referer_present,
        header_len,
        normalize_language(language),
        headers_hash,
        cookie_hash,
        cookie_value_hash,
    )
    raw = ",".join(header_names)
    return ja4h, raw


def is_grease(value):
    return value in GREASE_VALUES


def format_hex_list(values):
    return ["0x{:04x}".format(value) for value in values]


def parse_alpn(data):
    values = []
    if len(data) < 2:
        return values
    total = int.from_bytes(data[:2], "big")
    index = 2
    limit = min(len(data), 2 + total)
    while index < limit:
        if index >= len(data):
            break
        size = data[index]
        index += 1
        values.append(data[index : index + size].decode("ascii", "ignore"))
        index += size
    return values


def parse_supported_versions(data):
    values = []
    if not data:
        return values
    total = data[0]
    index = 1
    limit = min(len(data), 1 + total)
    while index + 1 < limit:
        values.append(int.from_bytes(data[index : index + 2], "big"))
        index += 2
    return values


def parse_signature_algorithms(data):
    values = []
    if len(data) < 2:
        return values
    total = int.from_bytes(data[:2], "big")
    index = 2
    limit = min(len(data), 2 + total)
    while index + 1 < limit:
        values.append(int.from_bytes(data[index : index + 2], "big"))
        index += 2
    return values


def parse_server_name(data):
    if len(data) < 5:
        return ""
    total = int.from_bytes(data[:2], "big")
    index = 2
    limit = min(len(data), 2 + total)
    while index + 3 < limit:
        name_type = data[index]
        name_len = int.from_bytes(data[index + 1 : index + 3], "big")
        index += 3
        if name_type == 0:
            return data[index : index + name_len].decode("ascii", "ignore")
        index += name_len
    return ""


def parse_tls_client_hello(record):
    if len(record) < 9 or record[0] != 22:
        return None

    payload_length = int.from_bytes(record[3:5], "big")
    if len(record) < 5 + payload_length:
        return None

    payload = record[5 : 5 + payload_length]
    if not payload or payload[0] != 1:
        return None

    hello_length = int.from_bytes(payload[1:4], "big")
    body = payload[4 : 4 + hello_length]
    if len(body) < 34:
        return None

    index = 0
    client_version = int.from_bytes(body[index : index + 2], "big")
    index += 2
    index += 32

    session_id_length = body[index]
    index += 1 + session_id_length

    cipher_length = int.from_bytes(body[index : index + 2], "big")
    index += 2
    ciphers = []
    cipher_end = index + cipher_length
    while index + 1 < cipher_end:
        ciphers.append(int.from_bytes(body[index : index + 2], "big"))
        index += 2

    compression_length = body[index]
    index += 1 + compression_length

    extensions = []
    supported_versions = []
    signature_algorithms = []
    alpn = []
    domain = ""

    if index + 1 < len(body):
        extensions_length = int.from_bytes(body[index : index + 2], "big")
        index += 2
        extension_end = min(len(body), index + extensions_length)
        while index + 3 < extension_end:
            ext_type = int.from_bytes(body[index : index + 2], "big")
            ext_size = int.from_bytes(body[index + 2 : index + 4], "big")
            index += 4
            ext_data = body[index : index + ext_size]
            index += ext_size
            extensions.append(ext_type)

            if ext_type == 0x0000:
                domain = parse_server_name(ext_data)
            elif ext_type == 0x0010:
                alpn = parse_alpn(ext_data)
            elif ext_type == 0x002B:
                supported_versions = parse_supported_versions(ext_data)
            elif ext_type == 0x000D:
                signature_algorithms = parse_signature_algorithms(ext_data)

    return {
        "client_version": client_version,
        "ciphers": ciphers,
        "extensions": extensions,
        "supported_versions": supported_versions,
        "signature_algorithms": signature_algorithms,
        "alpn": alpn,
        "domain": domain,
    }


def sorted_hex_values(values, remove_sni_alpn=False):
    filtered = []
    for value in values:
        if is_grease(value):
            continue
        if remove_sni_alpn and value in (0x0000, 0x0010):
            continue
        filtered.append("{:04x}".format(value))
    filtered.sort()
    return filtered


def supported_version(parsed):
    values = [value for value in parsed.get("supported_versions", []) if not is_grease(value)]
    if values:
        values.sort()
        return values[-1]
    return parsed["client_version"]


def compute_tls_ja4(parsed):
    cipher_values = sorted_hex_values(parsed["ciphers"])
    extension_values = sorted_hex_values(parsed["extensions"], remove_sni_alpn=True)
    extension_count = len([value for value in parsed["extensions"] if not is_grease(value)])
    signature_values = sorted_hex_values(parsed["signature_algorithms"])

    sorted_extensions_string = ",".join(extension_values)
    if signature_values and 0x000D in parsed["extensions"]:
        sorted_extensions_string = "{}_{}".format(sorted_extensions_string, ",".join(signature_values))

    cipher_hash = sha12(cipher_values) if cipher_values else "0" * 12
    extension_hash = sha12(sorted_extensions_string) if parsed["extensions"] else "0" * 12
    cipher_len = "{:02d}".format(min(len(cipher_values), 99))
    extension_len = "{:02d}".format(min(extension_count, 99))
    version_code = TLS_VERSION_MAP.get(supported_version(parsed), "00")
    sni_flag = "d" if parsed.get("domain") else "i"
    alpn = "00"
    if parsed.get("alpn"):
        alpn = parsed["alpn"][0]
        if len(alpn) > 2:
            alpn = "{}{}".format(alpn[0], alpn[-1])
        if ord(alpn[0]) > 127:
            alpn = "99"

    ja4 = "t{}{}{}{}{}_{}_{}".format(
        version_code,
        sni_flag,
        cipher_len,
        extension_len,
        alpn,
        cipher_hash,
        extension_hash,
    )
    raw = {
        "ciphers": ",".join(cipher_values),
        "extensions": sorted_extensions_string,
        "signature_algorithms": ",".join(signature_values),
    }
    return ja4, raw


def peek_tls_record(sock, timeout_seconds):
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        wait_time = max(0.0, min(deadline - time.time(), 0.05))
        readable, _, _ = select.select([sock], [], [], wait_time)
        if not readable:
            continue
        try:
            data = sock.recv(8192, socket.MSG_PEEK)
        except (BlockingIOError, InterruptedError):
            continue
        except OSError:
            return b""
        if not data:
            return b""
        if len(data) >= 5:
            total = 5 + int.from_bytes(data[3:5], "big")
            if len(data) >= total:
                return data[:total]
    return b""


def json_bytes(payload):
    return json.dumps(payload, sort_keys=True).encode("utf-8")


def compact_json_bytes(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def base64url_encode(payload):
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def base64url_decode(value):
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def encode_signed_payload(payload):
    encoded_payload = compact_json_bytes(payload)
    signature = hmac.new(STATE_SIGNING_KEY, encoded_payload, hashlib.sha256).digest()
    return "{}.{}".format(base64url_encode(encoded_payload), base64url_encode(signature))


def decode_signed_payload(token):
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        payload_bytes = base64url_decode(encoded_payload)
        signature = base64url_decode(encoded_signature)
        expected_signature = hmac.new(STATE_SIGNING_KEY, payload_bytes, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected_signature):
            return None
        payload = json.loads(payload_bytes)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def valid_state_payload(token, expected_kind=None, expected_flow_id=None):
    payload = decode_signed_payload(token)
    if not payload:
        return None
    if payload.get("v") != STATE_TOKEN_VERSION:
        return None
    if expected_kind and payload.get("kind") != expected_kind:
        return None
    if expected_flow_id and payload.get("fid") != expected_flow_id:
        return None

    now = int(time.time())
    try:
        expires_at = int(payload.get("exp", 0))
    except (TypeError, ValueError):
        return None
    if expires_at <= now:
        return None
    return payload


def create_flow_token():
    now = int(time.time())
    payload = {
        "v": STATE_TOKEN_VERSION,
        "kind": STATE_FLOW_KIND,
        "fid": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + SESSION_TTL_SECONDS,
    }
    return encode_signed_payload(payload)


def create_http_proof(flow_payload, ua_ok, http_ok):
    now = int(time.time())
    payload = {
        "v": STATE_TOKEN_VERSION,
        "kind": STATE_HTTP_PROOF_KIND,
        "fid": flow_payload["fid"],
        "iat": now,
        "exp": int(flow_payload["exp"]),
        "ua_ok": bool(ua_ok),
        "http_ok": bool(http_ok),
    }
    return encode_signed_payload(payload)


def create_tls_proof(flow_payload, https_ok):
    now = int(time.time())
    payload = {
        "v": STATE_TOKEN_VERSION,
        "kind": STATE_TLS_PROOF_KIND,
        "fid": flow_payload["fid"],
        "iat": now,
        "exp": int(flow_payload["exp"]),
        "https_ok": bool(https_ok),
    }
    return encode_signed_payload(payload)


def proof_cookie_name(prefix, flow_id):
    suffix = hashlib.sha256(flow_id.encode("utf-8")).hexdigest()[:16]
    return "{}_{}".format(prefix, suffix)


def cookie_header(name, value, max_age):
    cookie = SimpleCookie()
    cookie[name] = value
    cookie[name]["path"] = "/"
    cookie[name]["httponly"] = True
    cookie[name]["samesite"] = "Lax"
    cookie[name]["max-age"] = str(max(0, int(max_age)))
    return cookie.output(header="").strip()


def expired_cookie_header(name):
    return cookie_header(name, "", 0)


def parse_request_cookies(header_value):
    if not header_value:
        return {}

    cookie = SimpleCookie()
    try:
        cookie.load(header_value)
    except CookieError:
        return {}
    return {name: morsel.value for name, morsel in cookie.items()}


def state_message(http_proof, tls_proof):
    if http_proof and not (http_proof["ua_ok"] and http_proof["http_ok"]):
        return "Inspection mismatch detected."
    if tls_proof and not tls_proof["https_ok"]:
        return "Inspection mismatch detected."
    if tls_proof and tls_proof["https_ok"]:
        return "Inspection complete. Finalizing approval."
    if http_proof and http_proof["ua_ok"] and http_proof["http_ok"]:
        return "Initial inspection complete. Continuing checks."
    return "Awaiting inspection results."


def state_snapshot(http_proof, tls_proof):
    ua_ok = bool(http_proof and http_proof["ua_ok"])
    http_ok = bool(http_proof and http_proof["http_ok"])
    https_ok = bool(tls_proof and tls_proof["https_ok"])
    http_checked = http_proof is not None
    https_checked = tls_proof is not None
    ready = bool(ua_ok and http_ok and https_ok)
    failed = bool(http_checked and https_checked and not ready)
    return {
        "ready": ready,
        "failed": failed,
        "message": state_message(http_proof, tls_proof),
        "checks": {
            "ua": ua_ok,
            "http": http_ok,
            "https": https_ok,
            "http_checked": http_checked,
            "https_checked": https_checked,
        },
    }


def read_template(name):
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def normalize_hostname(value):
    if not value:
        return ""
    hostname = value.split(":", 1)[0].strip().lower().rstrip(".")
    if not hostname:
        return ""
    if hostname in {"challenge", "localhost"}:
        return hostname
    if hostname == "127.0.0.1":
        return hostname
    if HOSTNAME_RE.fullmatch(hostname):
        return hostname
    return ""


def cert_cache_key(hostname):
    return re.sub(r"[^a-z0-9.-]", "-", hostname).strip(".-") or "challenge"


@contextmanager
def certificate_generation_lock(hostname):
    CERT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = CERT_CACHE_DIR / "{}.lock".format(cert_cache_key(hostname))
    with lock_path.open("w", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def cert_subject_alt_names(hostname):
    if hostname in LOCAL_CERT_HOSTNAMES:
        return ["DNS:challenge", "DNS:localhost", "IP:127.0.0.1"]
    return ["DNS:{}".format(hostname)]


def wildcard_cert_hostname_for(hostname):
    if not WILDCARD_CERT_DOMAIN.startswith("*."):
        return ""
    suffix = WILDCARD_CERT_DOMAIN[1:]
    if hostname.endswith(suffix):
        return WILDCARD_CERT_DOMAIN
    return ""


def certificate_identity_for_hostname(hostname):
    normalized = normalize_hostname(hostname) or DEFAULT_CERT_HOSTNAME
    if normalized in LOCAL_CERT_HOSTNAMES:
        return normalized
    wildcard_hostname = wildcard_cert_hostname_for(normalized)
    if wildcard_hostname:
        return wildcard_hostname
    if ALLOW_DYNAMIC_CERTS:
        return normalized
    return DEFAULT_CERT_HOSTNAME


def ensure_certificate_for_hostname(hostname):
    hostname = hostname or DEFAULT_CERT_HOSTNAME
    if hostname in LOCAL_CERT_HOSTNAMES:
        return DEFAULT_CERT_PATH

    CERT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_key = cert_cache_key(hostname)
    cert_path = CERT_CACHE_DIR / "{}.crt".format(cache_key)
    if cert_path.exists():
        return cert_path

    with certificate_generation_lock(hostname):
        if cert_path.exists():
            return cert_path

        req_config_path = CERT_CACHE_DIR / "{}.cnf".format(cache_key)
        csr_path = CERT_CACHE_DIR / "{}.csr".format(cache_key)
        req_config_path.write_text(
            "\n".join(
                [
                    "[req]",
                    "distinguished_name=req_distinguished_name",
                    "req_extensions=v3_req",
                    "prompt=no",
                    "",
                    "[req_distinguished_name]",
                    "CN={}".format(hostname),
                    "",
                    "[v3_req]",
                    "subjectAltName={}".format(",".join(cert_subject_alt_names(hostname))),
                    "",
                ]
            ),
            encoding="utf-8",
        )

        LOG.info("Generating certificate for %s", hostname)
        subprocess.run(
            [
                "openssl",
                "req",
                "-new",
                "-key",
                str(TLS_KEY_PATH),
                "-out",
                str(csr_path),
                "-config",
                str(req_config_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(
            [
                "openssl",
                "x509",
                "-req",
                "-in",
                str(csr_path),
                "-CA",
                str(CA_CERT_PATH),
                "-CAkey",
                str(CA_KEY_PATH),
                "-set_serial",
                str(secrets.randbits(63)),
                "-out",
                str(cert_path),
                "-days",
                "3650",
                "-sha256",
                "-extensions",
                "v3_req",
                "-extfile",
                str(req_config_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        csr_path.unlink(missing_ok=True)
        req_config_path.unlink(missing_ok=True)
    return cert_path


def build_tls_context(cert_path):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    context.set_ciphers("ALL:@SECLEVEL=0")
    context.load_cert_chain(str(cert_path), str(TLS_KEY_PATH))
    return context


def tls_context_for_hostname(hostname):
    normalized = certificate_identity_for_hostname(hostname)
    with TLS_CONTEXTS_LOCK:
        if normalized in TLS_CONTEXTS:
            return TLS_CONTEXTS[normalized]
        cert_path = ensure_certificate_for_hostname(normalized)
        context = build_tls_context(cert_path)
        TLS_CONTEXTS[normalized] = context
        return context


HTTP_PROOF_COOKIE_PREFIX = "cloudpear_http"
TLS_PROOF_COOKIE_PREFIX = "cloudpear_tls"


def maybe_capture(expected, actual, kind):
    if expected:
        return actual == expected
    if CALIBRATE:
        LOG.info("Captured %s fingerprint candidate: %s", kind, actual)
        return True
    return False


class ChallengeHandler(BaseHTTPRequestHandler):
    server_version = "LegacyChallenge/1.0"
    protocol_version = "HTTP/1.1"
    timeout = CLIENT_SOCKET_TIMEOUT

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/" or parsed.path == "/index.html":
            self.serve_firewall_page()
            return
        if parsed.path.startswith("/static/"):
            self.serve_static(parsed.path)
            return
        if parsed.path == "/api/check/http":
            self.handle_http_check(parsed)
            return
        if parsed.path == "/api/status":
            self.handle_status(parsed)
            return
        if parsed.path == "/congratulations":
            self.serve_congratulations(parsed)
            return
        if parsed.path == "/api/check/tls.js":
            self.handle_tls_check(parsed)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def log_message(self, fmt, *args):
        LOG.info("%s - %s", self.address_string(), fmt % args)

    def no_cache_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")

    def send_html(self, body, status=HTTPStatus.OK, extra_headers=None):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.no_cache_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if extra_headers:
            for name, value in extra_headers:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, payload, status=HTTPStatus.OK, extra_headers=None):
        data = json_bytes(payload)
        self.send_response(status)
        self.no_cache_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if extra_headers:
            for name, value in extra_headers:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_javascript(self, payload, status=HTTPStatus.OK, extra_headers=None):
        data = payload.encode("utf-8")
        self.send_response(status)
        self.no_cache_headers()
        self.send_header("Content-Type", "application/javascript; charset=utf-8")
        if extra_headers:
            for name, value in extra_headers:
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def current_host(self):
        host = self.headers.get("Host", "challenge")
        return host.split(":", 1)[0]

    def header_pairs(self):
        if hasattr(self.headers, "_headers"):
            return list(self.headers._headers)
        return list(self.headers.items())

    def request_cookies(self):
        return parse_request_cookies(self.headers.get("Cookie", ""))

    def flow_payload(self, token):
        return valid_state_payload(token, expected_kind=STATE_FLOW_KIND)

    def http_proof(self, flow_payload):
        name = proof_cookie_name(HTTP_PROOF_COOKIE_PREFIX, flow_payload["fid"])
        token = self.request_cookies().get(name, "")
        return valid_state_payload(token, expected_kind=STATE_HTTP_PROOF_KIND, expected_flow_id=flow_payload["fid"])

    def tls_proof(self, flow_payload):
        name = proof_cookie_name(TLS_PROOF_COOKIE_PREFIX, flow_payload["fid"])
        token = self.request_cookies().get(name, "")
        return valid_state_payload(token, expected_kind=STATE_TLS_PROOF_KIND, expected_flow_id=flow_payload["fid"])

    def render_firewall_page(self, token):
        port_suffix = "" if PUBLIC_HTTPS_PORT == 443 else ":{}".format(PUBLIC_HTTPS_PORT)
        config = {
            "token": token,
            "expectedMd5": EXPECTED_UA_MD5,
            "httpStatusUrl": "/api/status?token={}".format(token),
            "httpCheckUrl": "/api/check/http?token={token}&ua_sha1=".format(token=token),
            "tlsCheckUrl": "https://{}{}/api/check/tls.js?token={}&cb=ogTLSResult".format(
                self.current_host(), port_suffix, token
            ),
            "successUrl": "/congratulations?token={}".format(token),
        }
        template = read_template("firewall.html")
        return template.replace("{{CONFIG_JSON}}", json.dumps(config))

    def serve_firewall_page(self):
        token = create_flow_token()
        self.send_html(self.render_firewall_page(token))

    def serve_static(self, path):
        name = path.replace("/static/", "", 1)
        if name == "firewall.js":
            body = (STATIC_DIR / "firewall.js").read_text(encoding="utf-8")
            self.send_javascript(body)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Static asset not found")

    def handle_http_check(self, parsed):
        params = parse_qs(parsed.query)
        token = params.get("token", [""])[0]
        provided_sha1 = params.get("ua_sha1", [""])[0]
        flow_payload = self.flow_payload(token)
        if not flow_payload:
            self.send_json({"ok": False, "message": "Unknown session token."}, status=HTTPStatus.BAD_REQUEST)
            return

        ja4h, raw_headers = compute_http_ja4h(self.command, self.header_pairs())
        ua_ok = provided_sha1 == EXPECTED_UA_SHA1
        http_ok = maybe_capture(EXPECTED_HTTP_JA4H, ja4h, "HTTP JA4H")
        LOG.info("HTTP check token=%s ua_ok=%s ja4h=%s headers=%s", token, ua_ok, ja4h, raw_headers)
        proof_token = create_http_proof(flow_payload, ua_ok, http_ok)
        max_age = max(0, int(flow_payload["exp"]) - int(time.time()))
        headers = [("Set-Cookie", cookie_header(proof_cookie_name(HTTP_PROOF_COOKIE_PREFIX, flow_payload["fid"]), proof_token, max_age))]
        self.send_json({"ok": True, "ua_ok": ua_ok, "http_ok": http_ok}, extra_headers=headers)

    def handle_tls_check(self, parsed):
        params = parse_qs(parsed.query)
        token = params.get("token", [""])[0]
        callback = params.get("cb", ["ogTLSResult"])[0]
        flow_payload = self.flow_payload(token)
        if not flow_payload:
            self.send_javascript("{}({});".format(callback, json.dumps({"ok": False, "message": "Unknown token"})))
            return

        tls_ja4 = getattr(self.connection, "tls_ja4", "")
        tls_raw = getattr(self.connection, "tls_ja4_raw", {})
        tls_ok = maybe_capture(EXPECTED_TLS_JA4, tls_ja4, "TLS JA4")
        LOG.info("TLS check token=%s tls_ok=%s ja4=%s raw=%s", token, tls_ok, tls_ja4, tls_raw)
        proof_token = create_tls_proof(flow_payload, tls_ok)
        max_age = max(0, int(flow_payload["exp"]) - int(time.time()))
        headers = [("Set-Cookie", cookie_header(proof_cookie_name(TLS_PROOF_COOKIE_PREFIX, flow_payload["fid"]), proof_token, max_age))]
        payload = "{}({});".format(callback, json.dumps({"ok": True, "tls_ok": tls_ok}))
        self.send_javascript(payload, extra_headers=headers)

    def handle_status(self, parsed):
        params = parse_qs(parsed.query)
        token = params.get("token", [""])[0]
        flow_payload = self.flow_payload(token)
        if not flow_payload:
            self.send_json({"ready": False, "message": "Unknown session."}, status=HTTPStatus.BAD_REQUEST)
            return

        self.send_json(state_snapshot(self.http_proof(flow_payload), self.tls_proof(flow_payload)))

    def serve_congratulations(self, parsed):
        params = parse_qs(parsed.query)
        token = params.get("token", [""])[0]
        flow_payload = self.flow_payload(token)
        if not flow_payload:
            self.send_html(read_template("blocked.html"), status=HTTPStatus.FORBIDDEN)
            return

        cleanup_headers = [
            ("Set-Cookie", expired_cookie_header(proof_cookie_name(HTTP_PROOF_COOKIE_PREFIX, flow_payload["fid"]))),
            ("Set-Cookie", expired_cookie_header(proof_cookie_name(TLS_PROOF_COOKIE_PREFIX, flow_payload["fid"]))),
        ]
        state = state_snapshot(self.http_proof(flow_payload), self.tls_proof(flow_payload))
        if not state["ready"]:
            self.send_html(read_template("blocked.html"), status=HTTPStatus.FORBIDDEN, extra_headers=cleanup_headers)
            return

        page = read_template("congratulations.html").replace("{{FLAG_VALUE}}", FLAG_VALUE)
        self.send_html(page, extra_headers=cleanup_headers)


class ReusablePortThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_port = True


class TLSAwareHTTPServer(ReusablePortThreadingHTTPServer):
    daemon_threads = True

    def wrap_tls_request(self, raw_socket):
        # Keep slow handshakes out of the accept loop so they only consume a worker thread.
        raw_socket.settimeout(TLS_HANDSHAKE_TIMEOUT)
        record = peek_tls_record(raw_socket, TLS_CLIENT_HELLO_TIMEOUT)
        if not record:
            raise OSError("Timed out waiting for TLS ClientHello")

        parsed = parse_tls_client_hello(record) if record else None
        tls_ja4 = ""
        tls_raw = {}
        if parsed:
            tls_ja4, tls_raw = compute_tls_ja4(parsed)
        hostname = parsed.get("domain") if parsed else ""
        wrapped = tls_context_for_hostname(hostname).wrap_socket(raw_socket, server_side=True)
        wrapped.settimeout(None)
        wrapped.tls_ja4 = tls_ja4
        wrapped.tls_ja4_raw = tls_raw
        return wrapped

    def process_request_thread(self, request, client_address):
        connection = request
        try:
            connection = self.wrap_tls_request(request)
            self.finish_request(connection, client_address)
        except OSError:
            return
        except Exception:
            self.handle_error(connection, client_address)
        finally:
            self.shutdown_request(connection)

def serve(server):
    with server:
        server.serve_forever()


def log_runtime_configuration():
    LOG.info("Expected UA MD5: %s", EXPECTED_UA_MD5)
    LOG.info("Expected UA SHA1: %s", EXPECTED_UA_SHA1)
    if EXPECTED_HTTP_JA4H:
        LOG.info("Expected HTTP JA4H: %s", EXPECTED_HTTP_JA4H)
    else:
        LOG.info("Expected HTTP JA4H is not set yet.")
    if EXPECTED_TLS_JA4:
        LOG.info("Expected TLS JA4: %s", EXPECTED_TLS_JA4)
    else:
        LOG.info("Expected TLS JA4 is not set yet.")
    if CALIBRATE:
        LOG.info("Calibration mode is enabled. Empty fingerprint values will be captured and accepted.")
    LOG.info("Flag path: %s", FLAG_PATH)
    LOG.info("Public HTTPS port: %s", PUBLIC_HTTPS_PORT)
    LOG.info("Worker processes: %s", WORKER_PROCESSES)


def prewarm_certificates():
    if WILDCARD_CERT_DOMAIN and not ALLOW_DYNAMIC_CERTS:
        ensure_certificate_for_hostname(WILDCARD_CERT_DOMAIN)


def serve_current_process():
    http_server = ReusablePortThreadingHTTPServer(("", HTTP_PORT), ChallengeHandler)
    https_server = TLSAwareHTTPServer(("", HTTPS_PORT), ChallengeHandler)

    threads = [
        threading.Thread(target=serve, args=(http_server,), daemon=True),
        threading.Thread(target=serve, args=(https_server,), daemon=True),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def worker_main():
    serve_current_process()


def run_multi_process():
    prewarm_certificates()
    workers = []
    try:
        for index in range(WORKER_PROCESSES):
            worker = multiprocessing.Process(
                target=worker_main,
                name="cloudpear-worker-{}".format(index + 1),
            )
            worker.start()
            workers.append(worker)

        while True:
            for worker in workers:
                worker.join(timeout=0.5)
                if worker.exitcode is not None:
                    raise RuntimeError(
                        "Worker {} exited with status {}".format(worker.name, worker.exitcode)
                    )
    except KeyboardInterrupt:
        return
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
        for worker in workers:
            worker.join(timeout=5)


def main():
    log_runtime_configuration()
    if WORKER_PROCESSES == 1:
        prewarm_certificates()
        worker_main()
        return
    run_multi_process()


if __name__ == "__main__":
    main()
