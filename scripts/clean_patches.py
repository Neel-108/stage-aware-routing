"""D7 cleaning of repair patches (D7, D13a).

Removes only newly added files that are on the D7 list: environment material the
agent created or downloaded (mamba_root/, toolchain/, micromamba, build.log,
build2.log, mpmath.tar.gz, mpmath-1.3.0/). Modifications to existing files,
deleted files and every other new file (helper scripts included) are kept byte for byte.
The original run file is never changed. The cleaned copy and the list of removed paths
are written to new files.
"""
import argparse
import json
import os
import re
import sys

# Folders (path prefixes) and single files at the repository root that D7 removes.
D7_FOLDERS = ("mamba_root/", "toolchain/", "mpmath-1.3.0/")
D7_FILES = ("micromamba", "build.log", "build2.log", "mpmath.tar.gz")

# Header of one file section. Git writes "a/path b/path", with quotes when the path has special characters.
HEADER = re.compile(r'^diff --git (?:"a/((?:[^"\\]|\\.)*)"|a/(\S+)) (?:"b/((?:[^"\\]|\\.)*)"|b/(\S+))$')


def split_sections(diff):
    """Split a unified diff into file sections. Joining the sections gives the diff back exactly."""
    parts = re.split(r"(?m)^(?=diff --git )", diff)
    if parts and parts[0] == "":
        parts = parts[1:]
    if "".join(parts) != diff:
        raise ValueError("diff could not be split without loss")
    return parts


def section_info(section):
    """Return (path, is_new_file) for one file section."""
    first = section.split("\n", 1)[0]
    # The mode lines come before the first hunk or binary marker.
    head = re.split(r"(?m)^(?:@@|GIT binary patch|Binary files )", section, maxsplit=1)[0]
    is_new = bool(re.search(r"(?m)^new file mode ", head))
    m = HEADER.match(first)
    if m and m.group(3):
        path = bytes(m.group(3), "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8")
        return path, is_new
    # Unquoted paths may contain spaces. For added or modified files both paths are equal:
    # "a/<path> b/<path>", so the path is the first half of the rest of the line.
    rest = first[len("diff --git "):] if first.startswith("diff --git ") else ""
    n = (len(rest) - 5) // 2
    if rest.startswith("a/") and len(rest) == 2 * n + 5 and rest[2 + n:5 + n] == " b/" and rest[2:2 + n] == rest[5 + n:]:
        return rest[2:2 + n], is_new
    if m:
        return m.group(4), is_new
    raise ValueError(f"unexpected section header: {first[:80]!r}")


def is_d7(path):
    return path.startswith(D7_FOLDERS) or path in D7_FILES


def clean_diff(diff):
    """Return (cleaned diff, removed paths). Only new files on the D7 list are removed."""
    kept, removed = [], []
    for s in split_sections(diff or ""):
        path, new = section_info(s)
        if new and is_d7(path):
            removed.append(path)
        else:
            kept.append(s)
    cleaned = "".join(kept)
    # Check: every kept section appears unchanged and in the same order.
    if [s for s in split_sections(cleaned)] != kept:
        raise ValueError("cleaned diff does not match the kept sections")
    return cleaned, removed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", required=True, help="original baseline.jsonl (read only)")
    ap.add_argument("--out", required=True, help="new file for the cleaned rows")
    ap.add_argument("--removed", required=True, help="new JSON file listing removed paths per task")
    a = ap.parse_args(argv)
    if os.path.abspath(a.run) in (os.path.abspath(a.out), os.path.abspath(a.removed)):
        sys.exit("STOP: output would overwrite the original run file")
    rows = [json.loads(l) for l in open(a.run, encoding="utf-8") if l.strip()]
    report, out_rows = {}, []
    for r in rows:
        cleaned, removed = clean_diff(r.get("predicted_diff"))
        c = dict(r)
        if removed:
            c["predicted_diff"] = cleaned
            c["changed_files"] = [p for p in (r.get("changed_files") or []) if p not in set(removed)]
            report[r["instance_id"]] = removed
        c["d7_removed"] = removed
        out_rows.append(c)
    # "x" creates new files only, so earlier outputs are never overwritten.
    with open(a.out, "x", encoding="utf-8") as f:
        for c in out_rows:
            f.write(json.dumps(c) + "\n")
    with open(a.removed, "x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    n = sum(len(v) for v in report.values())
    print(f"{a.run}: {len(rows)} rows | tasks cleaned {len(report)} | paths removed {n}")
    for t, paths in report.items():
        tops = sorted({p.split("/")[0] for p in paths})
        print(f"   {t}: {len(paths)} removed, top-level {tops}")


if __name__ == "__main__":
    main()
