"""Host-side byte edits. Input is provided by the caller, no device or network I/O."""

DESKTOP = b"/usr/share/applications/org.kde.plasma.keyboard.desktop"


def adjust_kde(data, group, changes):
    # Only touch whole lines in one simple group. Refuse immutable/ambiguous settings.
    if b"\x00" in data or b"[$i]" in data:
        raise ValueError("locked or binary KConfig")
    nl = b"\r\n" if b"\r\n" in data else b"\n"
    lines = data.splitlines(True)
    section = b"[" + group + b"]"
    markers = [i for i, line in enumerate(lines) if line.strip() == section]
    if len(markers) > 1:
        raise ValueError("duplicate KConfig group")
    if not markers:
        if data and not data.endswith(b"\n"):
            lines.append(nl)
        lines.append(section + nl)
        markers = [len(lines) - 1]
    start = markers[0] + 1
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith(b"[")), len(lines))
    for key, (value, allowed) in changes.items():
        hits = [
            i for i in range(start, end) if lines[i].split(b"=", 1)[0].strip().split(b"[", 1)[0] == key
        ]
        if len(hits) > 1:
            raise ValueError("duplicate KConfig entry")
        if hits:
            i = hits[0]
            actual, sep, old = lines[i].partition(b"=")
            if not sep or actual not in (key, key + b"[$e]") or old.strip() not in (*allowed, value):
                raise ValueError("existing user choice, inspect " + key.decode())
            if old.strip() != value:
                lines[i] = key + b"=" + value + nl
        else:
            if not lines[end - 1].endswith(b"\n"):
                lines[end - 1] += nl
            lines.insert(end, key + b"=" + value + nl)
            end += 1
    return b"".join(lines)
