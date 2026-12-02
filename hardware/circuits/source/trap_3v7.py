"""PestPulse ESP32-CAM trap – circuit with one 3.7 V 18650, TP4056 charger, MT3608 5 V boost, DHT11, WS2812 ring."""
import asyncio, pathlib

D = pathlib.Path(__file__).resolve().parent.parent   # hardware/circuits/
RED, BLK, YEL, BLU, GRN, PUR, OR = "#e53935", "#222", "#e0a800", "#1e63d6", "#2e9e44", "#8e24aa", "#ef6c00"
W, H = 1500, 1000


def line(pts, col, w=3.4, dash=None):
    d = "M" + " L".join(f"{x} {y}" for x, y in pts)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<path d="{d}" stroke="{col}" stroke-width="{w}" fill="none" stroke-linejoin="round" stroke-linecap="round"{da}/>'


def dot(x, y, col):
    return f'<circle cx="{x}" cy="{y}" r="5.5" fill="{col}"/>'


def term(x, y, lab, anchor="start", dx=10, col="#fff"):
    return (f'<circle cx="{x}" cy="{y}" r="6" fill="#d9b44a" stroke="#7a6320" stroke-width="1.5"/>'
            f'<text x="{x + dx}" y="{y + 4}" fill="{col}" font-size="12.5" font-weight="700" text-anchor="{anchor}">{lab}</text>')


def box(x, y, w, h, fill, title, sub=""):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}"/>'
    s += f'<text x="{x + w / 2}" y="{y + 26}" fill="#fff" font-weight="800" font-size="16" text-anchor="middle">{title}</text>'
    for i, t in enumerate(sub.split("|") if sub else []):
        s += f'<text x="{x + w / 2}" y="{y + 47 + i * 17}" fill="#f3f3f3" font-size="12" text-anchor="middle">{t}</text>'
    return s


def label(x, y, t, col="#222", size=12.5, w=700, anchor="middle"):
    return f'<text x="{x}" y="{y}" fill="{col}" font-size="{size}" font-weight="{w}" text-anchor="{anchor}">{t}</text>'


def resistor(x1, y, x2, name, val):
    """horizontal resistor between x1..x2 at height y"""
    m = (x1 + x2) / 2
    s = line([(x1, y), (m - 28, y)], PUR) + line([(m + 28, y), (x2, y)], PUR)
    s += f'<rect x="{m - 28}" y="{y - 10}" width="56" height="20" rx="4" fill="#f5e6c8" stroke="#8a6d3b" stroke-width="1.5"/>'
    for i, c in enumerate(("#ff8f00", "#ff8f00", "#8d6e63")):
        s += f'<rect x="{m - 16 + i * 11}" y="{y - 10}" width="5" height="20" fill="{c}"/>'
    s += label(m, y - 16, f"{name} {val}", "#5d4037", 12)
    return s


