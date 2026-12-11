"""The recipes of transplant/, applied to a tree in memory instead of with debugfs.

scripts/transplant.sh explains the commands. The result has the same files; the image it is
written to (mkext4.py) is laid out differently.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zipentry                                             # noqa: E402
from mkext4 import Node, REG                                # noqa: E402


class RecipeError(Exception):
    pass


def commands(text):
    for number, line in enumerate(text.splitlines(), 1):
        words = line.split()
        if words and not words[0].startswith("#"):
            yield number, words


def changed(data, offset, old, new, what):
    old, new = bytes.fromhex(old), bytes.fromhex(new)
    if len(old) != len(new) or not old:
        raise RecipeError("%s: old and new bytes of different length" % what)
    if bytes(data[offset:offset + len(old)]) != old:
        raise RecipeError("%s: other bytes than expected at 0x%x" % (what, offset))
    data[offset:offset + len(new)] = new


def zip_lines(data, entry, rest):
    """zipentry.lines() works on a file and prints; here as (offset, old, new)."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "apk")
        Path(path).write_bytes(data)
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            zipentry.lines(path, entry, "x", zipentry.triples(rest))
    for line in out.getvalue().splitlines():
        _patch, _x, offset, old, new = line.split()
        yield int(offset, 0), old, new


def apply(tree, text, add, stock=None, vendor=None, when=0):
    """Apply a recipe. add(path), stock(path) and vendor(name) return the contents of a file.

    Files that change get the modification time `when`: Android's package manager looks at it to
    see that a package is another one than before.
    """
    todo = list(commands(text))

    def regular(path, number):
        node = tree.get(path)
        if node is None or node.kind != REG:
            raise RecipeError("line %d: no such file: %s" % (number, path))
        return node

    for number, words in todo:                              # patches first, as in transplant.sh
        if words[0] == "patch":
            node = regular(words[1], number)
            data = bytearray(node.data)
            changed(data, int(words[2], 0), words[3], words[4], "line %d, %s" % (number, words[1]))
            node.data, node.mtime = bytes(data), when or node.mtime
    for number, words in todo:
        if words[0] == "zpatch":
            node = regular(words[1], number)
            data = bytearray(node.data)
            for offset, old, new in zip_lines(bytes(data), words[2], words[3:]):
                changed(data, offset, old, new, "line %d, %s" % (number, words[1]))
            node.data, node.mtime = bytes(data), when or node.mtime

    for number, words in todo:
        what = words[0]
        if what in ("patch", "zpatch"):
            continue
        try:
            if what in ("rm", "rmdir"):
                # debugfs says so and goes on when there is nothing to remove; update-checker.debugfs
                # relies on it.
                if tree.get(words[1]) is not None:
                    tree.remove(words[1])
            elif what == "mkdir":
                tree.put(words[1], Node.dir(0o755, mtime=when))
            elif what == "copy":
                tree.put(words[2], Node.file(regular(words[1], number).data, mtime=when))
            elif what in ("stock", "vendor", "add"):
                source = {"stock": stock, "vendor": vendor, "add": add}[what]
                if source is None:
                    raise RecipeError("line %d: nowhere to take %s from" % (number, words[1]))
                data = source(words[1])
                if not data:
                    raise RecipeError("line %d: empty: %s" % (number, words[1]))
                tree.put(words[2], Node.file(data, int(words[3], 8), int(words[4]), int(words[5]), mtime=when))
            else:
                raise RecipeError("line %d: unknown command: %s" % (number, what))
        except (KeyError, ValueError) as error:
            raise RecipeError("line %d: %s" % (number, error)) from error
    return tree
