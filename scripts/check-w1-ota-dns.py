#!/usr/bin/env python3
"""Check KGW42N shell resolution of the Releases host without requiring an ICMP reply."""
import argparse
import hashlib
import ipaddress
from pathlib import Path
import re
import subprocess
import sys
import tempfile


HOST = "api.github.com"
LEAN_PING_SHA256 = "afbfa1ab0cbcffd56a9b605c5e7c41f787161db6b3aa847ce94399aa4787fda6"


def classify(output, digest):
    lines = output.replace("\r", "").strip().splitlines()
    for line in lines:
        header = re.match(r"^PING api\.github\.com\s*\(([0-9a-fA-F:.]+)\)", line)
        if header:
            try:
                ipaddress.ip_address(header.group(1))
            except ValueError:
                continue
            return "resolved"
    # This binary saves the ICMP socket errno, resolves the hostname, and
    # exits on a null hostent before it can print the saved socket error.
    if digest == LEAN_PING_SHA256 and lines == ["ping: icmp open socket: Operation not permitted"]:
        return "resolved"
    if lines == ["ping: unknown host " + HOST]:
        return "unknown-host"
    return "inconclusive"


def check(serial):
    adb = ["adb", "-s", serial]
    build = subprocess.check_output(adb + ["shell", "getprop ro.build.id"], timeout=4)
    if build.strip() != b"KGW42N":
        return "inconclusive"
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "ping"
        subprocess.run(adb + ["pull", "/system/bin/ping", str(binary)], check=True,
                       stdout=subprocess.DEVNULL, timeout=5)
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    run = subprocess.run(adb + ["shell", "/system/bin/ping -c 1 -w 2 -W 1 " + HOST + " 2>&1"],
                         capture_output=True, timeout=7)
    return classify(run.stdout.decode(errors="replace"), digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="ADB serial of the watch")
    args = parser.parse_args()
    try:
        result = check(args.serial)
    except (OSError, subprocess.SubprocessError):
        result = "inconclusive"
    print(result)
    sys.exit({"resolved": 0, "unknown-host": 1, "inconclusive": 2}[result])
