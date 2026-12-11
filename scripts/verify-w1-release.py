#!/usr/bin/env python3
"""Verify a W.1 source tag against an independently acquired owner key, without checkout."""
import argparse
import base64
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile

TAG = re.compile(r"motoactv-w1-([1-9][0-9]{0,5})", re.ASCII)
OID = re.compile(rb"(?:[0-9a-f]{40}|[0-9a-f]{64})")
ARMOR = b"-----BEGIN SSH SIGNATURE-----"
END_ARMOR = b"-----END SSH SIGNATURE-----\n"
PRINCIPAL = "motoactv-release"
LIMIT = 64 * 1024


class Rejected(Exception):
    pass


def number(tag):
    match = TAG.fullmatch(tag)
    if not match:
        raise Rejected("not a stable W.1 tag (expected motoactv-w1-N)")
    return int(match.group(1))


def owner_key(path):
    with Path(path).open("rb") as f:
        key = f.read(1025)
    if len(key) > 1024 or len(key.splitlines()) != 1:
        raise Rejected("expected one OpenSSH Ed25519 public key")
    parts = key.split(maxsplit=2)
    if len(parts) < 2 or parts[0] != b"ssh-ed25519":
        raise Rejected("expected one OpenSSH Ed25519 public key")
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except ValueError as error:
        raise Rejected("invalid Ed25519 public key") from error
    kind = b"ssh-ed25519"
    prefix = struct.pack(">I", len(kind)) + kind + struct.pack(">I", 32)
    if not blob.startswith(prefix) or len(blob) != len(prefix) + 32:
        raise Rejected("invalid Ed25519 public key")
    return parts[0] + b" " + parts[1]


def git(repo, *args):
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")
    p = subprocess.run(["git", "--no-replace-objects", "-C", str(repo), *args],
                       env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    if p.returncode:
        raise Rejected("Git lookup failed: " + args[0])
    return p.stdout


def resolve(repo, tag):
    ref = "refs/tags/" + tag
    identity = git(repo, "rev-parse", "--verify", ref).strip()
    if not OID.fullmatch(identity):
        raise Rejected("invalid tag object ID")
    identity = identity.decode("ascii")
    if git(repo, "cat-file", "-t", identity).strip() != b"tag":
        raise Rejected("tag is not annotated and signed")
    if int(git(repo, "cat-file", "-s", identity).strip()) > LIMIT:
        raise Rejected("tag object is too large")
    data = git(repo, "cat-file", "tag", identity)
    if len(data) > LIMIT:
        raise Rejected("tag object is too large")
    body, sep, signature = data.rpartition(b"\n" + ARMOR + b"\n")
    if not sep or not signature.endswith(END_ARMOR):
        raise Rejected("missing Git SSH signature")
    header = body.split(b"\n\n", 1)[0].splitlines()
    if (len(header) != 4 or not header[0].startswith(b"object ")
            or header[1] != b"type commit" or header[2] != b"tag " + tag.encode("ascii")
            or not header[3].startswith(b"tagger ")):
        raise Rejected("signed tag does not bind this name directly to a commit")
    target = header[0][7:]
    if not OID.fullmatch(target):
        raise Rejected("invalid signed commit ID")
    target = target.decode("ascii")
    if git(repo, "cat-file", "-t", target).strip() != b"commit":
        raise Rejected("signed target is not a commit")
    return target, body + b"\n", ARMOR + b"\n" + signature


def verify(repo, tag, key_path, minimum, expected=None):
    if number(tag) < minimum:
        raise Rejected("release would be a rollback")
    key = owner_key(key_path)
    commit, payload, signature = resolve(repo, tag)
    if expected is not None and commit != expected:
        raise Rejected("signed tag differs from the separately reviewed commit")
    program = shutil.which("ssh-keygen")
    if not program:
        raise Rejected("OpenSSH ssh-keygen with -Y verify is required")
    with tempfile.TemporaryDirectory(prefix="actv-verify-") as folder:
        signers = Path(folder) / "allowed-signers"
        sig = Path(folder) / "tag.sig"
        signers.write_bytes(PRINCIPAL.encode("ascii") + b" " + key + b"\n")
        sig.write_bytes(signature)
        p = subprocess.run([program, "-Y", "verify", "-f", str(signers), "-I", PRINCIPAL,
                            "-n", "git", "-s", str(sig)],
                           input=payload, capture_output=True, timeout=10)
        if p.returncode:
            raise Rejected("tag signature does not verify with the pinned owner key")
    return commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--trusted-key", type=Path, required=True,
                        help="independently obtained Ed25519 owner public key")
    parser.add_argument("--min-release", type=int, required=True,
                        help="minimum accepted release number (known-good baseline)")
    parser.add_argument("--expected-commit", help="optional exact, independently reviewed commit")
    args = parser.parse_args()
    if not 1 <= args.min_release <= 999999:
        parser.error("--min-release must be between 1 and 999999")
    if args.expected_commit and not OID.fullmatch(args.expected_commit.encode("utf-8")):
        parser.error("--expected-commit must be a full lowercase object ID")
    try:
        print(verify(args.repo, args.tag, args.trusted_key, args.min_release, args.expected_commit))
    except (OSError, ValueError, subprocess.TimeoutExpired, Rejected) as error:
        parser.exit(1, f"Release rejected: {error}\n")


if __name__ == "__main__":
    main()
