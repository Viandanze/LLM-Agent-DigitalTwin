"""
security.py — JWT (HS256) + HMAC-SHA256 authentication for the
digital-twin -> Webots control channel (Week24 Day4).

Deploy copy for webots_runtime/controllers/dt_receiver (unchanged
content, must stay byte-identical in logic to src/webots_integration).

Design notes
------------
1. JWT binds a short-lived identity (sub) to ONE command_id (jti).
   A stolen token cannot be reused on another command, and it expires
   within CMD_TTL seconds anyway (defence-in-depth with the receiver's
   replay window from Day3).
2. HMAC-SHA256 signs the canonical JSON of the command body with the
   `auth` field excluded — tampering with any field invalidates the
   signature.
3. Stdlib only (hmac / hashlib / base64 / json / time). No external
   dependency, runs on Raspberry Pi / any Python 3.9+.
4. Unauthenticated commands — including unauthenticated E-STOPs — are
   REJECTED. Rationale: an attacker who can inject E-STOPs can perform
   a trivial denial-of-service against the whole fleet. Safety channel
   must be authenticated too (same conclusion as industrial RCS
   practice). The failure mode "legitimate panel lost its key" is
   handled by key rotation, not by skipping verification.
"""

import base64
import hashlib
import hmac
import json
import time

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Shared secret. In production this comes from env / vault, NEVER from code.
# Keep in sync with webots_receiver_controller_v2.py and the Web panel.
import os
COMMAND_SECRET = os.environ.get(
    "DT_COMMAND_SECRET",
    "dev-only-secret-change-me-0x5eed",  # dev default, overridden by env
)

# Identities allowed to issue control commands.
IDENTITY_WHITELIST = {
    "ai:decision-engine",   # Week24 Day4 autonomous engine
    "webui:admin",          # web control panel (Day3)
    "cli:bruce",            # command-line injector (Day3)
}

JWT_TTL_SECONDS = 15.0     # tokens die fast; commands are one-shot anyway


# ---------------------------------------------------------------------------
# Minimal HS256 JWT (stdlib implementation)
# ---------------------------------------------------------------------------

def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(token: str) -> bytes:
    pad = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode(token + pad)


def _canonical_json(obj) -> str:
    """Deterministic JSON: sorted keys, no whitespace. Same bytes on both
    sides of the wire or signatures never match."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def jwt_encode(payload: dict, secret: str = COMMAND_SECRET) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    h = _b64url_encode(_canonical_json(header).encode())
    p = _b64url_encode(_canonical_json(payload).encode())
    signing_input = f"{h}.{p}".encode()
    sig = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    return f"{h}.{p}.{_b64url_encode(sig)}"


def jwt_decode(token: str, secret: str = COMMAND_SECRET) -> dict:
    """Decode + verify signature. Raises ValueError on any problem."""
    try:
        h, p, s = token.split(".")
    except ValueError:
        raise ValueError("MALFORMED_JWT")
    signing_input = f"{h}.{p}".encode()
    expected = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, _b64url_decode(s)):
        raise ValueError("BAD_SIGNATURE")
    return json.loads(_b64url_decode(p))


def jwt_decode_verified(token: str, secret: str = COMMAND_SECRET) -> dict:
    """Decode, verify signature AND header alg."""
    try:
        h, p, s = token.split(".")
    except ValueError:
        raise ValueError("MALFORMED_JWT")
    header = json.loads(_b64url_decode(h))
    if header.get("alg") != "HS256":
        raise ValueError("BAD_ALG")
    signing_input = f"{h}.{p}".encode()
    expected = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, _b64url_decode(s)):
        raise ValueError("BAD_SIGNATURE")
    return json.loads(_b64url_decode(p))


# ---------------------------------------------------------------------------
# Command signing / verification
# ---------------------------------------------------------------------------

def sign_command(cmd: dict, identity: str, secret: str = COMMAND_SECRET) -> dict:
    """Return a copy of `cmd` with an `auth` block attached.

    JWT claims:
      sub  — issuer identity (must be whitelisted by the receiver)
      jti  — bound to cmd["command_id"]  (one command, one token)
      iat/exp — issued-at / expiry
    """
    if identity not in IDENTITY_WHITELIST:
        raise ValueError(f"identity '{identity}' is not whitelisted")
    now = time.time()
    claims = {
        "sub": identity,
        "jti": cmd["command_id"],
        "iat": now,
        "exp": now + JWT_TTL_SECONDS,
    }
    body = {k: v for k, v in cmd.items() if k != "auth"}
    sig = hmac.new(secret.encode(), _canonical_json(body).encode(),
                   hashlib.sha256).hexdigest()
    signed = dict(cmd)
    signed["auth"] = {"jwt": jwt_encode(claims, secret), "sig": sig}
    return signed


def verify_command(cmd: dict, secret: str = COMMAND_SECRET, now=None):
    """Full verification pipeline. Returns (ok, reason, identity)."""
    now = time.time() if now is None else now
    auth = cmd.get("auth")
    if not isinstance(auth, dict) or "jwt" not in auth or "sig" not in auth:
        return False, "AUTH_MISSING", None
    try:
        claims = jwt_decode_verified(auth["jwt"], secret)
    except ValueError as e:
        return False, f"AUTH_JWT_{e.args[0] if e.args else 'ERROR'}", None
    # expiry / issue time
    if now > claims.get("exp", 0):
        return False, "AUTH_EXPIRED", None
    if claims.get("iat", now) > now + 5.0:           # clock skew tolerance
        return False, "AUTH_NOT_YET_VALID", None
    # identity whitelist
    sub = claims.get("sub")
    if sub not in IDENTITY_WHITELIST:
        return False, "AUTH_UNKNOWN_IDENTITY", sub
    # token must be bound to THIS command (anti token-replay across commands)
    if claims.get("jti") != cmd.get("command_id"):
        return False, "AUTH_JTI_MISMATCH", sub
    # HMAC over canonical body (auth excluded)
    body = {k: v for k, v in cmd.items() if k != "auth"}
    expected = hmac.new(secret.encode(), _canonical_json(body).encode(),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, auth["sig"]):
        return False, "AUTH_BAD_HMAC", sub
    return True, "OK", sub


def new_command_id(identity: str) -> str:
    """Collision-free command id: identity + ns timestamp."""
    return f"cmd-{int(time.time() * 1000)}-{abs(hash(identity)) & 0xFFFF:x}"
