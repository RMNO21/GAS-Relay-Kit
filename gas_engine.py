#!/usr/bin/env python3
"""
GAS-Relay standalone local HTTP / HTTPS / SOCKS5 proxy engine.

Relays traffic through your own Google Apps Script Web App deployment(s)
using TLS domain fronting, multi-account sticky rotation with failover,
offline adblock filtering, and direct routing for local/Iranian domains.
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import base64
import datetime
import gzip
import hashlib
import ipaddress
import json
import logging
import os
import pathlib
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.parse import urlsplit

import app_paths

try:
    import certifi
except ImportError:  # pragma: no cover - optional on Windows
    certifi = None  # type: ignore[assignment]

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

__version__ = "1.2.0"

log = logging.getLogger("GAS-Engine")

DEFAULT_GOOGLE_IPS = [
    "216.239.38.120",
    "216.239.32.21",
    "216.239.34.21",
    "216.239.36.21",
    "142.250.185.78",
    "142.250.186.110",
    "142.251.39.110",
    "172.217.16.142",
    "172.217.22.14",
]

YOUTUBE_SUFFIXES = (".youtube.com", ".googlevideo.com", ".ytimg.com", ".youtu.be")

_SKIP_REQ_HEADERS = frozenset({
    "host", "connection", "content-length", "transfer-encoding",
    "proxy-connection", "proxy-authorization", "keep-alive", "upgrade",
    "te", "accept-encoding", "x-forwarded-for", "x-forwarded-host",
    "x-forwarded-proto", "x-real-ip", "forwarded", "via",
})

_SKIP_RESP_HEADERS = frozenset({
    "connection", "content-length", "transfer-encoding",
    "content-encoding", "proxy-connection", "keep-alive",
})

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")
_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
_HOSTS_PREFIXES = frozenset({"0.0.0.0", "127.0.0.1", "::1", "::0"})
_PLACEHOLDER_KEYS = {"", "CHANGE_ME_TO_A_STRONG_SECRET", "your-secret-password-here"}


# ── CA Certificate Management & OS Trust ──────────────────────────────────────

def _cert_thumbprint_sha1(cert_path: pathlib.Path) -> str:
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        return cert.fingerprint(hashes.SHA1()).hex().upper()
    except Exception:
        return ""


class LocalCertAuthority:
    """Loads or generates a local CA and issues cached per-host TLS leaf certs."""

    def __init__(self, ca_dir: pathlib.Path | None = None) -> None:
        self.ca_dir = ca_dir or app_paths.CA_DIR
        self.ca_cert_path = self.ca_dir / "ca.crt"
        self.ca_key_path = self.ca_dir / "ca.key"
        self._temp_dir = pathlib.Path(tempfile.mkdtemp(prefix="gas_relay_certs_"))
        self._ctx_cache: dict[str, ssl.SSLContext] = {}
        self._ca_key: rsa.RSAPrivateKey | None = None
        self._ca_cert: x509.Certificate | None = None
        atexit.register(self.cleanup)
        self._ensure_ca()

    def cleanup(self) -> None:
        shutil.rmtree(self._temp_dir, ignore_errors=True)

    def _ensure_ca(self) -> None:
        if self.ca_cert_path.exists() and self.ca_key_path.exists():
            self._ca_key = serialization.load_pem_private_key(
                self.ca_key_path.read_bytes(), password=None
            )  # type: ignore[assignment]
            self._ca_cert = x509.load_pem_x509_certificate(self.ca_cert_path.read_bytes())
            log.info("Loaded CA certificate from %s", self.ca_dir)
            return

        self.ca_dir.mkdir(parents=True, exist_ok=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, "GAS-Relay Local CA"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "GAS-Relay-Kit"),
        ])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256())
        )
        self.ca_key_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        try:
            os.chmod(self.ca_key_path, 0o600)
        except OSError:
            pass
        self.ca_cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        self._ca_key = key
        self._ca_cert = cert
        log.info("Generated new CA certificate: %s", self.ca_cert_path)

    def ssl_context_for_host(self, host: str) -> ssl.SSLContext:
        clean = host.strip("[]").lower().rstrip(".")
        if clean in self._ctx_cache:
            return self._ctx_cache[clean]

        assert self._ca_key is not None and self._ca_cert is not None
        leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, clean[:64] or "localhost")])
        try:
            san_entry: x509.GeneralName = x509.IPAddress(ipaddress.ip_address(clean))
        except ValueError:
            san_entry = x509.DNSName(clean)

        now = datetime.datetime.now(datetime.timezone.utc)
        leaf_cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(self._ca_cert.subject)
            .public_key(leaf_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=395))
            .add_extension(x509.SubjectAlternativeName([san_entry]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(self._ca_key, hashes.SHA256())
        )

        safe_name = _SAFE_NAME_RE.sub("_", clean)[:100] or "host"
        cert_file = self._temp_dir / f"{safe_name}.crt"
        key_file = self._temp_dir / f"{safe_name}.key"
        cert_file.write_bytes(leaf_cert.public_bytes(serialization.Encoding.PEM))
        key_file.write_bytes(
            leaf_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(str(cert_file), str(key_file))
        self._ctx_cache[clean] = ctx
        return ctx


def is_ca_trusted(cert_path: str | pathlib.Path) -> bool:
    path = pathlib.Path(cert_path)
    if not path.exists():
        return False
    if os.name == "nt":
        thumb = _cert_thumbprint_sha1(path)
        if not thumb:
            return False
        try:
            res = subprocess.run(["certutil", "-user", "-store", "Root"], capture_output=True, text=True, check=False)
            return thumb in (res.stdout or "").upper()
        except Exception:
            return False

    if sys.platform == "darwin":
        thumb = _cert_thumbprint_sha1(path)
        if not thumb:
            return False
        try:
            res = subprocess.run(["security", "find-certificate", "-a", "-Z"], capture_output=True, text=True, check=False)
            return thumb in (res.stdout or "").upper()
        except Exception:
            return False

    # Linux: match by thumbprint against installed system anchor files
    target_fp = _cert_thumbprint_sha1(path)
    linux_candidates = [
        pathlib.Path("/usr/local/share/ca-certificates/GAS-Relay.crt"),
        pathlib.Path("/usr/local/share/ca-certificates/MasterHttpRelayVPN.crt"),
        pathlib.Path("/etc/pki/ca-trust/source/anchors/GAS-Relay.crt"),
        pathlib.Path("/etc/ca-certificates/trust-source/anchors/GAS-Relay.crt"),
    ]
    for cand in linux_candidates:
        if cand.exists():
            if not target_fp or _cert_thumbprint_sha1(cand) == target_fp:
                return True
    return False


def install_ca(cert_path: str | pathlib.Path) -> bool:
    path = pathlib.Path(cert_path)
    if not path.exists():
        log.error("CA certificate not found: %s", path)
        return False

    if os.name == "nt":
        try:
            subprocess.run(["certutil", "-addstore", "-user", "Root", str(path)], check=True, capture_output=True)
            log.info("Installed CA into Windows current-user Trusted Root store.")
            return True
        except Exception as exc:
            log.error("Windows certutil install failed: %s", exc)
            return False

    if sys.platform == "darwin":
        keychain = pathlib.Path.home() / "Library" / "Keychains" / "login.keychain-db"
        if not keychain.exists():
            keychain = pathlib.Path.home() / "Library" / "Keychains" / "login.keychain"
        try:
            subprocess.run(
                ["security", "add-trusted-cert", "-d", "-r", "trustRoot", "-k", str(keychain), str(path)],
                check=True,
                capture_output=True,
            )
            log.info("Installed CA into macOS login keychain.")
            return True
        except Exception as exc:
            log.error("macOS keychain install failed: %s", exc)
            return False

    # Linux
    if pathlib.Path("/usr/local/share/ca-certificates").exists() and shutil.which("update-ca-certificates"):
        dest = pathlib.Path("/usr/local/share/ca-certificates/GAS-Relay.crt")
        try:
            shutil.copy2(path, dest)
            subprocess.run(["update-ca-certificates"], check=True, capture_output=True)
            log.info("Installed CA into Debian/Ubuntu trust store: %s", dest)
            return True
        except Exception as exc:
            log.error("Debian/Ubuntu CA install failed (needs sudo?): %s", exc)
            return False

    if pathlib.Path("/etc/pki/ca-trust/source/anchors").exists() and shutil.which("update-ca-trust"):
        dest = pathlib.Path("/etc/pki/ca-trust/source/anchors/GAS-Relay.crt")
        try:
            shutil.copy2(path, dest)
            subprocess.run(["update-ca-trust", "extract"], check=True, capture_output=True)
            log.info("Installed CA into RHEL/Fedora trust store: %s", dest)
            return True
        except Exception as exc:
            log.error("RHEL/Fedora CA install failed (needs sudo?): %s", exc)
            return False

    log.error("Unsupported Linux trust store. Import %s manually in your browser.", path)
    return False


def uninstall_ca(cert_path: str | pathlib.Path) -> bool:
    path = pathlib.Path(cert_path)
    if os.name == "nt":
        thumb = _cert_thumbprint_sha1(path)
        if not thumb:
            return False
        res = subprocess.run(["certutil", "-delstore", "-user", "Root", thumb], capture_output=True, check=False)
        return res.returncode == 0

    removed = False
    for cand in (
        pathlib.Path("/usr/local/share/ca-certificates/GAS-Relay.crt"),
        pathlib.Path("/etc/pki/ca-trust/source/anchors/GAS-Relay.crt"),
    ):
        if cand.exists():
            try:
                cand.unlink()
                removed = True
            except OSError as exc:
                log.error("Failed to remove %s: %s", cand, exc)
    if removed and shutil.which("update-ca-certificates"):
        subprocess.run(["update-ca-certificates", "--fresh"], capture_output=True, check=False)
    elif removed and shutil.which("update-ca-trust"):
        subprocess.run(["update-ca-trust", "extract"], capture_output=True, check=False)
    return removed


# ── Domain Routing & Offline Adblock ──────────────────────────────────────────

def _parse_adblock_text(text: str) -> set[str]:
    domains: set[str] = set()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        pos = line.find(" #")
        if pos != -1:
            line = line[:pos].strip()
        parts = line.split()
        if len(parts) == 2 and parts[0] in _HOSTS_PREFIXES:
            dom = parts[1].lower().rstrip(".")
        elif len(parts) == 1:
            dom = parts[0].lower().rstrip(".")
        else:
            continue
        if dom in ("localhost", "local", "localhost.localdomain") or "*" in dom or "?" in dom:
            continue
        if _DOMAIN_RE.match(dom):
            domains.add(dom)
    return domains


def _matches_rules(host: str, rules: tuple[str, ...]) -> bool:
    h = host.strip("[]").lower().rstrip(".")
    for rule in rules:
        if rule.startswith("."):
            suffix = rule[1:]
            if h == suffix or h.endswith(rule):
                return True
        elif h == rule:
            return True
    return False


class DomainPolicy:
    def __init__(self, cfg: dict[str, Any], cache_dir: pathlib.Path | None = None) -> None:
        self.block_rules = tuple(str(x).strip().lower() for x in (cfg.get("block_hosts") or []) if str(x).strip())
        self.direct_rules = tuple(str(x).strip().lower() for x in (cfg.get("direct_hosts") or []) if str(x).strip())
        self.bypass_rules = tuple(
            str(x).strip().lower()
            for x in (cfg.get("bypass_hosts") or ["localhost", ".local", ".lan", "127.0.0.1"])
            if str(x).strip()
        )
        self.youtube_via_relay = bool(cfg.get("youtube_via_relay", True))
        self.adblock_domains: set[str] = set()

        if cfg.get("block_ads", True) and (cfg.get("adblock_lists") or []):
            cdir = cache_dir or app_paths.ADBLOCK_CACHE_DIR
            if cdir.exists():
                for txt in cdir.glob("*.txt"):
                    try:
                        self.adblock_domains.update(_parse_adblock_text(txt.read_text(encoding="utf-8", errors="replace")))
                    except OSError:
                        pass
            if self.adblock_domains:
                log.info("Loaded %d offline adblock domains", len(self.adblock_domains))

    def is_blocked(self, host: str) -> bool:
        h = host.strip("[]").lower().rstrip(".")
        if h in self.adblock_domains:
            return True
        return _matches_rules(h, self.block_rules)

    def is_direct(self, host: str) -> bool:
        h = host.strip("[]").lower().rstrip(".")
        if h in ("localhost", "127.0.0.1", "::1"):
            return True
        if _matches_rules(h, self.bypass_rules) or _matches_rules(h, self.direct_rules):
            return True
        if not self.youtube_via_relay and _matches_rules(h, YOUTUBE_SUFFIXES):
            return True
        return False


# ── Domain-Fronted Google Apps Script Relay Client ────────────────────────────

def _build_client_ssl_ctx(verify: bool) -> ssl.SSLContext:
    if not verify:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    if certifi is not None:
        return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()


def _parse_chunked(data: bytes) -> bytes:
    out = bytearray()
    pos = 0
    while pos < len(data):
        end = data.find(b"\r\n", pos)
        if end == -1:
            break
        size_str = data[pos:end].split(b";", 1)[0].strip()
        try:
            size = int(size_str, 16)
        except ValueError:
            break
        pos = end + 2
        if size == 0:
            break
        out.extend(data[pos:pos + size])
        pos += size + 2
    return bytes(out)


async def _read_http_response(reader: asyncio.StreamReader, timeout: float) -> tuple[int, dict[str, str], bytes]:
    head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=timeout)
    lines = head[:-4].decode("iso-8859-1", errors="replace").split("\r\n")
    parts = lines[0].split(" ", 2)
    status = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 502
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    if "content-length" in headers:
        length = int(headers["content-length"])
        body = await asyncio.wait_for(reader.readexactly(length), timeout=timeout) if length > 0 else b""
    elif "chunked" in headers.get("transfer-encoding", "").lower():
        raw = bytearray()
        while True:
            chunk = await asyncio.wait_for(reader.read(65536), timeout=timeout)
            if not chunk:
                break
            raw.extend(chunk)
            if raw.endswith(b"0\r\n\r\n"):
                break
        body = _parse_chunked(bytes(raw))
    else:
        raw = bytearray()
        while True:
            chunk = await asyncio.wait_for(reader.read(65536), timeout=timeout)
            if not chunk:
                break
            raw.extend(chunk)
        body = bytes(raw)
    return status, headers, body


class AppsScriptRelay:
    def __init__(self, cfg: dict[str, Any]) -> None:
        raw_ids = cfg.get("script_ids") or ([cfg.get("script_id", "")] if cfg.get("script_id") else [])
        self.script_ids = [str(s).strip() for s in raw_ids if s and "YOUR_APPS_SCRIPT_DEPLOYMENT_ID" not in str(s)]
        self.auth_key = str(cfg.get("auth_key", ""))
        self.google_ip = str(cfg.get("google_ip", "216.239.38.120")).strip()
        domains = cfg.get("front_domains") or [cfg.get("front_domain", "www.google.com")]
        self.front_domains = [str(d).strip() for d in domains if str(d).strip()] or ["www.google.com"]
        self.timeout = float(cfg.get("relay_timeout", 45))
        self.connect_timeout = float(cfg.get("tls_connect_timeout", 20))
        self.verify_ssl = bool(cfg.get("verify_ssl", True))
        self._ssl_ctx = _build_client_ssl_ctx(self.verify_ssl)
        self._front_idx = 0

    def _next_front_domain(self) -> str:
        dom = self.front_domains[self._front_idx % len(self.front_domains)]
        self._front_idx += 1
        return dom

    def _ordered_script_ids(self, target_host: str) -> list[str]:
        if len(self.script_ids) <= 1:
            return list(self.script_ids)
        digest = hashlib.sha256(target_host.lower().encode("utf-8")).digest()
        start = int.from_bytes(digest[:4], "big") % len(self.script_ids)
        return [self.script_ids[(start + i) % len(self.script_ids)] for i in range(len(self.script_ids))]

    @staticmethod
    def _extract_payload(raw_text: str) -> dict[str, Any]:
        stripped = raw_text.strip()
        if stripped.startswith("{"):
            return json.loads(stripped)
        m_hex = re.search(r'\\x22userHtml\\x22:\\x22(.*?)\\x22,\\x22ncc\\x22', raw_text, re.DOTALL)
        if m_hex:
            outer = bytes(m_hex.group(1), "utf-8").decode("unicode_escape")
            inner = json.loads(f'"{outer}"') if outer.startswith('\\"') or '\\"' in outer else outer
            return json.loads(inner)
        m_uh = re.search(r'"userHtml"\s*:\s*"((?:\\.|[^"\\])*)"', raw_text)
        if m_uh:
            inner = json.loads('"' + m_uh.group(1) + '"')
            return json.loads(inner)
        raise ValueError("Unable to extract Apps Script JSON payload")

    async def _fronted_request(
        self,
        method: str,
        host_header: str,
        path_and_query: str,
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes]:
        sni = self._next_front_domain()
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.google_ip, 443, ssl=self._ssl_ctx, server_hostname=sni),
            timeout=self.connect_timeout,
        )
        try:
            headers = [
                f"{method} {path_and_query} HTTP/1.1",
                f"Host: {host_header}",
                "User-Agent: Mozilla/5.0",
                "Accept: */*",
                "Connection: close",
            ]
            if body:
                headers.append("Content-Type: application/json")
                headers.append(f"Content-Length: {len(body)}")
            wire = ("\r\n".join(headers) + "\r\n\r\n").encode("iso-8859-1") + body
            writer.write(wire)
            await writer.drain()
            return await _read_http_response(reader, self.timeout)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _call_script(self, sid: str, payload_bytes: bytes) -> dict[str, Any]:
        status, headers, body = await self._fronted_request(
            "POST", "script.google.com", f"/macros/s/{sid}/exec", payload_bytes
        )
        # Follow Apps Script 302 echo redirects over domain-fronted TLS
        for _ in range(3):
            if status not in (301, 302, 303, 307, 308):
                break
            loc = headers.get("location", "")
            if not loc:
                break
            sp = urlsplit(loc)
            r_host = sp.hostname or "script.google.com"
            r_path = (sp.path or "/") + (f"?{sp.query}" if sp.query else "")
            status, headers, body = await self._fronted_request("GET", r_host, r_path)

        if status != 200:
            raise RuntimeError(f"Apps Script HTTP {status}")
        data = self._extract_payload(body.decode("utf-8", errors="replace"))
        if data.get("e"):
            raise RuntimeError(str(data["e"]))
        return data

    async def fetch(
        self,
        method: str,
        url: str,
        req_headers: dict[str, str],
        req_body: bytes,
    ) -> tuple[int, list[tuple[str, str]], bytes]:
        sp = urlsplit(url)
        target_host = sp.hostname or "default"
        clean_headers = {
            k: v for k, v in req_headers.items() if k.lower() not in _SKIP_REQ_HEADERS
        }
        payload: dict[str, Any] = {
            "k": self.auth_key,
            "u": url,
            "m": method.upper(),
            "h": clean_headers,
            "r": False,
        }
        if req_body:
            payload["b"] = base64.b64encode(req_body).decode("ascii")
            ct = req_headers.get("content-type") or req_headers.get("Content-Type")
            if ct:
                payload["ct"] = ct
        payload_bytes = json.dumps(payload).encode("utf-8")

        last_err: Exception | None = None
        for sid in self._ordered_script_ids(target_host):
            try:
                data = await self._call_script(sid, payload_bytes)
                resp_status = int(data.get("s", 502))
                raw_b64 = data.get("b") or ""
                resp_bytes = base64.b64decode(raw_b64) if raw_b64 else b""
                if data.get("gz") and resp_bytes:
                    try:
                        resp_bytes = gzip.decompress(resp_bytes)
                    except OSError:
                        pass
                resp_headers: list[tuple[str, str]] = []
                raw_h = data.get("h") or {}
                if isinstance(raw_h, dict):
                    for k, v in raw_h.items():
                        if k.lower() in _SKIP_RESP_HEADERS:
                            continue
                        if isinstance(v, list):
                            for item in v:
                                resp_headers.append((str(k), str(item)))
                        else:
                            resp_headers.append((str(k), str(v)))
                return resp_status, resp_headers, resp_bytes
            except Exception as exc:
                last_err = exc
                log.warning("Script %s… failed for %s: %s (trying next)", sid[:10], target_host, exc)
                continue

        raise RuntimeError(str(last_err or "All Apps Script deployments failed"))


# ── Local HTTP / HTTPS MITM / SOCKS5 Proxy Server ─────────────────────────────

async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await reader.read(65536)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def _tunnel_direct(
    client_r: asyncio.StreamReader,
    client_w: asyncio.StreamWriter,
    host: str,
    port: int,
    timeout: float,
) -> None:
    rem_r, rem_w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
    await asyncio.gather(_pipe(client_r, rem_w), _pipe(rem_r, client_w))


async def _read_http_request(
    reader: asyncio.StreamReader,
    timeout: float,
) -> tuple[str, str, str, dict[str, str], bytes] | None:
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=timeout)
    except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError):
        return None
    lines = head[:-4].decode("iso-8859-1", errors="replace").split("\r\n")
    if not lines or not lines[0].strip():
        return None
    parts = lines[0].split(" ", 2)
    if len(parts) < 2:
        return None
    method, target = parts[0].strip(), parts[1].strip()
    version = parts[2].strip() if len(parts) >= 3 else "HTTP/1.1"
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip()] = v.strip()

    cl = headers.get("Content-Length") or headers.get("content-length")
    body = b""
    if cl and cl.isdigit() and int(cl) > 0:
        body = await asyncio.wait_for(reader.readexactly(int(cl)), timeout=timeout)
    elif "chunked" in (headers.get("Transfer-Encoding") or headers.get("transfer-encoding") or "").lower():
        buf = bytearray()
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=timeout)
            size_hex = line.split(b";", 1)[0].strip()
            try:
                size = int(size_hex, 16)
            except ValueError:
                break
            if size == 0:
                await asyncio.wait_for(reader.readline(), timeout=timeout)
                break
            buf.extend(await asyncio.wait_for(reader.readexactly(size), timeout=timeout))
            await asyncio.wait_for(reader.readexactly(2), timeout=timeout)
        body = bytes(buf)
    return method, target, version, headers, body


def _format_http_response(status: int, headers: list[tuple[str, str]], body: bytes, close: bool = True) -> bytes:
    lines = [f"HTTP/1.1 {status} OK"]
    for k, v in headers:
        if k.lower() in _SKIP_RESP_HEADERS:
            continue
        lines.append(f"{k}: {v}")
    lines.append(f"Content-Length: {len(body)}")
    lines.append("Connection: close" if close else "Connection: keep-alive")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("iso-8859-1", errors="replace") + body


class GASProxyServer:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.host = str(cfg.get("listen_host", "127.0.0.1"))
        if cfg.get("lan_sharing", False) and self.host == "127.0.0.1":
            self.host = "0.0.0.0"
        self.http_port = int(cfg.get("http_port", 8085))
        self.socks5_port = int(cfg.get("socks5_port", 1080))
        self.tcp_timeout = float(cfg.get("tcp_connect_timeout", 15))
        self.policy = DomainPolicy(cfg)
        self.relay = AppsScriptRelay(cfg)
        self.ca = LocalCertAuthority()

    async def _relay_single_http(
        self,
        writer: asyncio.StreamWriter,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes,
    ) -> None:
        sp = urlsplit(url)
        host = sp.hostname or ""
        if self.policy.is_blocked(host):
            writer.write(_format_http_response(403, [("Content-Type", "text/plain")], b"Blocked by GAS-Relay adblock"))
            await writer.drain()
            return
        log.info("RELAY %s %s", method, url)
        status, r_headers, r_body = await self.relay.fetch(method, url, headers, body)
        log.info("-> %d %s (%d bytes)", status, host, len(r_body))
        writer.write(_format_http_response(status, r_headers, r_body, close=True))
        await writer.drain()

    async def _handle_mitm_https(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        host: str,
        port: int,
    ) -> None:
        transport = writer.transport
        loop = asyncio.get_running_loop()
        ssl_ctx = self.ca.ssl_context_for_host(host)
        new_transport = await loop.start_tls(transport, transport.get_protocol(), ssl_ctx, server_side=True)
        # Re-bind StreamReader/StreamWriter cleanly via protocol transport swap
        writer._transport = new_transport  # type: ignore[attr-defined]
        req = await _read_http_request(reader, timeout=30.0)
        if not req:
            return
        method, target, _ver, headers, body = req
        scheme = "https" if port == 443 else "http"
        if target.startswith(("http://", "https://")):
            full_url = target
        else:
            port_part = "" if (scheme == "https" and port == 443) or (scheme == "http" and port == 80) else f":{port}"
            full_url = f"{scheme}://{host}{port_part}{target}"
        await self._relay_single_http(writer, method, full_url, headers, body)

    async def _handle_http_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req = await _read_http_request(reader, timeout=25.0)
            if not req:
                return
            method, target, _ver, headers, body = req
            if method.upper() == "CONNECT":
                if ":" in target:
                    host, port_s = target.rsplit(":", 1)
                    port = int(port_s) if port_s.isdigit() else 443
                else:
                    host, port = target, 443
                host = host.strip("[]")
                if self.policy.is_blocked(host):
                    writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                    await writer.drain()
                    return
                if self.policy.is_direct(host):
                    writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                    await writer.drain()
                    await _tunnel_direct(reader, writer, host, port, self.tcp_timeout)
                    return
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
                await self._handle_mitm_https(reader, writer, host, port)
                return

            # Plain HTTP proxy request
            sp = urlsplit(target)
            host = sp.hostname or headers.get("Host", "").split(":", 1)[0]
            port = sp.port or 80
            url = target if target.startswith("http://") else f"http://{host}{target}"
            if self.policy.is_blocked(host):
                writer.write(_format_http_response(403, [("Content-Type", "text/plain")], b"Blocked by GAS-Relay adblock"))
                await writer.drain()
                return
            if self.policy.is_direct(host):
                rem_r, rem_w = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=self.tcp_timeout)
                path_q = (sp.path or "/") + (f"?{sp.query}" if sp.query else "")
                lines = [f"{method} {path_q} HTTP/1.1"]
                for k, v in headers.items():
                    if k.lower() not in ("proxy-connection", "proxy-authorization"):
                        lines.append(f"{k}: {v}")
                lines.append("Connection: close")
                rem_w.write(("\r\n".join(lines) + "\r\n\r\n").encode("iso-8859-1") + body)
                await rem_w.drain()
                await asyncio.gather(_pipe(reader, rem_w), _pipe(rem_r, writer))
                return
            await self._relay_single_http(writer, method, url, headers, body)
        except Exception as exc:
            log.debug("HTTP handler error: %s", exc)
            try:
                writer.write(_format_http_response(502, [("Content-Type", "text/plain")], f"GAS-Relay error: {exc}".encode()))
                await writer.drain()
            except Exception:
                pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def _handle_socks5_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            greeting = await asyncio.wait_for(reader.readexactly(2), timeout=10.0)
            ver, nmethods = greeting[0], greeting[1]
            if ver != 5:
                return
            await asyncio.wait_for(reader.readexactly(nmethods), timeout=10.0)
            writer.write(b"\x05\x00")
            await writer.drain()

            req_hdr = await asyncio.wait_for(reader.readexactly(4), timeout=10.0)
            if req_hdr[1] != 1:  # Only CONNECT supported
                writer.write(b"\x05\x07\x00\x01\x00\x00\x00\x00\x00\x00")
                await writer.drain()
                return
            atyp = req_hdr[3]
            if atyp == 1:
                host = socket.inet_ntoa(await asyncio.wait_for(reader.readexactly(4), timeout=10.0))
            elif atyp == 3:
                dlen = (await asyncio.wait_for(reader.readexactly(1), timeout=10.0))[0]
                host = (await asyncio.wait_for(reader.readexactly(dlen), timeout=10.0)).decode("utf-8", errors="replace")
            elif atyp == 4:
                host = socket.inet_ntop(socket.AF_INET6, await asyncio.wait_for(reader.readexactly(16), timeout=10.0))
            else:
                return
            port = struct.unpack("!H", await asyncio.wait_for(reader.readexactly(2), timeout=10.0))[0]

            if self.policy.is_blocked(host):
                writer.write(b"\x05\x02\x00\x01\x00\x00\x00\x00\x00\x00")
                await writer.drain()
                return

            writer.write(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
            await writer.drain()

            if self.policy.is_direct(host):
                await _tunnel_direct(reader, writer, host, port, self.tcp_timeout)
                return

            if port == 443:
                await self._handle_mitm_https(reader, writer, host, port)
                return

            req = await _read_http_request(reader, timeout=20.0)
            if req:
                method, target, _ver, headers, body = req
                full_url = target if target.startswith("http://") else f"http://{host}{target}"
                await self._relay_single_http(writer, method, full_url, headers, body)
        except Exception as exc:
            log.debug("SOCKS5 handler error: %s", exc)
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def serve(self) -> None:
        http_srv = await asyncio.start_server(self._handle_http_client, self.host, self.http_port)
        socks_srv = await asyncio.start_server(self._handle_socks5_client, self.host, self.socks5_port)
        log.info("HTTP proxy listening on %s:%d", self.host, self.http_port)
        log.info("SOCKS5 proxy listening on %s:%d", self.host, self.socks5_port)
        log.info("Active Apps Script accounts: %d", len(self.relay.script_ids))
        async with http_srv, socks_srv:
            await asyncio.gather(http_srv.serve_forever(), socks_srv.serve_forever())


# ── Google Front IP Scanner ───────────────────────────────────────────────────

def scan_google_ips(front_domain: str = "www.google.com", timeout: float = 4.0) -> str | None:
    ctx = _build_client_ssl_ctx(True)
    results: list[tuple[float, str]] = []
    for ip in DEFAULT_GOOGLE_IPS:
        t0 = time.monotonic()
        try:
            with socket.create_connection((ip, 443), timeout=timeout) as raw:
                with ctx.wrap_socket(raw, server_hostname=front_domain):
                    ms = (time.monotonic() - t0) * 1000.0
                    results.append((ms, ip))
                    print(f"  OK  {ip:<18} {ms:.0f} ms")
        except Exception as exc:
            print(f"  BAD {ip:<18} ({exc})")
    if not results:
        print("No reachable Google front IP found.")
        return None
    results.sort(key=lambda item: item[0])
    best_ms, best_ip = results[0]
    print(f"Best google_ip: {best_ip} ({best_ms:.0f} ms)")
    return best_ip


# ── CLI Entrypoint ────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gas-relay",
        description="Standalone local HTTP/HTTPS/SOCKS5 proxy relaying through Google Apps Script.",
    )
    parser.add_argument("-c", "--config", default=str(app_paths.CONFIG_PATH), help="Path to config.json")
    parser.add_argument("-p", "--port", type=int, default=None, help="Override HTTP proxy port")
    parser.add_argument("--host", default=None, help="Override listen host")
    parser.add_argument("--socks5-port", type=int, default=None, help="Override SOCKS5 proxy port")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"], default="INFO")
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--install-cert", action="store_true", help="Install the local MITM CA cert and exit")
    parser.add_argument("--uninstall-cert", action="store_true", help="Remove the local MITM CA cert and exit")
    parser.add_argument("--no-cert-check", action="store_true", help="Skip startup CA trust check")
    parser.add_argument("--scan", action="store_true", help="Scan Google front IPs for fastest latency and exit")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level, logging.INFO),
        format="%(asctime)s  %(levelname)-7s [%(name)s]  %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.install_cert:
        ca = LocalCertAuthority()
        ok = install_ca(ca.ca_cert_path)
        sys.exit(0 if ok else 1)

    if args.uninstall_cert:
        ok = uninstall_ca(app_paths.CA_CERT_FILE)
        sys.exit(0 if ok else 1)

    cfg_path = pathlib.Path(args.config)
    if not cfg_path.exists():
        log.error("Config not found: %s", cfg_path)
        sys.exit(1)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    if args.scan:
        best = scan_google_ips(str(cfg.get("front_domain", "www.google.com")))
        sys.exit(0 if best else 1)

    if args.port is not None:
        cfg["http_port"] = args.port
    if args.socks5_port is not None:
        cfg["socks5_port"] = args.socks5_port
    if args.host is not None:
        cfg["listen_host"] = args.host

    if str(cfg.get("auth_key", "")) in _PLACEHOLDER_KEYS:
        log.error("auth_key is missing or placeholder in %s", cfg_path)
        sys.exit(1)

    relay = AppsScriptRelay(cfg)
    if not relay.script_ids:
        log.error("No Google Apps Script Deployment ID configured in %s", cfg_path)
        sys.exit(1)

    if not args.no_cert_check and not is_ca_trusted(app_paths.CA_CERT_FILE):
        log.warning("Local CA certificate is not trusted yet. Run with --install-cert.")

    server = GASProxyServer(cfg)
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        log.info("Shutting down GAS-Relay engine.")


if __name__ == "__main__":
    main()