def svg():
    s = [f'<rect width="{W}" height="{H}" fill="#fafaf7"/>']
    s.append(label(W / 2, 40, "PestPulse trap node – wiring with one 3.7 V 18650 battery", "#1b3a1b", 24, 800))
    s.append(label(W / 2, 64, "6 V solar → TP4056 charger → 18650 → switch → MT3608 boost (5.0 V) → ESP32-CAM + LED ring · DHT11 on 3.3 V",
                   "#555", 14, 500))
    P, N = 165, 245          # + and − rail heights in the power chain

    # ---------------- solar panel ----------------
    s.append('<rect x="30" y="110" width="170" height="160" rx="6" fill="#1b2f5a"/>')
    for i in range(3):
        for j in range(4):
            s.append(f'<rect x="{42 + j * 39}" y="{135 + i * 36}" width="34" height="31" fill="#2c4a8a" stroke="#6b8fd6" stroke-width="1"/>')
    s.append(label(115, 127, "Solar panel 6 V", "#fff", 14, 800))
    s.append(label(115, 290, "6 V, 1–3 W", "#444", 12, 500))
    s.append(term(200, P, "+", "start", 10, RED) + term(200, N, "−", "start", 10, BLK))
    s.append(line([(200, P), (290, P)], RED) + line([(200, N), (290, N)], BLK))

    # ---------------- TP4056 ----------------
    s.append(box(290, 110, 210, 170, "#0b6e4f", "TP4056 (HW-373)", "Type-C · 1 A charger|with battery protection|USB-C also charges"))
    s.append(term(290, P, "IN+") + term(290, N, "IN−"))
    s.append(term(500, P, "OUT+", "end", -10) + term(500, N, "OUT−", "end", -10))
    s.append(term(360, 280, "B+", "middle", 0) + term(430, 280, "B−", "middle", 0))
    s.append('<text x="360" y="300" font-size="1"/>')

    # ---------------- battery (below TP4056) ----------------
    s.append(line([(360, 286), (360, 340)], RED) + line([(430, 286), (430, 340)], BLK))
    s.append('<rect x="300" y="340" width="190" height="80" rx="14" fill="#1565c0"/>'
             '<rect x="490" y="363" width="10" height="34" rx="3" fill="#90a4ae"/>')
    s.append(label(395, 372, "18650 Li-ion", "#fff", 15, 800) + label(395, 392, "3.7 V · 2000 mAh", "#e3f2fd", 13, 600)
             + label(395, 410, "in 1-cell holder", "#bbdefb", 11.5, 500))
    s.append(label(345, 334, "+", RED, 16, 800) + label(445, 334, "−", BLK, 16, 800))

    # ---------------- switch ----------------
    s.append(line([(500, P), (580, P)], RED))
    s.append('<circle cx="585" cy="165" r="5" fill="#333"/><circle cx="635" cy="165" r="5" fill="#333"/>'
             '<path d="M585 165 L628 140" stroke="#333" stroke-width="4" stroke-linecap="round"/>')
    s.append(label(610, 128, "SW1 slide switch", "#222", 12.5))
    s.append(line([(640, P), (720, P)], RED) + line([(500, N), (720, N)], BLK))

    # ---------------- MT3608 ----------------
    s.append(box(720, 110, 210, 170, "#2b3a8f", "MT3608 boost", "3.7 V → 5.0 V|turn screw: set OUT = 5.0 V|BEFORE connecting the board"))
    s.append(term(720, P, "VIN+") + term(720, N, "VIN−"))
    s.append(term(930, P, "VOUT+", "end", -10) + term(930, N, "VOUT−", "end", -10))
    s.append(label(825, 300, "(XL6019 needs ≥ 5 V in – won't run from 3.7 V)", "#b71c1c", 11.5, 600))

    # ---------------- 5 V and GND rails ----------------
    R5, RG = 375, 935          # 5 V rail height, GND rail height
    s.append(line([(930, P), (1000, P), (1000, R5), (260, R5)], RED, 4))
    s.append(line([(930, N), (1030, N), (1030, RG), (120, RG)], BLK, 4))
    s.append(line([(1000, R5), (1210, R5)], RED, 4))
    s.append(label(1110, R5 - 10, "+5 V rail", RED, 13.5, 800))
    s.append(label(1110, RG + 22, "GND rail (common to everything)", BLK, 13.5, 800))
    s.append(dot(1000, R5, RED) + dot(1030, RG, BLK))

    # ---------------- ESP32-CAM ----------------
    bx, by, bw, bh = 470, 470, 330, 380
    s.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="10" fill="#1d1d1d"/>')
    s.append(f'<rect x="{bx + 105}" y="{by + 20}" width="120" height="95" rx="8" fill="#333"/>'
             f'<circle cx="{bx + 165}" cy="{by + 67}" r="30" fill="#111" stroke="#666" stroke-width="3"/>'
             f'<circle cx="{bx + 165}" cy="{by + 67}" r="12" fill="#26323a"/>')
    s.append(label(bx + bw / 2, by + 145, "ESP32-CAM (AI-Thinker)", "#fff", 16, 800))
    s.append(label(bx + bw / 2, by + 165, "GC2145 camera · lens faces the card", "#bbb", 12, 500))
    left = ["5V", "GND", "IO12", "IO13", "IO15", "IO14", "IO2", "IO4"]
    right = ["3V3", "IO16", "IO0", "GND", "VCC", "U0R", "U0T", "GND"]
    pin = {}
    for i, n in enumerate(left):
        y = by + 195 + i * 22
        s.append(term(bx, y, n, "start", 12))
        pin[n + "_L"] = (bx, y)
    for i, n in enumerate(right):
        y = by + 195 + i * 22
        s.append(term(bx + bw, y, n, "end", -12))
        pin[n + "_R"] = (bx + bw, y)

    # 5V + GND to board
    x5, y5 = pin["5V_L"]
    xg, yg = pin["GND_L"]
    s.append(line([(260, R5), (260, y5), (x5, y5)], RED, 4) + dot(260, R5, RED))
    s.append(line([(xg, yg), (300, yg), (300, RG)], BLK, 4) + dot(300, RG, BLK))
    # capacitor
    s.append(line([(190, R5), (190, 545)], RED) + line([(190, 577), (190, RG)], BLK) + dot(190, R5, RED) + dot(190, RG, BLK))
    s.append('<rect x="172" y="545" width="36" height="6" fill="#333"/><path d="M172 571 Q190 561 208 571" stroke="#333" stroke-width="5" fill="none"/>')
    s.append(label(122, 556, "C1 680 µF", "#222", 13, 800) + label(122, 573, "16 V or more", "#555", 11.5, 500)
             + label(122, 590, "long leg (+) to 5 V", RED, 11.5, 700) + label(122, 607, "close to the board", "#555", 11.5, 500))

    # ---------------- WS2812 ring ----------------
    rx, ry = 1220, 440
    s.append(f'<circle cx="{rx + 85}" cy="{ry + 85}" r="82" fill="#222"/><circle cx="{rx + 85}" cy="{ry + 85}" r="50" fill="#fafaf7"/>')
    import math
    for k in range(8):
        a = k * math.pi / 4
        s.append(f'<rect x="{rx + 85 + 66 * math.cos(a) - 9}" y="{ry + 85 + 66 * math.sin(a) - 9}" width="18" height="18" rx="3" fill="#fff8e1" stroke="#ffca28" stroke-width="2"/>')
    s.append(label(rx + 85, ry + 80, "WS2812", "#222", 13, 800) + label(rx + 85, ry + 97, "8-LED ring", "#555", 11.5, 600))
    s.append(term(1220, 640, "5V", "start", 12, RED) + term(1220, 668, "GND", "start", 12, BLK) + term(1220, 696, "DIN", "start", 12, PUR))
    s.append(line([(1210, R5), (1170, R5), (1170, 640), (1220, 640)], RED) + dot(1170, R5, RED))
    s.append(line([(1220, 668), (1140, 668), (1140, RG)], BLK) + dot(1140, RG, BLK))
    # IO12 -> 330R -> DIN ; 10k IO12 -> GND
    x12, y12 = pin["IO12_L"]
    s.append(line([(x12, y12), (420, y12), (420, 455), (900, 455), (900, 696)], PUR))
    s.append(resistor(900, 696, 1220, "R1", "330 Ω"))
    s.append(dot(420, y12, PUR))
    s.append(line([(420, y12), (350, y12), (350, 700)], PUR))
    s.append('<rect x="340" y="700" width="20" height="56" rx="4" fill="#f5e6c8" stroke="#8a6d3b" stroke-width="1.5"/>')
    for i, c in enumerate(("#8d6e63", "#222", "#ff8f00")):
        s.append(f'<rect x="340" y="{710 + i * 12}" width="20" height="5" fill="{c}"/>')
    s.append(line([(350, 756), (350, RG)], BLK) + dot(350, RG, BLK))
    s.append(label(392, 724, "R2 10 kΩ", "#5d4037", 12, 800, "start") .replace('x="392"', 'x="368"'))
    s.append(label(368, 740, "IO12 → GND", "#5d4037", 11, 600, "start"))
    s.append(label(368, 755, "(keeps boot safe)", "#777", 10.5, 500, "start"))

    # ---------------- DHT11 ----------------
    dx, dy = 1180, 760
    s.append(f'<rect x="{dx}" y="{dy}" width="250" height="120" rx="10" fill="#1976d2"/>'
             f'<rect x="{dx + 15}" y="{dy + 15}" width="70" height="90" rx="6" fill="#64b5f6"/>')
    for i in range(4):
        for j in range(3):
            s.append(f'<rect x="{dx + 25 + j * 18}" y="{dy + 25 + i * 19}" width="12" height="12" fill="#1565c0"/>')
    s.append(label(dx + 160, dy + 30, "DHT11 module", "#fff", 15, 800) + label(dx + 160, dy + 49, "3 pins, pull-up built in", "#e3f2fd", 11.5, 500))
    s.append(term(dx + 120, dy + 72, "VCC", "start", 12) + term(dx + 120, dy + 92, "DATA", "start", 12) + term(dx + 120, dy + 112, "GND", "start", 12))
    x33, y33 = pin["3V3_R"]
    s.append(line([(x33, y33), (1060, y33), (1060, dy + 72), (dx + 120, dy + 72)], OR) + label(1100, y33 - 8, "3.3 V", OR, 12.5, 800))
    x13, y13 = pin["IO13_L"]
    s.append(line([(x13, y13), (440, y13), (440, 900), (1090, 900), (1090, dy + 92), (dx + 120, dy + 92)], GRN)
             + label(760, 893, "IO13 → DHT11 DATA", GRN, 12.5, 800))
    s.append(line([(dx + 120, dy + 112), (dx + 105, dy + 112), (dx + 105, RG)], BLK) + dot(dx + 105, RG, BLK))

    # ESP GND right side to rail
    xgr, ygr = pin["GND_R"]
    s.append(line([(xgr, ygr), (880, ygr), (880, RG)], BLK) + dot(880, RG, BLK))

    # ---------------- notes ----------------
    notes = [
        "1. Set the MT3608 to 5.0 V with a multimeter BEFORE connecting the ESP32-CAM.",
        "2. All GNDs join: TP4056 OUT−, MT3608, ESP32-CAM, ring, DHT11, capacitor.",
        "3. DHT11 runs on 3.3 V (from the ESP32-CAM 3V3 pin); the ring runs on 5 V.",
        "4. Programming: CP2102 TX→U0R, RX→U0T, GND→GND, IO0→GND while uploading (then remove).",
        "5. Switch OFF while charging from USB-C if the camera keeps resetting.",
    ]
    for i, t in enumerate(notes):
        s.append(label(40, 968 - (len(notes) - 1 - i) * 0 + 0, "", "#000"))
    s.append(f'<rect x="1060" y="96" width="420" height="250" rx="10" fill="#fff" stroke="#ccc"/>')
    s.append(label(1075, 122, "Build notes", "#1b3a1b", 15, 800, "start"))
    for i, t in enumerate(notes):
        words, cur, lines_ = t.split(), "", []
        for w_ in words:
            if len(cur) + len(w_) > 54:
                lines_.append(cur)
                cur = w_
            else:
                cur = (cur + " " + w_).strip()
        lines_.append(cur)
        for j, ln in enumerate(lines_):
            s.append(label(1075 + (0 if j == 0 else 14), 0, ln, "#333", 12, 500, "start").replace('y="0"', f'y="{148 + i * 40 + j * 16}"'))
    s.append(label(W / 2, H - 12, "Team Prime Minds · PestPulse · 3.7 V single-cell version", "#888", 11.5, 500))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Arial, Helvetica, sans-serif">' + "".join(s) + "</svg>"


async def render():
    from playwright.async_api import async_playwright
    (D / "trap_3v7.svg").write_text(svg())
    html = f"<html><body style='margin:0'>{svg()}</body></html>"
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        await pg.set_content(html)
        await pg.screenshot(path=str(D / "PestPulse_3v7_circuit.png"))
        await pg.pdf(path=str(D / "PestPulse_3v7_circuit.pdf"), width=f"{W}px", height=f"{H}px", print_background=True)
        await b.close()


if __name__ == "__main__":
    asyncio.run(render())
