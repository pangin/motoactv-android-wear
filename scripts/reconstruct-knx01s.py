#!/usr/bin/env python3
"""Replay only the pinned KNX01S OTA's /system files on the pristine KGW42N donor.

No updater execution, device access, or transformation of a mounted system.
The output recipe is consumed by transplant.sh in a separate invocation.
"""
import argparse
import bz2
from hashlib import sha1, sha256
from pathlib import Path
import re
import shutil
import stat
import subprocess
import struct
import zipfile
import zlib

from ext4 import Ext4

OTA_SHA256 = "183ac30db771b032ce75064bbf79d12c9ffb42c2fac72479bea0fd17ac9b4469"
BASE_BOOT_SHA1 = "19549de458a0d78e34dc7baf37a0155416f163e5"
BOOT_SHA1 = "fe0b36cb6f75d3de22f69560a647ca2278f4764f"
BOOT_SIZE = 4450304
DONOR_SHA256 = "3f213d695e0f1f5a8b15cf25a3f48a66eb00326d8c6e0389aaba70c290d14446"
SOURCE = "motorola/metallica/minnow:4.4W.1/KGW42N/1387258:user/release-keys"
TARGET = "motorola/metallica/minnow:4.4W.2/KNX01S/1526154:user/release-keys"
PATH = r"[A-Za-z0-9_.+/-]+"
PATCH = re.compile(
    rf'apply_patch\("(/system/{PATH})",\s*"-",\s*([a-f0-9]{{40}}), (\d+),'
    rf'\s*([a-f0-9]{{40}}), package_extract_file\("(patch/system/{PATH})"\)\);'
)
# Bounds from the verified OTA; also avoid unbounded lengths in patch parsing.
MAX_SIZE = 64 * 1024 * 1024


def require(condition, description):
    if not condition:
        raise ValueError(description)


def signed64(data):
    return int.from_bytes(data, "little", signed=False) if not data[7] & 128 else (
        -(int.from_bytes(data, "little", signed=False) & ((1 << 63) - 1))
    )


def bsdiff(old, patch, expected=None):
    require(len(patch) >= 32 and patch[:8] == b"BSDIFF40", "not BSDIFF40")
    clen, dlen, out = [signed64(patch[i:i+8]) for i in (8, 16, 24)]
    require(0 <= clen <= len(patch)-32 and 0 <= dlen <= len(patch)-32-clen
            and 0 <= out <= MAX_SIZE and (expected is None or out == expected),
            "invalid BSDIFF40 sizes")
    control = bz2.decompress(patch[32:32+clen])
    diff = bz2.decompress(patch[32+clen:32+clen+dlen])
    # For IMGDIFF2, the bytes past this bzip stream are other subpatches.
    extra = bz2.BZ2Decompressor().decompress(patch[32+clen+dlen:])
    result = bytearray()
    i = di = ei = src = 0
    while len(result) < out:
        require(i+24 <= len(control), "truncated BSDIFF40 control")
        x, y, shift = [signed64(control[j:j+8]) for j in (i, i+8, i+16)]
        i += 24
        require(x >= 0 and y >= 0 and len(result)+x+y <= out
                and di+x <= len(diff) and ei+y <= len(extra), "invalid BSDIFF40 control")
        part = bytearray(diff[di:di+x])
        for pos in range(max(src, 0), min(src+x, len(old))):
            j = pos-src
            part[j] = (part[j]+old[pos]) & 255
        result.extend(part)
        result.extend(extra[ei:ei+y])
        di += x
        ei += y
        src += x+shift
    return bytes(result)


