#!/usr/bin/env python3
"""apkinfo.py - package name and version of APKs, read straight from a system image.

  apkinfo.py <image> [directory ...]        default directories: app priv-app

Reads the binary AndroidManifest.xml of every .apk under the given directories of an
ext2/3/4 image and prints package, versionName, versionCode and the SDK levels. Standard library only.
"""

import io
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ext4

RES_STRING_POOL, RES_XML_START_ELEMENT = 0x0001, 0x0102
TYPE_STRING, TYPE_INT_DEC, TYPE_INT_HEX = 0x03, 0x10, 0x11
UTF8_FLAG = 0x100


def parse_strings(data, off):
    _type, header_size, size, count, _styles, flags, strings_start, _styles_start = struct.unpack_from("<HHIIIIII", data, off)
    offsets = struct.unpack_from("<%dI" % count, data, off + header_size)
    out = []
    for o in offsets:
        p = off + strings_start + o
        if flags & UTF8_FLAG:
            n = data[p]; p += 1
            if n & 0x80:
                p += 1
            n = data[p]; p += 1
            if n & 0x80:
                n = ((n & 0x7F) << 8) | data[p]; p += 1
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            n, = struct.unpack_from("<H", data, p); p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]; p += 2
            out.append(data[p:p + n * 2].decode("utf-16le", "replace"))
    return out, off + size


def manifest_attributes(data):
    """Return {element name: {attribute name: value}} for the first occurrence of each element."""
    strings, off = [], 8
    found = {}
    while off + 8 <= len(data):
        ctype, header_size, size = struct.unpack_from("<HHI", data, off)
        if size == 0:
            break
        if ctype == RES_STRING_POOL:
            strings, _ = parse_strings(data, off)
        elif ctype == RES_XML_START_ELEMENT:
            _ns, name, _attr_start, attr_size, attr_count = struct.unpack_from("<IIHHH", data, off + header_size)
            element = strings[name]
            attrs = {}
            base = off + header_size + 20
            for i in range(attr_count):
                _ans, aname, raw, _vsize, _res0, vtype, vdata = struct.unpack_from("<IIIHBBI", data, base + i * attr_size)
                if vtype == TYPE_STRING:
                    attrs[strings[aname]] = strings[vdata] if vdata < len(strings) else ""
                elif vtype in (TYPE_INT_DEC, TYPE_INT_HEX):
                    attrs[strings[aname]] = vdata
                elif raw != 0xFFFFFFFF and raw < len(strings):
                    attrs[strings[aname]] = strings[raw]
            found.setdefault(element, attrs)
        off += size
    return found


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    fs = ext4.Ext4(sys.argv[1])
    wanted = tuple("/" + d.strip("/") + "/" for d in (sys.argv[2:] or ["app", "priv-app"]))
    print("package\tversionName\tversionCode\tminSdk\ttargetSdk\tbytes\tpath")
    for path, ino in fs.walk():
        if not path.endswith(".apk") or not path.startswith(wanted):
            continue
        try:
            apk = zipfile.ZipFile(io.BytesIO(fs.read(ino)))
            el = manifest_attributes(apk.read("AndroidManifest.xml"))
        except Exception as e:                                # a damaged or unusual APK: say so and go on
            print("?\t?\t?\t?\t?\t%d\t%s\t(%s)" % (ino["size"], path, e))
            continue
        m, sdk = el.get("manifest", {}), el.get("uses-sdk", {})
        print("%s\t%s\t%s\t%s\t%s\t%d\t%s" % (m.get("package", "?"), m.get("versionName", "?"), m.get("versionCode", "?"),
                                             sdk.get("minSdkVersion", "?"), sdk.get("targetSdkVersion", "?"), ino["size"], path))


if __name__ == "__main__":
    main()
