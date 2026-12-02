import asyncio

def svg():
    s = []
    A = s.append
    A('<rect width="1200" height="760" fill="#f7f5ee"/>')
    A('<text x="40" y="50" font-size="26" font-weight="800" fill="#16301F">ESP32-CAM + CP2102 + 680 µF capacitor (using a breadboard)</text>')
    A('<text x="40" y="80" font-size="16" fill="#555">Same wire colours as your photo. Unplug USB before changing wires.</text>')
    # CP2102
    A('<rect x="40" y="150" width="250" height="300" rx="10" fill="#1b1b1b"/><rect x="0" y="250" width="60" height="100" rx="6" fill="#c9ced3" stroke="#888"/>')
    A('<text x="165" y="185" fill="#fff" font-size="20" font-weight="800" text-anchor="middle">CP2102</text>')
    cp = {"DTR": 220, "RXD": 260, "TXD": 300, "+5V": 340, "GND": 380, "3V3": 420}
    for k, y in cp.items():
        A(f'<circle cx="290" cy="{y}" r="8" fill="#d9b44a" stroke="#7a5c12"/><text x="272" y="{y+6}" fill="#fff" font-size="16" font-weight="700" text-anchor="end">{k}</text>')
    A('<text x="165" y="475" font-size="14" fill="#555" text-anchor="middle">DTR and 3V3: not used</text>')
    # breadboard
    A('<rect x="400" y="470" width="400" height="190" rx="10" fill="#fbfbf6" stroke="#cfcfc5" stroke-width="2"/>')
    A('<line x1="420" y1="520" x2="780" y2="520" stroke="#e53935" stroke-width="3"/><text x="410" y="526" fill="#e53935" font-size="20" font-weight="900" text-anchor="end">+</text>')
    A('<line x1="420" y1="610" x2="780" y2="610" stroke="#1e63d6" stroke-width="3"/><text x="410" y="616" fill="#1e63d6" font-size="20" font-weight="900" text-anchor="end">−</text>')
    for x in range(430, 780, 22):
        A(f'<rect x="{x}" y="532" width="8" height="8" fill="#444"/><rect x="{x}" y="592" width="8" height="8" fill="#444"/>')
    A('<text x="600" y="690" font-size="15" fill="#555" text-anchor="middle">Breadboard power rails: + row = 5 V, − row = GND</text>')
    # capacitor between rails
    A('<line x1="590" y1="536" x2="590" y2="565" stroke="#999" stroke-width="3"/><line x1="612" y1="596" x2="612" y2="575" stroke="#999" stroke-width="3"/>')
    A('<rect x="578" y="545" width="46" height="40" rx="8" fill="#203a8a"/><rect x="606" y="545" width="12" height="40" fill="#cfd6e6"/>')
    A('<text x="660" y="560" font-size="15" font-weight="800" fill="#16301F">680 µF</text><text x="660" y="580" font-size="13" fill="#c62828">long leg → +   stripe → −</text>')
    # ESP32-CAM camera side
    A('<rect x="870" y="130" width="280" height="380" rx="14" fill="#141414"/>')
    A('<rect x="935" y="150" width="150" height="100" rx="4" fill="#bbb"/><circle cx="1010" cy="200" r="30" fill="#333" stroke="#555" stroke-width="4"/>')
    A('<text x="1010" y="490" fill="#fff" font-size="20" font-weight="800" text-anchor="middle">ESP32-CAM</text><text x="1010" y="300" fill="#aaa" font-size="13" text-anchor="middle">camera side up</text>')
    L = ["5V", "GND", "IO12", "IO13", "IO15", "IO14", "IO2", "IO4"]
    R = ["3V3", "IO16", "IO0", "GND", "VCC", "U0R", "U0T", "GND"]
    py = {}
    for i, (a, b) in enumerate(zip(L, R)):
        y = 170 + i * 40
        A(f'<circle cx="870" cy="{y}" r="8" fill="#d9b44a" stroke="#7a5c12"/><text x="886" y="{y+6}" fill="#fff" font-size="15" font-weight="700">{a}</text>')
        A(f'<circle cx="1150" cy="{y}" r="8" fill="#d9b44a" stroke="#7a5c12"/><text x="1134" y="{y+6}" fill="#fff" font-size="15" font-weight="700" text-anchor="end">{b}</text>')
        py[("L", a) if ("L", a) not in py else ("L2", a)] = y
    def w(d, col, wd=6, dash=""):
        A(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{wd}" stroke-linecap="round" stroke-linejoin="round" {f"stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>')
    RED, ORA, BLK, BRN, PUR = "#e53935", "#fb8c00", "#222", "#8d5a3b", "#8e24aa"
    # CP2102 +5V -> + rail ; GND -> - rail
    w("M290 340 H340 V536 H452", RED)
    w("M290 380 H325 V596 H474", ORA)
    # rails -> ESP 5V / GND
    w("M760 536 H830 V170 H870", RED)
    w("M738 596 H845 V210 H870", ORA)
    # TXD -> U0R (y=370), RXD -> U0T (y=410), routed above around board
    w("M290 300 H360 V105 H1185 V370 H1150", BRN)
    w("M290 260 H375 V95 H1195 V410 H1150", BLK)
    # IO0 jumper
    w("M1150 250 H1172 V450 H1150", PUR, 4, "8 6")
    A('<text x="1176" y="345" font-size="13" fill="#8e24aa" font-weight="700" transform="rotate(90 1176 345)">IO0→GND: upload only</text>')
    # labels
    A('<text x="465" y="130" font-size="15" font-weight="700" fill="#8d5a3b">brown: CP2102 TXD → ESP32-CAM U0R</text>')
    A('<text x="465" y="88" font-size="15" font-weight="700" fill="#222">black: CP2102 RXD → ESP32-CAM U0T</text>')
    A('<text x="345" y="505" font-size="14" font-weight="700" fill="#e53935">red +5V</text><text x="335" y="645" font-size="14" font-weight="700" fill="#fb8c00">orange GND</text>')
    A('<text x="700" y="250" font-size="15" font-weight="700" fill="#e53935">red: + rail → 5V</text><text x="700" y="290" font-size="15" font-weight="700" fill="#fb8c00">orange: − rail → GND</text>')
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 760" width="1200" height="760" font-family="DejaVu Sans, sans-serif">' + "".join(s) + "</svg>"

async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1200, "height": 760}, device_scale_factor=1.5)
        await pg.set_content(f"<html><body style='margin:0'>{svg()}</body></html>")
        await pg.screenshot(path=str(__import__("pathlib").Path(__file__).resolve().parent.parent / "ESP32CAM_CP2102_programming.png"))
        await b.close()

asyncio.run(main())