def imgdiff(old, patch, expected):
    require(patch[:8] == b"IMGDIFF2" and len(patch) >= 12, "not IMGDIFF2")
    count, = struct.unpack_from("<I", patch, 8)
    require(count <= (len(patch)-12)//4, "invalid IMGDIFF2 count")
    result = bytearray()
    i = 12
    for _ in range(count):
        typ, = struct.unpack_from("<I", patch, i)
        i += 4
        if typ == 3:
            size, = struct.unpack_from("<I", patch, i)
            i += 4
            require(i+size <= len(patch), "truncated IMGDIFF2 raw chunk")
            result.extend(patch[i:i+size])
            i += size
        elif typ in (0, 2):
            start, size, offset = struct.unpack_from("<3Q", patch, i)
            i += 24
            require(start+size <= len(old) and 0 <= offset < len(patch),
                    "invalid IMGDIFF2 source or patch range")
            source = old[start:start+size]
            if typ == 0:
                result.extend(bsdiff(source, patch[offset:]))
            else:
                expanded, target, level, method, bits, mem, strategy = struct.unpack_from(
                    "<2Q5i", patch, i)
                i += 36
                require(expanded <= MAX_SIZE and target <= MAX_SIZE, "IMGDIFF2 chunk too large")
                inflate = zlib.decompressobj(-15)
                source = inflate.decompress(source, expanded+1)
                require(inflate.eof and len(source) == expanded and not inflate.unused_data,
                        "unexpected IMGDIFF2 decompressed source length")
                data = bsdiff(source, patch[offset:], target)
                compress = zlib.compressobj(level, method, bits, mem, strategy)
                result.extend(compress.compress(data) + compress.flush())
        else:
            raise ValueError(f"unsupported IMGDIFF2 chunk type {typ}")
        require(len(result) <= expected, "IMGDIFF2 target too long")
    require(len(result) == expected, "incorrect IMGDIFF2 target size")
    return bytes(result)


def read_image(fs, path):
    inode = fs.lookup(path)
    require(inode is not None and stat.S_ISREG(inode["mode"]), f"missing donor file: {path}")
    return fs.read(inode)


def props(data):
    return dict(line.split("=", 1) for line in data.decode().splitlines()
                if "=" in line and not line.startswith("#"))


def metadata(script, path):
    out = None
    for m in re.finditer(r'(set_metadata(?:_recursive)?)\("([^"]+)",\s*(.*?)\);', script, re.S):
        fn, prefix, args = m.groups()
        if path == prefix or (fn.endswith("_recursive") and path.startswith(prefix+"/")):
            vals = dict(re.findall(r'"(uid|gid|fmode|mode)",\s*([0-9]+)', args))
            out = (vals.get("fmode", vals.get("mode")), vals["uid"], vals["gid"])
    require(out and out[0], f"no OTA file metadata for {path}")
    return out


def system_path(path):
    require(re.fullmatch(PATH, path) and path.startswith("/system/") and
            not any(part in ("", ".", "..") for part in path[1:].split("/")),
            f"unsupported system path {path}")
    return path.removeprefix("/system")


def restore(ota, donor, private, output, tools_image=None):
    require(sha256(ota.read_bytes()).hexdigest() == OTA_SHA256, "unexpected OTA SHA-256")
    require(hash_path(donor) == DONOR_SHA256, "unexpected pristine donor SHA-256")
    fs = Ext4(donor)
    require(props(read_image(fs, "build.prop")).get("ro.build.fingerprint") == SOURCE,
            "source must be the pristine KGW42N donor")
    recipe = ["# Generated from pinned KNX01S OTA by scripts/reconstruct-knx01s.py.",
              "# Donor system content only: no boot, recovery, or bootloader actions."]
    sidecar = ["path\tbytes\tsha1"]
    changes = {}
    deletes = set()
    with zipfile.ZipFile(ota) as z:
        info = props(z.read("META-INF/com/android/metadata"))
        require(info.get("pre-device") == "minnow" and info.get("pre-build") == SOURCE
                and info.get("post-build") == TARGET, "unexpected OTA metadata")
        script = z.read("META-INF/com/google/android/updater-script").decode()
        entries = PATCH.findall(script)
        require(len(entries) == 338 and len({x[0] for x in entries}) == 338,
                "unexpected number of system patch commands")
        kinds = {}
        for path, target_sha, size, source_sha, entry in entries:
            rel = system_path(path)
            old = read_image(fs, rel)
            require(sha1(old).hexdigest() == source_sha, f"source SHA-1 mismatch: {path}")
            p = z.read(entry)
            kinds[p[:8]] = kinds.get(p[:8], 0)+1
            try:
                out = (imgdiff if p.startswith(b"IMGDIFF2") else bsdiff)(old, p, int(size))
                require(len(out) == int(size) and sha1(out).hexdigest() == target_sha,
                        "target checksum mismatch")
            except (ValueError, EOFError, struct.error, zlib.error) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            changes[path] = out
        for n in z.namelist():
            if n.startswith("system/") and not n.endswith("/"):
                path = "/"+n
                system_path(path)
                require(path not in changes, f"duplicate change: {path}")
                changes[path] = z.read(n)
        for call in re.findall(r'\bdelete\((.*?)\);', script, re.S):
            deletes.update(re.findall(r'"(/system/[^"]+)"', call))
        require(len(deletes) == 13 and len(changes) == 348,
                "unexpected count of deletion or replacement commands")
        require(props(changes["/system/build.prop"]).get("ro.build.fingerprint") == TARGET,
                "patched build fingerprint mismatch")
    for path in sorted(deletes | changes.keys()):
        rel = system_path(path)
        ino = fs.lookup(rel)
        if ino is not None:
            require(stat.S_ISREG(ino["mode"]), f"not a regular file: {path}")
            recipe.append(f"rm {rel}")
    require(output.resolve().is_relative_to(private.resolve()), "output must be within private directory")
    require(re.fullmatch(PATH, output.resolve().relative_to(private.resolve()).as_posix()),
            "use a simple relative stage path under private directory")
    output.mkdir(parents=True, exist_ok=False)
    for i, (path, value) in enumerate(sorted(changes.items())):
        rel = system_path(path)
        f = output / f"{i:04}.bin"
        f.write_bytes(value)
        mode, uid, gid = metadata(script, path)
        recipe.append(f"add private/{f.relative_to(private).as_posix()} {rel} {mode} {uid} {gid}")
        sidecar.append(f"{rel}\t{len(value)}\t{sha1(value).hexdigest()}")
    (output/"donor.debugfs").write_text("\n".join(recipe)+"\n", encoding="ascii")
    (output/"files.tsv").write_text("\n".join(sidecar)+"\n", encoding="ascii")
    print(f"Verified {len(entries)} OTA targets: {kinds}; staged {len(changes)} files.")
    if tools_image is not None:
        verify_image(assemble_image(donor, output, recipe, tools_image), changes, deletes, script)
    print("Skipped boot, bootloader, and recovery writes; no device accessed.")



def restore_boot(ota, base, output):
    """KNX01S's boot.img, for the ramdisk in it: slot/kgw42n/build.sh --build KNX01S takes it."""
    require(hash_path(ota) == OTA_SHA256, "unexpected OTA SHA-256")
    old = base.read_bytes()
    require(sha1(old).hexdigest() == BASE_BOOT_SHA1, "unexpected pristine KGW42N boot.img")
    with zipfile.ZipFile(ota) as z:
        new = imgdiff(old, z.read("patch/boot.img.p"), BOOT_SIZE)
    require(sha1(new).hexdigest() == BOOT_SHA1, "unexpected KNX01S boot.img")
    with output.open("xb") as file:
        file.write(new)
    print(f"{output}: {len(new)} bytes, SHA-1 {BOOT_SHA1}. Not for flashing: it is the Moto 360's.")


def hash_path(path):
    digest = sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()

def verify_image(image, changes, removed, script):
    fs = Ext4(image)
    for path, expected in changes.items():
        ino = fs.lookup(system_path(path))
        require(ino is not None and stat.S_ISREG(ino["mode"]), f"missing or wrong type: {path}")
        mode, uid, gid = metadata(script, path)
        require((ino["mode"] & 0o7777, ino["uid"], ino["gid"]) ==
                (int(mode, 8), int(uid), int(gid)), f"mode or ownership mismatch: {path}")
        require(fs.read(ino) == expected, f"assembled file content mismatch: {path}")
    for path in removed - changes.keys():
        require(fs.lookup(system_path(path)) is None, f"removed path still present: {path}")
    print(f"Reopened ext4: verified {len(changes)} contents, owners and modes; expected removals")
    print(f"SHA-256 {hash_path(image)} {image.name}")


def assemble_image(base, output, recipe, tools_image):
    image = output / "system-knx01s-donor.img"
    with base.open("rb") as underlying, image.open("xb") as file:
        shutil.copyfileobj(underlying, file)
    commands = []
    for line in recipe:
        if line.startswith("rm "):
            commands.append(line)
        elif line.startswith("add "):
            _, source, target, mode, uid, gid = line.split()
            commands.extend((f"write /work/{Path(source).name} {target}",
                             f"sif {target} mode 0{0o100000 | int(mode, 8):o}",
                             f"sif {target} uid {uid}", f"sif {target} gid {gid}"))
    (output / "assemble.debugfs").write_bytes(("\n".join(commands)+"\n").encode("ascii"))
    # On Docker Desktop, bind only the scratch directory, never the pristine base image.
    subprocess.run([
        "docker", "run", "--rm", "--network", "none", "--mount",
        f"type=bind,src={output.resolve()},dst=/work", tools_image, "sh", "-ec",
        "debugfs -w -f /work/assemble.debugfs /work/system-knx01s-donor.img "
        ">/work/assemble.log 2>&1; "
        "rc=0; e2fsck -fp /work/system-knx01s-donor.img || rc=$?; [ \"$rc\" -le 1 ]; "
        "e2fsck -fn /work/system-knx01s-donor.img",
    ], check=True)
    return image

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ota", type=Path)
    parser.add_argument("donor", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--assemble", metavar="TOOLS_IMAGE", help="also assemble and validate ext4 with this Docker image")
    parser.add_argument("--boot", type=Path, metavar="KGW42N_BOOT", help="also rebuild KNX01S's boot.img from KGW42N's, as boot.img in the output directory")
    args = parser.parse_args()
    restore(args.ota, args.donor, args.private, args.output, args.assemble)
    if args.boot is not None:
        restore_boot(args.ota, args.boot, args.output / "boot.img")


if __name__ == "__main__":
    main()
