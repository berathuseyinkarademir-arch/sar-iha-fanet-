"""Güncel EİAK ve sistem akış diyagramları (SVG). Kurallar netsim21/26/34 kodundaki sırayla birebir aynıdır."""

INK, EDGE_C = "#1a1a1a", "#555"


def _text(x, y, lines, size=12.5, bold_first=False):
    dy = size * 1.25
    y0 = y - dy * (len(lines) - 1) / 2 + size * 0.34
    out = []
    for k, ln in enumerate(lines):
        w = " font-weight='600'" if bold_first and k == 0 else ""
        out.append(f"<text x='{x}' y='{y0 + k * dy}' text-anchor='middle' font-size='{size}' fill='{INK}'{w}>{ln}</text>")
    return "".join(out)


def box(cx, cy, w, h, lines, fill="#eef3fb", size=12.5, r=6, bold_first=False):
    return f"<rect x='{cx - w / 2}' y='{cy - h / 2}' width='{w}' height='{h}' rx='{r}' fill='{fill}' stroke='{EDGE_C}'/>" + _text(cx, cy, lines, size, bold_first)


def diamond(cx, cy, w, h, lines, size=12.5):
    p = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
    return f"<polygon points='{p}' fill='#fff6da' stroke='{EDGE_C}'/>" + _text(cx, cy, lines, size)


def arrow(pts, label="", lx=0, ly=0):
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    s = f"<path d='{d}' fill='none' stroke='{EDGE_C}' stroke-width='1.3' marker-end='url(#ok)'/>"
    if label:
        s += f"<text x='{lx}' y='{ly}' font-size='11.5' font-weight='600' fill='{INK}'>{label}</text>"
    return s


def wrap(w, h, body):
    return (f"<svg viewBox='0 0 {w} {h}' xmlns='http://www.w3.org/2000/svg' font-family='Segoe UI' style='width:100%;height:auto'>"
            "<defs><marker id='ok' viewBox='0 0 10 10' refX='9' refY='5' markerWidth='7' markerHeight='7' orient='auto'>"
            f"<path d='M0,0 L10,5 L0,10 z' fill='{EDGE_C}'/></marker></defs>{body}</svg>")


def eiak():
    G, Y, B = "#dff1e1", "#fbe6e6", "#eef3fb"
    s = []
    cx, rx = 270, 610
    s.append(box(cx, 30, 330, 44, ["Her saniye, tampondaki her paket için", "(İHA başına adımda en çok 3 gönderim)"], fill="#ececec", r=20))
    s.append(arrow([(cx, 52), (cx, 76)]))
    s.append(diamond(cx, 112, 270, 72, ["1. Yer istasyonu (GS)", "menzilde mi? (360 m)"]))
    s.append(arrow([(cx + 135, 112), (rx - 105, 112)], "Evet", cx + 145, 106))
    s.append(box(rx, 112, 210, 40, ["Doğrudan GS'ye teslim et"], fill=G))
    s.append(arrow([(cx, 148), (cx, 172)], "Hayır", cx + 8, 164))
    s.append(diamond(cx, 224, 330, 104, ["2. Aday komşu var mı?", "menzilde, bu paketi görmemiş,", "GS'ye daha yakın, pili > %5"], size=11.8))
    s.append(arrow([(cx + 165, 224), (rx - 105, 224)], "Hayır", cx + 175, 218))
    s.append(box(rx, 224, 210, 44, ["Paketi tamponda beklet", "(sonraki saniye yeniden bak)"], fill=Y))
    s.append(arrow([(cx, 276), (cx, 300)], "Evet", cx + 8, 292))
    s.append(box(cx, 334, 390, 66, ["3. Her aday için puan hesapla, en yükseği seç", "F = 0,6 × pil oranı + 0,3 × GS'ye ilerleme / menzil", "+ 0,1 × tamponun boş oranı"], fill=B, bold_first=True))
    s.append(arrow([(cx, 367), (cx, 391)]))
    s.append(diamond(cx, 427, 270, 72, ["4. Seçilen komşunun", "tamponu dolu mu?"]))
    s.append(arrow([(cx + 135, 427), (rx - 117, 427)], "Evet", cx + 145, 421))
    s.append(box(rx, 427, 234, 66, ["Geri basınç: tamponu boş olan,", "GS'ye en yakın adayı al.", "Hiç yoksa beklet."], fill=B, size=11.8))
    s.append(arrow([(cx, 463), (cx, 493)], "Hayır", cx - 42, 482))
    s.append(arrow([(rx, 460), (rx, 478), (cx + 2, 478)]))
    s.append(diamond(cx, 535, 340, 84, ["5. Şu an GS'ye çok sekmeli", "bir yol var mı? (5 s'de bir güncellenir)"], size=11.8))
    s.append(arrow([(cx + 170, 535), (rx - 105, 535)], "Evet", cx + 180, 529))
    s.append(box(rx, 535, 210, 44, ["Seçilen komşuya gönder", "(yol var: hızlı ilet)"], fill=G))
    s.append(arrow([(cx, 577), (cx, 603)], "Hayır", cx + 8, 595))
    s.append(diamond(cx, 645, 340, 84, ["6. Son 300 s içinde hiç", "GS'ye yol oldu mu?"]))
    s.append(arrow([(cx + 170, 645), (rx - 105, 645)], "Evet", cx + 180, 639))
    s.append(box(rx, 645, 210, 58, ["Beklet", "(yol yakında geri gelir;", "paketi çıkmaza sokma)"], fill=Y, size=11.8))
    s.append(arrow([(cx, 687), (cx, 713)], "Hayır", cx + 8, 705))
    s.append(box(cx, 736, 330, 44, ["Seçilen komşuya gönder", "(uzun süredir kopuk: paketi ileri taşı)"], fill=G))
    s.append(box(360, 806, 700, 58, ["Her an geçerli: tampon doluyken yeni paket gelirse en eski paket atılır.",
                                     "Pil dönüş eşiğine inince İHA üsse döner; inişte tamponundaki paketler teslim edilir."], fill="#f4f4f4", size=11.8))
    return wrap(730, 840, "".join(s))


def sistem():
    s = []
    xs = [75, 218, 361, 504, 647]
    top = [["Kamera karesi", "(1 kare/s)"], ["YOLOv5s", "döşemeli çıkarım", "(İHA üzerinde)"], ["Teyit", "son 3 karenin", "2'sinde, 15 m"], ["Tekilleştirme", "15 m ve 300 s", "içinde tekrar yok"], ["Koordinat", "paketi", "(görüntü yok)"]]
    for k, (x, t) in enumerate(zip(xs, top)):
        s.append(box(x, 45, 126, 66, t, size=12))
        if k < 4:
            s.append(arrow([(x + 63, 45), (x + 80, 45)]))
    s.append(arrow([(647, 78), (647, 118)]))
    s.append(box(647, 148, 126, 60, ["Tampon", "50 paket"], size=12))
    s.append(arrow([(584, 148), (535, 148)]))
    s.append(box(442, 148, 186, 60, ["EİAK: sonraki İHA", "kimse, ya da beklet"], fill="#fff6da", size=12.5))
    s.append(arrow([(349, 148), (300, 148)]))
    s.append(box(218, 148, 164, 60, ["Diğer İHA'lar", "(aynı kural, çok sekme)"], size=12))
    s.append(arrow([(136, 148), (108, 148)]))
    s.append(box(55, 148, 106, 60, ["Yer", "istasyonu"], fill="#dff1e1", size=12.5))
    return wrap(730, 195, "".join(s))
