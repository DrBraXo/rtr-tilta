#!/usr/bin/env python3
"""Core.jar delta: the entries of the built jar that are new or differ from vanilla.

The release no longer carries a full Core.jar (that is the game's own file). It ships
these entries instead, and the installers inject them into the player's vanilla jar.

    python3 make_delta.py <vanilla Core.jar> <built Core.jar> <mod version> <out.zip> <out.sha256>

The manifest (<out.sha256>) is plain text so a POSIX shell can read it without jq:

    # comment lines
    version 2.20.0
    base <sha256 of the vanilla Core.jar file the delta applies to>
    <sha256 of the entry content>  <entry name>     (one line per entry, sorted by name)

Directory entries (names ending in "/") are listed too, with the sha256 of empty content,
so that vanilla plus the delta has exactly the entry names of the built jar.

    python3 make_delta.py --classes <vanilla Core.jar> <built Core.jar> <out file>

writes the class manifest build.sh puts into Core.jar as tilta/classes.sha256: the same
"<sha256>  <entry name>" lines for the .class entries of the delta only, without version
and base, so it depends on class bytes alone. rtr.tilta.TiltaIntegrity checks them at startup
and names in the game log any class another mod replaced.
"""
import hashlib
import sys
import zipfile

HEADER = (
    "# Tilta Core.jar delta: every entry of the built Core.jar that is new or differs from vanilla.\n"
    "# The installers copy the vanilla Core.jar named by 'base', inject these entries and check\n"
    "# each one against its sha256 below before the result replaces the game's Core.jar.\n"
)
CLASSES_HEADER = (
    "# Tilta classes in Core.jar: the sha256 of every class the mod adds or changes.\n"
    "# rtr.tilta.TiltaIntegrity compares them at startup and names in the game log\n"
    "# every class that another mod replaced or removed.\n"
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def delta_entries(vanilla_path, built_path):
    """[(ZipInfo of the built jar, content)] for entries that vanilla lacks or holds differently."""
    entries = []
    with zipfile.ZipFile(vanilla_path) as vanilla, zipfile.ZipFile(built_path) as built:
        vanilla_names = set(vanilla.namelist())
        for info in built.infolist():
            data = built.read(info)
            if info.filename in vanilla_names and vanilla.read(info.filename) == data:
                continue
            entries.append((info, data))
    return sorted(entries, key=lambda entry: entry[0].filename)


def write_delta_zip(entries, out_path):
    with zipfile.ZipFile(out_path, "w") as out:
        for source, data in entries:
            info = zipfile.ZipInfo(source.filename, date_time=source.date_time)
            info.external_attr = source.external_attr
            info.compress_type = zipfile.ZIP_STORED if source.is_dir() else zipfile.ZIP_DEFLATED
            out.writestr(info, data)


def entry_lines(entries):
    return ["%s  %s\n" % (sha256_bytes(data), info.filename) for info, data in entries]


def write_lines(lines, out_path):
    with open(out_path, "w", encoding="ascii", newline="\n") as out:
        out.writelines(lines)


def write_manifest(entries, version, base_sha, out_path):
    write_lines([HEADER, "version %s\n" % version, "base %s\n" % base_sha] + entry_lines(entries), out_path)


def write_class_manifest(vanilla_path, built_path, out_path):
    classes = [(info, data) for info, data in delta_entries(vanilla_path, built_path)
               if info.filename.endswith(".class")]
    if not classes:
        sys.exit("make_delta.py: the built jar has no classes that differ from vanilla")
    write_lines([CLASSES_HEADER] + entry_lines(classes), out_path)
    print("  classes: %d mod classes listed for the startup integrity check" % len(classes))


def main():
    if sys.argv[1:2] == ["--classes"]:
        if len(sys.argv) != 5:
            sys.exit(__doc__)
        write_class_manifest(*sys.argv[2:])
        return
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    vanilla_path, built_path, version, out_zip, out_manifest = sys.argv[1:]
    if not version or any(c.isspace() for c in version):
        sys.exit("make_delta.py: bad mod version %r" % version)
    entries = delta_entries(vanilla_path, built_path)
    if not entries:
        sys.exit("make_delta.py: the built jar does not differ from vanilla")
    write_delta_zip(entries, out_zip)
    write_manifest(entries, version, sha256_file(vanilla_path), out_manifest)
    files = sum(1 for info, _ in entries if not info.is_dir())
    size = sum(len(data) for _, data in entries)
    print("  delta: %d entries (%d files, %d directories), %d bytes uncompressed"
          % (len(entries), files, len(entries) - files, size))


if __name__ == "__main__":
    main()
