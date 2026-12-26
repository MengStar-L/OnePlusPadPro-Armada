"""Compiler for text runs and Armada's two cubic SVG paths. No graphics runtime."""

from PIL import ImageFont
from pathlib import Path
import re, hashlib


def sail_spans(mark):
    svg = mark.read_bytes()
    assert (
        hashlib.sha1(b"blob " + str(len(svg)).encode() + b"\0" + svg).hexdigest()
        == "ca2eb74e509d18961008a81da6080fcfa45d4c21"
    )
    paths = re.findall(r'<path d="([^"]+)"', svg.decode())
    assert len(paths) == 2
    curves = []
    for p in paths:
        assert re.fullmatch(r"M[0-9 .-]+(C[0-9 .-]+)+Z", p)
        vals = [float(x) for x in re.findall(r"-?[0-9.]+", p)]
        pts = [complex(x, y) * 0.86 for x, y in zip(vals[::2], vals[1::2])]
        line = [pts[0]]
        for j in range(0, len(pts) - 1, 3):
            a, b, c, d = pts[j : j + 4]
            for i in range(1, 97):
                t = i / 96
                s = 1 - t
                line.append(a * s**3 + 3 * b * s * s * t + 3 * c * s * t * t + d * t**3)
        curves.append(line)
    spans = []
    for i in range(322):
        y = i + 0.5
        for line in curves:
            xs = [
                a.real + (b.real - a.real) * (y - a.imag) / (b.imag - a.imag)
                for a, b in zip(line, line[1:])
                if min(a.imag, b.imag) <= y < max(a.imag, b.imag)
            ]
            assert len(xs) in [0, 2]
            a, b = sorted(xs) if xs else (0, 0)
            assert 0 <= a <= b <= 273
            spans.extend((round(a), round(b)))
    return "static const uint16_t sail[]={" + ",".join(map(str, spans)) + "};"


def write_font(path, mark):
    table = [sail_spans(mark)]
    for label, text, size, face in [
        ("color", "ColorOS", 86, "seguisb.ttf"),
        ("armada", "Armada OS", 86, "seguisb.ttf"),
        ("seconds", "秒后自动进入系统", 53, "msyh.ttc"),
        *[(f"d{i}", str(i), 57, "segoeui.ttf") for i in range(10)],
    ]:
        font = ImageFont.truetype(str(Path("C:/Windows/Fonts") / face), size)
        mask = font.getmask(text, mode="L")
        width, height = mask.size
        assert width < 540 and height < 100
        buf = bytearray()
        for y in range(height):
            for x in range(width):
                c = (mask[y * width + x] * 3 + 127) // 255
                if x and buf[-1] >> 6 == c and buf[-1] & 63 != 63:
                    buf[-1] += 1
                else:
                    buf.append(c << 6)
        table.append(f"static const unsigned char {label}_bits[]={{" + ",".join(map(str, buf)) + "};")
        table.append(f"#define {label.upper()} {label}_bits,{width},{height}")
    path.write_text("\n".join(table) + "\n")
