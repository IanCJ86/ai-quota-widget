"""Multi-layout, multi-language high-DPI Pillow UI renderer for AI Quota Widget.

Supports:
  - 3 distinct physical form factors (layout):
      * 'micro' : Ultra-compact 234px inline-meter micro panel (smaller than v1.x)
      * 'bento' : 336px adaptive Bento cockpit with gauges, wells & wrapping pills
      * 'dock'  : Sleek horizontal edge-docked HUD strip (~94px tall)
  - 4 architecturally distinct visual languages (theme):
      * 'obsidian'  : Rounded liquid-glass cards, soft glow, glowing arc ring
      * 'porcelain' : Swiss editorial grid, solid ink rules, calibrated ruler scale
      * 'amber'     : Machined hardware panel, corner rivets, 18-seg LED & 270deg dial
      * 'terminal'  : Sharp 2px tactical L-brackets, phosphor block matrix, monospace HUD

Pure PIL renderer: zero network I/O, zero background timers, deterministic hit-boxes.
"""
import math
import os
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from widget_style import DEFAULT_LAYOUT, THEMES, resolve_layout, resolve_theme

_WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FONT_CANDIDATES = {
    "cjk": ("msyh.ttc", "msyh.ttf", "simhei.ttf", "segoeui.ttf"),
    "cjk_bold": ("msyhbd.ttc", "msyhbd.ttf", "msyh.ttc", "segoeuib.ttf"),
    "display": ("bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf", "msyhbd.ttc"),
    "mono": ("consolab.ttf", "consola.ttf", "lucon.ttf", "bahnschrift.ttf"),
    "mono_reg": ("consola.ttf", "lucon.ttf", "msyh.ttc"),
}


@lru_cache(maxsize=256)
def _font(role, px):
    size = max(8, int(round(px)))
    for fname in _FONT_CANDIDATES.get(role, ("segoeui.ttf",)):
        path = os.path.join(_WIN_FONTS, fname)
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _rgb(hex_str, alpha=255):
    h = hex_str.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _tint(base_hex, color_hex, ratio):
    br, bg, bb, _ = _rgb(base_hex)
    cr, cg, cb, _ = _rgb(color_hex)
    r = int(round(br + (cr - br) * ratio))
    g = int(round(bg + (cg - bg) * ratio))
    b = int(round(bb + (cb - bb) * ratio))
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), 255)


def _blend_rgba(base_hex, rgba):
    br, bg, bb, _ = _rgb(base_hex)
    cr, cg, cb, ca = rgba
    a = max(0.0, min(1.0, ca / 255.0))
    return (
        int(round(br + (cr - br) * a)),
        int(round(bg + (cg - bg) * a)),
        int(round(bb + (cb - bb) * a)),
        255,
    )


def _font_for(text, role, px):
    """Pick display/mono font for ASCII/currency, auto-fallback to CJK for Chinese chars."""
    if text and role in ("display", "mono", "mono_reg") and any(ord(c) > 255 for c in text):
        return _font("cjk_bold" if role in ("display", "mono") else "cjk", px)
    return _font(role, px)


def _text_size(draw, text, font):
    if not text:
        return 0, 0
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def _draw_text_mid(draw, x, cy, text, font, fill, align="left"):
    """Draw text mathematically centered vertically on cy using true glyph bbox."""
    if not text:
        return 0, 0
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    if align == "center":
        tx = x - (box[0] + box[2]) / 2.0
    elif align == "right":
        tx = x - box[2]
    else:
        tx = x - box[0]
    ty = cy - (box[1] + box[3]) / 2.0
    draw.text((tx, ty), text, font=font, fill=fill)
    return tw, th


def _ellipsize(draw, text, font, max_w):
    if not text or max_w <= 6:
        return ""
    w, _ = _text_size(draw, text, font)
    if w <= max_w:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        tw, _ = _text_size(draw, text[:mid] + "…", font)
        if tw <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo] + "…") if lo > 0 else "…"


def _pct_color(pct, stale, brand_hex, p):
    if stale or pct is None:
        return p["FG_DIM"]
    if pct <= 10:
        return p["DANGER"]
    if pct <= 30:
        return p["WARNING"]
    return brand_hex


def _pct_num_color(pct, stale, p):
    if stale or pct is None:
        return p["FG_DIM"]
    if pct <= 10:
        return p["DANGER"]
    if pct <= 25:
        return p["WARNING"]
    return p["FG_TEXT"]


def _num_role(style):
    return "mono" if style in ("terminal", "instrument") else "display"


def _label_role(style, bold=False):
    if style == "terminal":
        return "mono" if bold else "cjk"
    return "cjk_bold" if bold else "cjk"


# ---------------- Background & Surface Primitives ----------------

def _vertical_gradient(w, h, top_hex, bot_hex):
    tr, tg, tb, _ = _rgb(top_hex)
    br, bg, bb, _ = _rgb(bot_hex)
    strip = Image.new("RGBA", (1, max(1, h)))
    px = strip.load()
    denom = max(1, h - 1)
    for y in range(h):
        t = y / denom
        px[0, y] = (
            int(tr + (br - tr) * t),
            int(tg + (bg - tg) * t),
            int(tb + (bb - tb) * t),
            255,
        )
    return strip.resize((max(1, w), max(1, h)), Image.Resampling.BILINEAR)


def _paint_radial_glow(canvas, cx, cy, radius, rgba):
    if not rgba:
        return
    r, g, b, a = rgba
    if a <= 0 or radius <= 2:
        return
    gw, gh = max(16, int(canvas.width // 4)), max(16, int(canvas.height // 4))
    glow = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    scx, scy, srad = cx / 4.0, cy / 4.0, max(2.0, radius / 4.0)
    x0, x1 = max(0, int(scx - srad)), min(gw, int(scx + srad) + 1)
    y0, y1 = max(0, int(scy - srad)), min(gh, int(scy + srad) + 1)
    px = glow.load()
    inv_r = 1.0 / srad
    for yy in range(y0, y1):
        dy = (yy - scy) * inv_r
        dy2 = dy * dy
        for xx in range(x0, x1):
            dx = (xx - scx) * inv_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                falloff = (1.0 - math.sqrt(d2)) ** 2.2
                alpha = int(a * falloff)
                if alpha > 0:
                    px[xx, yy] = (r, g, b, alpha)
    glow = glow.resize(canvas.size, Image.Resampling.BILINEAR)
    canvas.alpha_composite(glow)


def _draw_bg(pw, ph, p, ss):
    img = _vertical_gradient(pw, ph, p["BG_TOP"], p["BG_BOTTOM"])
    style = p["STYLE"]
    if style == "glass":
        _paint_radial_glow(img, pw * 0.16, ph * 0.08, max(pw, ph) * 0.45, p.get("GLOW_A"))
        _paint_radial_glow(img, pw * 0.88, ph * 0.84, max(pw, ph) * 0.40, p.get("GLOW_B"))
    elif style == "instrument":
        _paint_radial_glow(img, pw * 0.15, ph * 0.12, max(pw, ph) * 0.42, p.get("GLOW_A"))
    elif style == "terminal":
        # Subtle phosphor tactical grid lines
        draw = ImageDraw.Draw(img, "RGBA")
        grid_c = _tint(p["BG"], p["BORDER"], 0.35)
        step = max(14, int(round(18 * ss)))
        for gx in range(step, pw, step):
            draw.line((gx, 0, gx, ph), fill=(grid_c[0], grid_c[1], grid_c[2], 32), width=1)
        for gy in range(step, ph, step):
            draw.line((0, gy, pw, gy), fill=(grid_c[0], grid_c[1], grid_c[2], 32), width=1)
    return img


def _draw_tactical_brackets(draw, x1, y1, x2, y2, color_hex, arm_px, width_px):
    c = _rgb(color_hex)
    # Top-left
    draw.line((x1, y1, x1 + arm_px, y1), fill=c, width=width_px)
    draw.line((x1, y1, x1, y1 + arm_px), fill=c, width=width_px)
    # Top-right
    draw.line((x2 - arm_px, y1, x2, y1), fill=c, width=width_px)
    draw.line((x2, y1, x2, y1 + arm_px), fill=c, width=width_px)
    # Bottom-left
    draw.line((x1, y2, x1 + arm_px, y2), fill=c, width=width_px)
    draw.line((x1, y2 - arm_px, x1, y2), fill=c, width=width_px)
    # Bottom-right
    draw.line((x2 - arm_px, y2, x2, y2), fill=c, width=width_px)
    draw.line((x2, y2 - arm_px, x2, y2), fill=c, width=width_px)


def _draw_card_surface(img, box, p, radius_l, ss, accent_hex=None, compact=False):
    x1, y1, x2, y2 = [int(round(v)) for v in box]
    cw, ch = max(2, x2 - x1), max(2, y2 - y1)
    style = p["STYLE"]
    rad = int(round((p["MICRO_RADIUS"] if compact else p["RADIUS"]) * ss)) if radius_l is None else int(round(radius_l * ss))

    # Ambient drop shadow (glass / swiss / instrument)
    shadow_rgba = p.get("SHADOW")
    if shadow_rgba and shadow_rgba[3] > 0 and style != "terminal":
        blur = int(round((5 if p["DARK"] else 4) * ss))
        off_y = int(round((2.5 if p["DARK"] else 1.8) * ss))
        pad = blur * 2
        sw, sh = max(2, (cw + pad * 2) // 2), max(2, (ch + pad * 2) // 2)
        spad = pad // 2
        shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rounded_rectangle(
            (spad, spad + max(1, off_y // 2), sw - spad, sh - spad + max(1, off_y // 2)),
            radius=max(1, rad // 2),
            fill=shadow_rgba,
        )
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, blur // 2)))
        shadow = shadow.resize((cw + pad * 2, ch + pad * 2), Image.Resampling.BILINEAR)
        img.alpha_composite(shadow, (x1 - pad, y1 - pad))

    # Card gradient body
    card_grad = _vertical_gradient(cw, ch, p["BG_CARD_TOP"], p["BG_CARD_BOT"])
    mask = Image.new("L", (cw, ch), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=rad, fill=255)
    card_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    card_layer.paste(card_grad, (0, 0), mask)
    img.alpha_composite(card_layer, (x1, y1))

    draw = ImageDraw.Draw(img, "RGBA")
    bw = max(1, int(round(1.0 * ss)))
    draw.rounded_rectangle((x1, y1, x2, y2), radius=rad, outline=_rgb(p["BORDER"]), width=bw)

    if style == "glass" and p.get("SPECULAR"):
        spec_rgb = _blend_rgba(p["BG_CARD_TOP"], p["SPECULAR"])
        inset = max(rad, int(round(10 * ss)))
        if x2 - x1 > inset * 2:
            draw.line((x1 + inset, y1 + bw, x2 - inset, y1 + bw), fill=spec_rgb, width=bw)
    elif style == "swiss":
        # Architectural solid ink structural top bar (2.2px)
        bar_h = max(2, int(round((1.8 if compact else 2.4) * ss)))
        top_c = _rgb(accent_hex or p.get("INK", p["FG_TEXT"]))
        draw.rectangle((x1 + bw, y1, x2 - bw, y1 + bar_h), fill=top_c)
    elif style == "instrument":
        # Machined corner rivets + subtle warm metallic top bevel
        if p.get("SPECULAR"):
            spec_rgb = _blend_rgba(p["BG_CARD_TOP"], p["SPECULAR"])
            draw.line((x1 + rad, y1 + bw, x2 - rad, y1 + bw), fill=spec_rgb, width=bw)
        if not compact:
            riv_c = _rgb(p.get("RIVET", p["BORDER"]))
            off = int(round(5.5 * ss))
            rr = max(1, int(round(1.3 * ss)))
            for rx, ry in ((x1 + off, y1 + off), (x2 - off, y1 + off),
                           (x1 + off, y2 - off), (x2 - off, y2 - off)):
                draw.ellipse((rx - rr, ry - rr, rx + rr, ry + rr), fill=riv_c)
    elif style == "terminal":
        # Bright L-shaped tactical corner brackets
        arm = int(round((5.5 if compact else 8.0) * ss))
        b_col = accent_hex or p.get("BRACKET", p["ACCENT"])
        _draw_tactical_brackets(draw, x1, y1, x2, y2, b_col, arm, max(1, int(round(1.3 * ss))))


def _draw_progress_bar(draw, x, y, w, h, pct, fill_hex, track_hex, style, ss):
    if w <= 4 or h <= 1:
        return
    ratio = 0.0 if pct is None else max(0.0, min(1.0, float(pct) / 100.0))

    if style == "instrument":
        # 18-segment hardware LED VU-meter bargraph
        segs = 18 if w >= 120 * ss else 12
        gap = max(1.0, 1.5 * ss)
        seg_w = (w - gap * (segs - 1)) / segs
        lit = int(round(ratio * segs)) if pct is not None else 0
        if pct is not None and pct > 0 and lit == 0:
            lit = 1
        rad = max(1, int(round(0.9 * ss)))
        for i in range(segs):
            sx = x + i * (seg_w + gap)
            if i < lit:
                c = _rgb(fill_hex) if i < lit - 1 else _tint(fill_hex, "#FFFFFF", 0.25)
            else:
                c = _rgb(track_hex)
            draw.rounded_rectangle((sx, y, sx + seg_w, y + h), radius=rad, fill=c)
        return

    if style == "terminal":
        # Sharp square phosphor matrix blocks
        segs = 16 if w >= 120 * ss else 10
        gap = max(1.0, 1.8 * ss)
        seg_w = (w - gap * (segs - 1)) / segs
        lit = int(round(ratio * segs)) if pct is not None else 0
        if pct is not None and pct > 0 and lit == 0:
            lit = 1
        for i in range(segs):
            sx = x + i * (seg_w + gap)
            c = _rgb(fill_hex) if i < lit else _rgb(track_hex)
            draw.rectangle((sx, y, sx + seg_w, y + h), fill=c)
        return

    if style == "swiss":
        # Sharp calibrated ruler bar with 25/50/75% graduation ticks
        draw.rectangle((x, y, x + w, y + h), fill=_rgb(track_hex))
        if ratio > 0:
            fw = max(2.0 * ss, w * ratio)
            draw.rectangle((x, y, x + fw, y + h), fill=_rgb(fill_hex))
        tick_h = max(2, int(round(2.6 * ss)))
        tick_c = _tint(track_hex, "#141413", 0.38)
        for frac in (0.25, 0.5, 0.75):
            tx = int(round(x + w * frac))
            draw.line((tx, y + h + 1, tx, y + h + tick_h), fill=tick_c, width=max(1, int(round(0.9 * ss))))
        return

    # Obsidian liquid-glass smooth capsule bar
    rad = h / 2.0
    draw.rounded_rectangle((x, y, x + w, y + h), radius=rad, fill=_rgb(track_hex))
    if ratio > 0:
        fw = max(h, w * ratio)
        draw.rounded_rectangle((x, y, x + fw, y + h), radius=rad, fill=_rgb(fill_hex))


def _draw_gauge(draw, cx, cy, radius, pct, fill_hex, track_hex, p, ss, label_text=""):
    """Four structurally distinct gauges matching the 4 design languages."""
    style = p["STYLE"]
    ratio = 0.0 if pct is None else max(0.0, min(1.0, float(pct) / 100.0))

    if style == "terminal":
        # Bracketed monospace telemetry box instead of a circular ring
        bw, bh = radius * 2.15, radius * 1.42
        bx1, by1, bx2, by2 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
        draw.rectangle((bx1, by1, bx2, by2), fill=_rgb(p["BG_WELL"]), outline=_rgb(p["BORDER"]), width=max(1, int(round(0.8 * ss))))
        _draw_tactical_brackets(draw, bx1, by1, bx2, by2, fill_hex, 5.5 * ss, max(1, int(round(1.3 * ss))))
        if label_text:
            f = _font("mono", radius * 0.54)
            tw, th = _text_size(draw, label_text, f)
            draw.text((cx - tw / 2, cy - th / 2 - 1.0 * ss), label_text, font=f, fill=_rgb(fill_hex))
        return

    if style == "instrument":
        # 270-degree avionics tachometer dial with 12 outer radial ticks + bright indicator dot
        box = (cx - radius, cy - radius, cx + radius, cy + radius)
        thick = max(2, int(round(3.6 * ss)))
        draw.arc(box, start=135, end=405, fill=_rgb(track_hex), width=thick)
        # 12 calibrated radial ticks around 270 deg
        for i in range(13):
            ang = math.radians(135 + 270 * (i / 12.0))
            r_in = radius + 2.0 * ss
            r_out = radius + (4.5 if i % 3 == 0 else 3.0) * ss
            tc = _rgb(fill_hex) if (pct is not None and i / 12.0 <= ratio) else _rgb(p["BORDER"])
            draw.line(
                (cx + r_in * math.cos(ang), cy + r_in * math.sin(ang),
                 cx + r_out * math.cos(ang), cy + r_out * math.sin(ang)),
                fill=tc, width=max(1, int(round(1.0 * ss))),
            )
        if ratio > 0:
            sweep = max(4.0, 270.0 * ratio)
            draw.arc(box, start=135, end=135 + sweep, fill=_rgb(fill_hex), width=thick)
            end_ang = math.radians(135 + sweep)
            dot_r = thick * 0.65
            dx = cx + (radius - thick / 2) * math.cos(end_ang)
            dy = cy + (radius - thick / 2) * math.sin(end_ang)
            draw.ellipse((dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r), fill=_tint(fill_hex, "#FFFFFF", 0.3))
        if label_text:
            f = _font("mono", radius * 0.46)
            tw, th = _text_size(draw, label_text, f)
            draw.text((cx - tw / 2, cy - th / 2 - 0.5 * ss), label_text, font=f, fill=_rgb(p["FG_TEXT"]))
        return

    if style == "swiss":
        # Crisp flat Swiss dial with hairline outer ring + cardinal ticks + bold flat arc
        box = (cx - radius, cy - radius, cx + radius, cy + radius)
        thick = max(2, int(round(4.4 * ss)))
        draw.arc(box, start=0, end=360, fill=_rgb(track_hex), width=thick)
        for deg in (0, 90, 180, 270):
            ang = math.radians(deg)
            draw.line(
                (cx + (radius + 1.5 * ss) * math.cos(ang), cy + (radius + 1.5 * ss) * math.sin(ang),
                 cx + (radius + 4.2 * ss) * math.cos(ang), cy + (radius + 4.2 * ss) * math.sin(ang)),
                fill=_rgb(p.get("INK", p["FG_TEXT"])), width=max(1, int(round(1.1 * ss))),
            )
        if ratio > 0:
            draw.arc(box, start=-90, end=-90 + max(4.0, 360.0 * ratio), fill=_rgb(fill_hex), width=thick)
        if label_text:
            f = _font("display", radius * 0.46)
            tw, th = _text_size(draw, label_text, f)
            draw.text((cx - tw / 2, cy - th / 2 - 0.6 * ss), label_text, font=f, fill=_rgb(p["FG_TEXT"]))
        return

    # Obsidian glowing circular arc ring with rounded end-caps
    thick = max(2, int(round(4.0 * ss)))
    box = (cx - radius, cy - radius, cx + radius, cy + radius)
    draw.arc(box, start=0, end=360, fill=_rgb(track_hex), width=thick)
    if ratio > 0:
        sweep = max(4.0, 360.0 * ratio)
        draw.arc(box, start=-90, end=-90 + sweep, fill=_rgb(fill_hex), width=thick)
        for deg in (-90, -90 + sweep):
            ang = math.radians(deg)
            r_mid = radius - thick / 2.0
            ex = cx + r_mid * math.cos(ang)
            ey = cy + r_mid * math.sin(ang)
            cap = thick / 2.0
            draw.ellipse((ex - cap, ey - cap, ex + cap, ey + cap), fill=_rgb(fill_hex))
    if label_text:
        f = _font("display", radius * 0.46)
        tw, th = _text_size(draw, label_text, f)
        draw.text((cx - tw / 2, cy - th / 2 - 0.6 * ss), label_text, font=f, fill=_rgb(p["FG_TEXT"]))


def _draw_pill(draw, x, y, text, font, bg_rgba, fg_rgba, border_rgba=None,
               dot_rgba=None, pad_x=6.5, pad_y=2.6, ss=2.0, sharp=False):
    # Ensure Chinese glyphs never tofu if caller passed a mono/display font
    if text and any(ord(c) > 255 for c in text):
        try:
            f_path = getattr(font, "path", "") or ""
            if any(k in f_path.lower() for k in ("consola", "bahnschrift", "lucon", "segoe")):
                font = _font("cjk", getattr(font, "size", 12))
        except Exception:
            pass
    tw, th = _text_size(draw, text, font)
    dot_d = int(round(4.2 * ss)) if dot_rgba else 0
    dot_gap = int(round(4.2 * ss)) if dot_rgba else 0
    pw = int(round(tw + dot_d + dot_gap + pad_x * 2 * ss))
    ph = int(round(max(th + pad_y * 2 * ss, 13.5 * ss)))
    rad = int(round(2.5 * ss)) if sharp else ph / 2.0
    draw.rounded_rectangle(
        (x, y, x + pw, y + ph),
        radius=rad,
        fill=bg_rgba,
        outline=border_rgba,
        width=max(1, int(round(0.8 * ss))) if border_rgba else 0,
    )
    tx = x + int(round(pad_x * ss))
    cy = y + ph / 2.0
    if dot_rgba:
        draw.ellipse((tx, cy - dot_d / 2.0, tx + dot_d, cy + dot_d / 2.0), fill=dot_rgba)
        tx += dot_d + dot_gap
    _draw_text_mid(draw, tx, cy, text, font, fg_rgba, align="left")
    return pw, ph


def _draw_icon_button(draw, cx_l, cy_l, size_l, kind, p, hovered, ss):
    cx, cy = cx_l * ss, cy_l * ss
    r = (size_l / 2.0) * ss
    bg_hex = p["BG_BTN_HOVER"] if hovered else p["BG_BTN"]
    style = p["STYLE"]
    rad = (2 * ss) if style == "terminal" else (4 * ss if style == "swiss" else r)
    draw.rounded_rectangle(
        (cx - r, cy - r, cx + r, cy + r),
        radius=rad,
        fill=_rgb(bg_hex),
        outline=_rgb(p["ACCENT"] if hovered else p["BORDER"]),
        width=max(1, int(round(0.9 * ss))),
    )
    fg = _rgb(p["ACCENT"] if hovered else p["FG_SUB"])
    lw = max(1, int(round(1.35 * ss)))

    if kind == "refresh":
        rr = size_l * 0.23 * ss
        draw.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=35, end=315, fill=fg, width=lw)
        ax, ay = cx + rr * 0.72, cy - rr * 0.62
        s = 2.0 * ss
        draw.polygon([(ax + s, ay - s * 0.4), (ax + s * 0.2, ay + s * 1.0), (ax - s * 0.9, ay - s * 0.1)], fill=fg)
    elif kind == "layout":
        # Crisp 3-pane Bento/Layout grid icon
        d = size_l * 0.22 * ss
        g = max(1.0, 1.4 * ss)
        draw.rectangle((cx - d, cy - d, cx - g * 0.3, cy + d), outline=fg, width=max(1, int(round(1.1 * ss))))
        draw.rectangle((cx + g * 0.6, cy - d, cx + d, cy - g * 0.3), fill=fg)
        draw.rectangle((cx + g * 0.6, cy + g * 0.6, cx + d, cy + d), outline=fg, width=max(1, int(round(1.1 * ss))))
    elif kind == "theme":
        rr = size_l * 0.22 * ss
        draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=fg, width=lw)
        draw.pieslice((cx - rr, cy - rr, cx + rr, cy + rr), start=-90, end=90, fill=fg)
    elif kind == "minus":
        d = size_l * 0.20 * ss
        draw.line((cx - d, cy, cx + d, cy), fill=fg, width=lw)
    elif kind == "plus":
        d = size_l * 0.20 * ss
        draw.line((cx - d, cy, cx + d, cy), fill=fg, width=lw)
        draw.line((cx, cy - d, cx, cy + d), fill=fg, width=lw)
    elif kind == "close":
        d = size_l * 0.18 * ss
        draw.line((cx - d, cy - d, cx + d, cy + d), fill=fg, width=lw)
        draw.line((cx + d, cy - d, cx - d, cy + d), fill=fg, width=lw)


# ---------------- Pill Flow Layout (Zero Clipping!) ----------------

def _measure_pill_w(draw, text, font, has_dot, pad_x, ss):
    if text and any(ord(c) > 255 for c in text):
        try:
            f_path = getattr(font, "path", "") or ""
            if any(k in f_path.lower() for k in ("consola", "bahnschrift", "lucon", "segoe")):
                font = _font("cjk", getattr(font, "size", 12))
        except Exception:
            pass
    tw, th = _text_size(draw, text, font)
    dot_d = int(round(4.2 * ss)) if has_dot else 0
    dot_gap = int(round(4.2 * ss)) if has_dot else 0
    return int(round(tw + dot_d + dot_gap + pad_x * 2 * ss)), int(round(max(th + 5.2 * ss, 13.5 * ss)))


def _flow_pills(draw, pills, max_w_px, font, pad_x, gap_px, ss):
    """Wrap pills cleanly onto multiple rows so Tibo radar & vouchers NEVER clip."""
    rows = []
    cur_row = []
    cur_w = 0
    for item in pills or []:
        tone = item.get("tone")
        has_dot = tone in ("DANGER", "WARNING", "RADAR_DOWN", "RADAR_UP", "ACCENT")
        text = item["text"]
        pw, ph = _measure_pill_w(draw, text, font, has_dot, pad_x, ss)
        if pw > max_w_px:
            # Fit gracefully inside full row width rather than overflowing card edge
            text = _ellipsize(draw, text, font, max(24 * ss, max_w_px - (pad_x * 2 + (9 if has_dot else 0)) * ss))
            pw, ph = _measure_pill_w(draw, text, font, has_dot, pad_x, ss)
        if cur_row and cur_w + gap_px + pw > max_w_px:
            rows.append(cur_row)
            cur_row = [(item, text, pw, ph)]
            cur_w = pw
        else:
            cur_row.append((item, text, pw, ph))
            cur_w = pw if not cur_row[:-1] else cur_w + gap_px + pw
    if cur_row:
        rows.append(cur_row)
    return rows


def _render_pill_rows(draw, rows, start_x_px, start_y_px, row_step_px, gap_px, font, p, pad_x, pad_y, ss):
    style = p["STYLE"]
    sharp = style in ("swiss", "terminal")
    py = start_y_px
    for row in rows:
        px = start_x_px
        for item, text, _pw, _ph in row:
            tone = item.get("tone")
            fg_hex = p.get(tone, p["FG_SUB"]) if tone else p["FG_SUB"]
            dot_c = _rgb(p[tone]) if tone in ("DANGER", "WARNING", "RADAR_DOWN", "RADAR_UP", "ACCENT") else None
            if style == "swiss" and tone in ("DANGER", "WARNING"):
                bg_c = _tint(p["BG_CARD"], fg_hex, 0.12)
                bd_c = _tint(p["BG_CARD"], fg_hex, 0.45)
            else:
                bg_c = _tint(p["BG_WELL"], fg_hex, 0.13 if (tone and p["DARK"]) else 0.08 if tone else 0.0)
                bd_c = _tint(p["BG_WELL"], fg_hex, 0.40) if tone else _rgb(p["BORDER"])
            pw_drawn, _ = _draw_pill(
                draw, int(round(px)), int(round(py)), text, font,
                bg_rgba=bg_c, fg_rgba=_rgb(fg_hex), border_rgba=bd_c,
                dot_rgba=dot_c, pad_x=pad_x, pad_y=pad_y, ss=ss, sharp=sharp,
            )
            px += pw_drawn + gap_px
        py += row_step_px


# ---------------- 1. MICRO LAYOUT (Ultra-Compact 234px!) ----------------

def _short_brand(brand):
    return {"Antigravity": "AG", "DeepSeek": "DS"}.get(brand, brand)


def _render_micro(vm, p, scale, hovered):
    """Ultra-compact 234px inline-meter micro panel: smaller & denser than v1.7.4."""
    ss = max(1.0, float(scale)) * 2.0
    style = p["STYLE"]
    W = 234
    M = 8
    inner_w = W - M * 2

    cards = vm.get("cards") or []
    probe_img = Image.new("RGBA", (10, 10))
    probe = ImageDraw.Draw(probe_img)
    f_pill = _font("cjk", 8.0 * ss)
    gap_px = int(round(4 * ss))
    row_step_l = 17.8
    max_pill_w = (inner_w - 14) * ss

    # Pre-measure dynamic row heights so ZERO pills clip
    specs = []
    y = 32
    if not cards:
        specs.append(("empty", None, y, 72, []))
        y += 72
    else:
        for idx, card in enumerate(cards):
            kind = card["kind"]
            pill_rows = []
            if kind == "flagship":
                pills = list(card.get("pills") or [])
                # Include 5h window cleanly as a compact pill if enabled in micro mode
                sec = card.get("secondary")
                if sec is not None:
                    sec_note = (" " + sec["note"]) if sec.get("note") else ""
                    pills.insert(0, {"text": f"5h {sec['text']}{sec_note}", "tone": None})
                pill_rows = _flow_pills(probe, pills, max_pill_w, f_pill, 4.8, gap_px, ss)
                h = 28 + (len(pill_rows) * row_step_l + 4 if pill_rows else 0)
            elif kind == "dual":
                h = 28
            elif kind == "deepseek":
                has_sub = bool(card.get("spend_text") or card.get("token_text"))
                h = 43 if has_sub else 28
            else:
                h = 28
            specs.append((kind, card, y, h, pill_rows))
            y += h + (4 if idx < len(cards) - 1 else 0)

    egress = vm.get("egress") or ""
    eg_lines = [ln.strip() for ln in egress.splitlines() if ln.strip()][:2]
    if eg_lines:
        y += 6 + len(eg_lines) * 13
    H = int(math.ceil(y + M))
    pw, ph = int(round(W * ss)), int(round(H * ss))
    img = _draw_bg(pw, ph, p, ss)
    draw = ImageDraw.Draw(img, "RGBA")
    hit_boxes = []

    # Micro top strip (24px tall)
    st_tone = vm.get("status_tone", "ok")
    dot_hex = p["DANGER"] if st_tone == "error" else (p["WARNING"] if st_tone == "busy" else p["RADAR_DOWN"])
    draw.ellipse(((M + 2) * ss, 11.5 * ss, (M + 7.5) * ss, 17 * ss), fill=_rgb(dot_hex))
    f_logo = _font("mono" if style == "terminal" else "display", 9.8 * ss)
    logo_txt = "[Q]" if style == "terminal" else "QUOTA"
    lw_t, lh_t = _text_size(draw, logo_txt, f_logo)
    draw.text(((M + 11) * ss, 14 * ss - lh_t / 2 - 0.5 * ss), logo_txt, font=f_logo, fill=_rgb(p["FG_TEXT"]))

    # Compact status text between logo & buttons
    btn_size = 17.0
    btn_gap = 3.5
    btn_defs = [("refresh", "refresh"), ("cycle_layout", "layout"), ("cycle_theme", "theme"), ("close", "close")]
    total_bw = len(btn_defs) * btn_size + (len(btn_defs) - 1) * btn_gap
    bx_start = W - M - total_bw
    st_max_w = (bx_start - (M + 15) - lw_t / ss) * ss
    if st_max_w > 22 * ss:
        st_raw = vm.get("status_text") or ""
        f_st = _font_for(st_raw, "mono" if style == "terminal" else "cjk", 7.8 * ss)
        st_s = _ellipsize(draw, st_raw, f_st, st_max_w)
        _draw_text_mid(draw, (M + 15) * ss + lw_t, 14.2 * ss, st_s, f_st, _rgb(p["FG_DIM"]), align="left")

    bx = bx_start + btn_size / 2.0
    for act, icon in btn_defs:
        _draw_icon_button(draw, bx, 14.2, btn_size, icon, p, hovered == act, ss)
        hit_boxes.append((bx - btn_size / 2, 14.2 - btn_size / 2, bx + btn_size / 2, 14.2 + btn_size / 2, act, "hand2"))
        bx += btn_size + btn_gap

    # Render micro rows
    f_name = _font("mono" if style == "terminal" else "cjk_bold", 9.5 * ss)
    f_num = _font(_num_role(style), 12.0 * ss)
    f_sub = _font("cjk", 8.2 * ss)

    for kind, card, ry, rh, pill_rows in specs:
        if kind == "empty":
            _draw_card_surface(img, (M * ss, ry * ss, (W - M) * ss, (ry + rh) * ss), p, None, ss, compact=True)
            draw = ImageDraw.Draw(img, "RGBA")
            draw.text(((M + 10) * ss, (ry + 12) * ss), "暂无启用的监控源", font=f_name, fill=_rgb(p["FG_TEXT"]))
            cw_l, ch_l = 96, 22
            cx_l, cy_l = M + 10, ry + 36
            draw.rounded_rectangle((cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
                                   radius=4 * ss, fill=_tint(p["BG_CARD"], p["ACCENT"], 0.22),
                                   outline=_rgb(p["ACCENT"]), width=max(1, int(round(0.9 * ss))))
            tw, th = _text_size(draw, "选择数据源", f_sub)
            draw.text(((cx_l + cw_l / 2) * ss - tw / 2, (cy_l + ch_l / 2) * ss - th / 2), "选择数据源", font=f_sub, fill=_rgb(p["ACCENT"]))
            hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, "open_setup", "hand2"))
            continue

        brand_hex = p["BRANDS"].get(card["brand"], p["ACCENT"])
        _draw_card_surface(img, (M * ss, ry * ss, (W - M) * ss, (ry + rh) * ss), p, None, ss, accent_hex=brand_hex, compact=True)
        draw = ImageDraw.Draw(img, "RGBA")

        # Determine primary percentage for the inline background meter
        bar_pct, bar_stale = None, False
        if kind == "dual":
            bar_pct, bar_stale = card["weekly"].get("pct"), bool(card["weekly"].get("stale"))
        elif kind == "flagship":
            bar_pct, bar_stale = card["primary"].get("pct"), bool(card["primary"].get("stale"))

        bar_hex = _pct_color(bar_pct, bar_stale, brand_hex, p)

        # Inline background fill tint on top 25px strip (clipped cleanly inside card radius)
        if bar_pct is not None and bar_pct > 0:
            ratio = max(0.0, min(1.0, float(bar_pct) / 100.0))
            fill_w = max(8 * ss, (inner_w - 4) * ratio * ss)
            tint_c = _tint(p["BG_CARD"], bar_hex, 0.14 if p["DARK"] else 0.10)
            in_rad = max(1, int(round(max(1, p["MICRO_RADIUS"] - 1.5) * ss)))
            draw.rounded_rectangle(
                ((M + 2) * ss, (ry + 2) * ss, (M + 2) * ss + fill_w, (ry + 24.0) * ss),
                radius=in_rad, fill=tint_c,
            )
            _draw_progress_bar(draw, (M + 6) * ss, (ry + 24.5) * ss, (inner_w - 12) * ss, 2.2 * ss, bar_pct, bar_hex, p["TRACK"], style, ss)
        elif kind in ("dual", "flagship"):
            _draw_progress_bar(draw, (M + 6) * ss, (ry + 24.5) * ss, (inner_w - 12) * ss, 2.2 * ss, None, bar_hex, p["TRACK"], style, ss)

        # Left brand mark + short crisp name (mathematically centered vertically on ry + 13)
        sname = _short_brand(card["brand"])
        if kind == "radar":
            sname = f"{sname} 雷达"
        row_cy = (ry + 13.0) * ss
        if style == "terminal":
            name_str = ">" + sname.upper()
            _draw_text_mid(draw, (M + 6) * ss, row_cy, name_str, f_name, _rgb(brand_hex), align="left")
        elif style == "swiss":
            draw.rectangle(((M + 5) * ss, (ry + 6.5) * ss, (M + 7.5) * ss, (ry + 19.0) * ss), fill=_rgb(brand_hex))
            _draw_text_mid(draw, (M + 11) * ss, row_cy, sname, f_name, _rgb(p["FG_TEXT"]), align="left")
        else:
            draw.ellipse(((M + 6) * ss, row_cy - 2.3 * ss, (M + 10.6) * ss, row_cy + 2.3 * ss), fill=_rgb(brand_hex))
            _draw_text_mid(draw, (M + 13.5) * ss, row_cy, sname, f_name, _rgb(p["FG_TEXT"]), align="left")

        # Right-aligned live figures on the SAME single row (zero CJK tofu!)
        rx = (W - M - 7) * ss
        if kind == "dual":
            w_slot, f_slot = card["weekly"], card["five_h"]
            f_txt = f"5h {f_slot['text']}"
            ftw, _ = _draw_text_mid(draw, rx, row_cy, f_txt, _font_for(f_txt, "cjk", 8.2 * ss), _rgb(p["FG_DIM"]), align="right")
            rx -= ftw + 7 * ss
            w_val = w_slot["text"]
            f_wv = _font_for(w_val, _num_role(style), 12.0 * ss)
            wtw, _ = _draw_text_mid(draw, rx, row_cy, w_val, f_wv,
                                    _rgb(_pct_num_color(w_slot.get("pct"), w_slot.get("stale"), p)), align="right")
            rx -= wtw + 3 * ss
            _draw_text_mid(draw, rx, row_cy + 0.6 * ss, "周", f_sub, _rgb(p["FG_DIM"]), align="right")

        elif kind == "flagship":
            if card.get("cta"):
                cta_id, _ = card["cta"]
                cta_lbl = "接入 agy"
                ctw, _ = _text_size(draw, cta_lbl, f_sub)
                cw_l = ctw / ss + 12
                ch_l = 16.5
                cx_l, cy_l = W - M - 7 - cw_l, ry + 4.5
                is_hov = hovered == cta_id
                draw.rounded_rectangle(
                    (cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
                    radius=3 * ss if style in ("swiss", "terminal") else 8 * ss,
                    fill=_tint(p["BG_CARD"], brand_hex, 0.26 if is_hov else 0.14),
                    outline=_rgb(brand_hex), width=max(1, int(round(0.9 * ss))),
                )
                _draw_text_mid(draw, (cx_l + cw_l / 2) * ss, (cy_l + ch_l / 2) * ss, cta_lbl, f_sub, _rgb(brand_hex), align="center")
                hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, cta_id, "hand2"))
            else:
                pri = card["primary"]
                note_raw = (pri.get("note") or "").replace(" 重置", "").strip()
                short_note = note_raw.split()[0] if note_raw else ""
                if short_note:
                    ntw, _ = _draw_text_mid(draw, rx, row_cy, short_note, f_sub, _rgb(p["FG_DIM"]), align="right")
                    rx -= ntw + 6 * ss
                ptxt = pri["text"]
                f_pv = _font_for(ptxt, _num_role(style), 12.0 * ss)
                _draw_text_mid(draw, rx, row_cy, ptxt, f_pv,
                               _rgb(_pct_num_color(pri.get("pct"), pri.get("stale"), p)), align="right")

            if pill_rows:
                _render_pill_rows(draw, pill_rows, (M + 7) * ss, (ry + 29.5) * ss,
                                  row_step_l * ss, gap_px, f_pill, p, 4.8, 1.8, ss)

        elif kind == "radar":
            rtxt = card.get("radar_text") or "待查询"
            rtone = card.get("radar_tone")
            ractive = bool(card.get("radar_active"))
            fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
            f_rad = _font_for(rtxt, "mono" if style == "terminal" else "cjk", 8.2 * ss)
            if ractive:
                rdisp = _ellipsize(draw, rtxt, f_rad, (inner_w - 76) * ss)
                bg_c = _tint(p["BG_WELL"], fg_hex, 0.18 if p["DARK"] else 0.12)
                bd_c = _tint(p["BG_WELL"], fg_hex, 0.50)
                pw_m, ph_m = _measure_pill_w(draw, rdisp, f_rad, True, 4.8, ss)
                _draw_pill(draw, int(round(rx - pw_m)), int(round(row_cy - ph_m / 2.0)), rdisp, f_rad,
                           bg_rgba=bg_c, fg_rgba=_rgb(fg_hex), border_rgba=bd_c,
                           dot_rgba=_rgb(fg_hex), pad_x=4.8, pad_y=1.6, ss=ss,
                           sharp=style in ("swiss", "terminal"))
            else:
                rdisp = _ellipsize(draw, rtxt, f_rad, (inner_w - 72) * ss)
                _draw_text_mid(draw, rx, row_cy, rdisp, f_rad, _rgb(fg_hex), align="right")

        elif kind == "deepseek":
            rtag = card.get("right_tag") or ""
            rtone = card.get("right_tone")
            if rtag:
                fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
                bg_c = _tint(p["BG_WELL"], fg_hex, 0.16 if p["DARK"] else 0.11) if card.get("right_pill") else _rgb(p["BG_WELL"])
                bd_c = _tint(p["BG_WELL"], fg_hex, 0.45) if card.get("right_pill") else _rgb(p["BORDER"])
                pw_m, ph_m = _measure_pill_w(draw, rtag, f_pill, False, 4.5, ss)
                px_m = rx - pw_m
                _draw_pill(draw, int(round(px_m)), int(round(row_cy - ph_m / 2.0)), rtag, f_pill,
                           bg_rgba=bg_c, fg_rgba=_rgb(fg_hex), border_rgba=bd_c,
                           pad_x=4.5, pad_y=1.6, ss=ss, sharp=style in ("swiss", "terminal"))
                rx = px_m - 6 * ss
            btxt = card.get("balance_text") or "--"
            btone = card.get("balance_tone")
            bcol = p.get(btone, p["FG_TEXT"]) if btone else p["FG_TEXT"]
            f_bv = _font_for(btxt, _num_role(style), 12.0 * ss)
            _draw_text_mid(draw, rx, row_cy, btxt, f_bv, _rgb(bcol), align="right")
            sub_parts = []
            if card.get("spend_text"):
                sub_parts.append("今日 " + card["spend_text"])
            if card.get("token_text"):
                sub_parts.append(card["token_text"])
            if sub_parts:
                sub_line = _ellipsize(draw, " · ".join(sub_parts), f_sub, (inner_w - 14) * ss)
                draw.text(((M + 8) * ss, (ry + 27) * ss), sub_line, font=f_sub, fill=_rgb(p["FG_DIM"]))

    if eg_lines:
        ey = H - M - len(eg_lines) * 13
        for idx_l, ln in enumerate(eg_lines):
            eg = _ellipsize(draw, ln, f_sub, (inner_w - 4) * ss)
            draw.text(((M + 3) * ss, (ey + idx_l * 13) * ss), eg, font=f_sub,
                      fill=_rgb(p["FG_SUB"] if idx_l == 0 else p["FG_DIM"]))

    return _finalize(img, W, H, scale, hit_boxes)


# ---------------- 2. BENTO LAYOUT (336px Rich Cockpit, Wrapping Pills!) ----------------

def _draw_card_header(draw, card, x, y, w, p, ss):
    style = p["STYLE"]
    brand = card["brand"]
    brand_hex = p["BRANDS"].get(brand, p["ACCENT"])
    cy = (y + 18) * ss
    f_brand = _font(_label_role(style, bold=True), 11.5 * ss)
    bw, bh = _text_size(draw, brand, f_brand)

    if style == "terminal":
        title_str = "> " + brand.upper()
        bw, bh = _text_size(draw, title_str, f_brand)
        draw.text(((x + 12) * ss, cy - bh / 2 - 0.6 * ss), title_str, font=f_brand, fill=_rgb(brand_hex))
        cur_x = (x + 12) * ss + bw + 6 * ss
    elif style == "swiss":
        # Solid ink inverse brand badge (unmistakably Swiss editorial!)
        f_inv = _font("cjk_bold", 9.8 * ss)
        pw, _ = _draw_pill(draw, int(round((x + 12) * ss)), int(round((y + 10.5) * ss)),
                           brand, f_inv, bg_rgba=_rgb(p.get("INK", p["FG_TEXT"])),
                           fg_rgba=_rgb("#FFFFFF"), pad_x=6.0, pad_y=1.8, ss=ss, sharp=True)
        cur_x = (x + 12) * ss + pw + 6 * ss
    else:
        cx = (x + 15) * ss
        dr = 3.8 * ss
        draw.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=_rgb(brand_hex))
        draw.text(((x + 24) * ss, cy - bh / 2 - 0.8 * ss), brand, font=f_brand, fill=_rgb(p["FG_TEXT"]))
        cur_x = (x + 24) * ss + bw + 6 * ss

    plan = card.get("plan") or ""
    if plan:
        f_plan = _font_for(plan, "mono" if style == "terminal" else "cjk", 8.8 * ss)
        _, ph_p = _measure_pill_w(draw, plan, f_plan, False, 5.2, ss)
        _draw_pill(
            draw, int(round(cur_x)), int(round(cy - ph_p / 2.0)), plan, f_plan,
            bg_rgba=_tint(p["BG_CARD"], brand_hex, 0.16 if p["DARK"] else 0.10),
            fg_rgba=_rgb(brand_hex),
            border_rgba=_tint(p["BG_CARD"], brand_hex, 0.42),
            pad_x=5.2, pad_y=1.8, ss=ss, sharp=style in ("swiss", "terminal"),
        )

    rtag = card.get("right_tag") or ""
    if rtag:
        rtone = card.get("right_tone")
        fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
        f_rt = _font_for(rtag, "mono" if style == "terminal" else "cjk", 9.0 * ss)
        if card.get("right_pill"):
            pw_r, ph_r = _measure_pill_w(draw, rtag, f_rt, False, 6.0, ss)
            _draw_pill(
                draw, int(round((x + w - 12) * ss - pw_r)), int(round(cy - ph_r / 2.0)),
                rtag, f_rt,
                bg_rgba=_tint(p["BG_CARD"], fg_hex, 0.18 if p["DARK"] else 0.12),
                fg_rgba=_rgb(fg_hex),
                border_rgba=_tint(p["BG_CARD"], fg_hex, 0.48),
                pad_x=6.0, pad_y=1.8, ss=ss, sharp=style in ("swiss", "terminal"),
            )
        else:
            _draw_text_mid(draw, (x + w - 12) * ss, cy, rtag, f_rt, _rgb(fg_hex), align="right")


def _render_bento(vm, p, scale, hovered):
    ss = max(1.0, float(scale)) * 2.0
    style = p["STYLE"]
    W = 336
    M = 12
    GAP = 9
    inner_w = W - M * 2

    cards = vm.get("cards") or []
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    f_sp = _font("cjk", 8.8 * ss)
    pill_gap = int(round(5.5 * ss))
    pill_row_h = 22.0
    max_pill_w = (inner_w - 28) * ss

    layout_rows = []
    i = 0
    while i < len(cards):
        c = cards[i]
        if c["kind"] == "dual" and i + 1 < len(cards) and cards[i + 1]["kind"] == "dual":
            layout_rows.append(("pair", [c, cards[i + 1]], 118, []))
            i += 2
        elif c["kind"] == "dual":
            layout_rows.append(("wide_dual", [c], 106, []))
            i += 1
        elif c["kind"] == "flagship":
            pill_rows = _flow_pills(probe, c.get("pills") or [], max_pill_w, f_sp, 6.2, pill_gap, ss)
            h = 112 + (len(pill_rows) * pill_row_h + 6 if pill_rows else 0)
            layout_rows.append(("flagship", [c], h, pill_rows))
            i += 1
        elif c["kind"] == "radar":
            layout_rows.append(("radar", [c], 44, []))
            i += 1
        elif c["kind"] == "deepseek":
            h = 122 if c.get("token_text") else 108
            layout_rows.append(("deepseek", [c], h, []))
            i += 1
        else:
            i += 1

    header_h = 40
    body_h = sum(r[2] for r in layout_rows) + max(0, len(layout_rows) - 1) * GAP
    if not layout_rows:
        body_h = 110
    egress = vm.get("egress") or ""
    eg_lines = [ln.strip() for ln in egress.splitlines() if ln.strip()][:2]
    footer_h = (len(eg_lines) * 14 + 4) if eg_lines else 0
    H = int(math.ceil(M + header_h + body_h + (6 if footer_h else 0) + footer_h + M))

    pw, ph = int(round(W * ss)), int(round(H * ss))
    img = _draw_bg(pw, ph, p, ss)
    draw = ImageDraw.Draw(img, "RGBA")
    hit_boxes = []

    # Top command bar
    top_cy = M + 15
    if style == "terminal":
        f_word = _font("mono", 12.0 * ss)
        word = "[QUOTA]"
        ww, wh = _text_size(draw, word, f_word)
        draw.text((M * ss, top_cy * ss - wh / 2 - 0.5 * ss), word, font=f_word, fill=_rgb(p["ACCENT"]))
        st_x = M * ss + ww + 6 * ss
    elif style == "swiss":
        f_word = _font("display", 13.0 * ss)
        ww, wh = _text_size(draw, "QUOTA", f_word)
        draw.text((M * ss, top_cy * ss - wh / 2 - 0.5 * ss), "QUOTA", font=f_word, fill=_rgb(p["FG_TEXT"]))
        draw.line((M * ss, (M + 29) * ss, (W - M) * ss, (M + 29) * ss), fill=_rgb(p.get("INK", p["FG_TEXT"])), width=max(1, int(round(1.6 * ss))))
        st_x = M * ss + ww + 8 * ss
    else:
        # 4-dot prism emblem + QUOTA
        ex, ey = (M + 4) * ss, (top_cy - 4) * ss
        dot_colors = [p["BRANDS"]["Kimi"], p["BRANDS"]["Codex"], p["BRANDS"]["Antigravity"], p["BRANDS"]["DeepSeek"]]
        for di, (ox, oy) in enumerate(((0, 0), (5.5, 0), (0, 5.5), (5.5, 5.5))):
            draw.ellipse((ex + ox * ss, ey + oy * ss, ex + (ox + 3.4) * ss, ey + (oy + 3.4) * ss), fill=_rgb(dot_colors[di]))
        f_word = _font("display", 12.8 * ss)
        ww, wh = _text_size(draw, "QUOTA", f_word)
        draw.text(((M + 17) * ss, top_cy * ss - wh / 2 - 0.6 * ss), "QUOTA", font=f_word, fill=_rgb(p["FG_TEXT"]))
        st_x = (M + 23) * ss + ww

    # Right 6 command buttons: refresh, layout, theme, -, +, close
    btn_defs = [
        ("refresh", "refresh"), ("cycle_layout", "layout"), ("cycle_theme", "theme"),
        ("alpha_down", "minus"), ("alpha_up", "plus"), ("close", "close"),
    ]
    btn_size = 20.5
    btn_gap = 4.2
    total_bw = len(btn_defs) * btn_size + (len(btn_defs) - 1) * btn_gap
    btn_left_l = W - M - total_bw

    st_text = vm.get("status_text") or ""
    st_tone = vm.get("status_tone", "ok")
    dot_hex = p["DANGER"] if st_tone == "error" else (p["WARNING"] if st_tone == "busy" else p["RADAR_DOWN"])
    st_max_w = (btn_left_l - 6) * ss - st_x
    if st_text and st_max_w > 34 * ss:
        f_st = _font_for(st_text, "mono" if style == "terminal" else "cjk", 8.5 * ss)
        st_disp = _ellipsize(draw, st_text, f_st, max(20 * ss, st_max_w - 16 * ss))
        _, ph_st = _measure_pill_w(draw, st_disp, f_st, True, 5.5, ss)
        _draw_pill(
            draw, int(round(st_x)), int(round(top_cy * ss - ph_st / 2.0)), st_disp, f_st,
            bg_rgba=_rgb(p["BG_CARD"]), fg_rgba=_rgb(p["FG_SUB"]), border_rgba=_rgb(p["BORDER"]),
            dot_rgba=_rgb(dot_hex), pad_x=5.5, pad_y=2.0, ss=ss, sharp=style in ("swiss", "terminal"),
        )

    bx = btn_left_l + btn_size / 2.0
    for act, icon in btn_defs:
        _draw_icon_button(draw, bx, top_cy, btn_size, icon, p, hovered == act, ss)
        hit_boxes.append((bx - btn_size / 2, top_cy - btn_size / 2, bx + btn_size / 2, top_cy + btn_size / 2, act, "hand2"))
        bx += btn_size + btn_gap

    # Cards
    cur_y = M + header_h
    if not layout_rows:
        _draw_card_surface(img, (M * ss, cur_y * ss, (W - M) * ss, (cur_y + 106) * ss), p, None, ss)
        draw = ImageDraw.Draw(img, "RGBA")
        draw.text(((M + 18) * ss, (cur_y + 18) * ss), "暂无启用的监控源", font=_font("cjk_bold", 12 * ss), fill=_rgb(p["FG_TEXT"]))
        draw.text(((M + 18) * ss, (cur_y + 39) * ss), "点击下方按钮或右键菜单勾选数据源", font=_font("cjk", 9.5 * ss), fill=_rgb(p["FG_DIM"]))
        cw_l, ch_l = 120, 28
        cx_l, cy_l = M + 18, cur_y + 64
        draw.rounded_rectangle((cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
                               radius=14 * ss, fill=_tint(p["BG_CARD"], p["ACCENT"], 0.2),
                               outline=_rgb(p["ACCENT"]), width=max(1, int(round(1.0 * ss))))
        f_cta = _font("cjk_bold", 9.5 * ss)
        tw, th = _text_size(draw, "选择数据源", f_cta)
        draw.text(((cx_l + cw_l / 2) * ss - tw / 2, (cy_l + ch_l / 2) * ss - th / 2 - 0.5 * ss), "选择数据源", font=f_cta, fill=_rgb(p["ACCENT"]))
        hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, "open_setup", "hand2"))
    else:
        for rkind, rcards, rh, pill_rows in layout_rows:
            if rkind == "pair":
                cw = (inner_w - GAP) / 2.0
                for ci, card in enumerate(rcards):
                    _draw_bento_compact_dual(img, card, M + ci * (cw + GAP), cur_y, cw, rh, p, style, ss)
            elif rkind == "wide_dual":
                _draw_bento_wide_dual(img, rcards[0], M, cur_y, inner_w, rh, p, style, ss)
            elif rkind == "flagship":
                _draw_bento_flagship(img, rcards[0], M, cur_y, inner_w, rh, pill_rows, f_sp, pill_row_h, pill_gap, p, style, ss, hovered, hit_boxes)
            elif rkind == "radar":
                _draw_bento_radar(img, rcards[0], M, cur_y, inner_w, rh, p, style, ss)
            elif rkind == "deepseek":
                _draw_bento_deepseek(img, rcards[0], M, cur_y, inner_w, rh, p, style, ss)
            cur_y += rh + GAP

    if eg_lines:
        draw = ImageDraw.Draw(img, "RGBA")
        f_eg = _font("cjk", 8.5 * ss)
        ey = H - M - len(eg_lines) * 14
        for idx_l, ln in enumerate(eg_lines):
            eg = _ellipsize(draw, ln, f_eg, (inner_w - 8) * ss)
            draw.text(((M + 4) * ss, (ey + idx_l * 14) * ss), eg, font=f_eg,
                      fill=_rgb(p["FG_SUB"] if idx_l == 0 else p["FG_DIM"]))

    return _finalize(img, W, H, scale, hit_boxes)


def _draw_bento_flagship(img, card, x, y, w, h, pill_rows, f_sp, pill_row_h, pill_gap, p, style, ss, hovered, hit_boxes):
    brand_hex = p["BRANDS"].get(card["brand"], p["ACCENT"])
    _draw_card_surface(img, (x * ss, y * ss, (x + w) * ss, (y + h) * ss), p, None, ss, accent_hex=brand_hex)
    draw = ImageDraw.Draw(img, "RGBA")
    _draw_card_header(draw, card, x, y, w, p, ss)

    primary = card["primary"]
    secondary = card.get("secondary")
    pct = primary.get("pct")
    stale = bool(primary.get("stale"))

    lx = (x + 14) * ss
    f_lbl = _font("cjk", 9.0 * ss)
    draw.text((lx, (y + 34) * ss), primary["label"], font=f_lbl, fill=_rgb(p["FG_DIM"]))

    f_big = _font_for(primary["text"], _num_role(style), 26.0 * ss)
    draw.text((lx, (y + 47) * ss), primary["text"], font=f_big, fill=_rgb(_pct_num_color(pct, stale, p)))

    f_note = _font("cjk", 8.8 * ss)
    max_note_w = (w - (146 if (secondary or card.get("cta")) else 92)) * ss
    note_str = _ellipsize(draw, primary.get("note") or "", f_note, max_note_w)
    draw.text((lx, (y + 79) * ss), note_str, font=f_note, fill=_rgb(p["FG_DIM"]))

    if card.get("cta"):
        cta_id, cta_label = card["cta"]
        cw_l, ch_l = 112, 30
        cx_l, cy_l = x + w - 14 - cw_l, y + 48
        is_hov = hovered == cta_id
        draw.rounded_rectangle(
            (cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
            radius=(3 if style in ("swiss", "terminal") else 15) * ss,
            fill=_tint(p["BG_CARD"], brand_hex, 0.25 if is_hov else 0.14),
            outline=_tint(p["BG_CARD"], brand_hex, 0.72 if is_hov else 0.45),
            width=max(1, int(round(1.0 * ss))),
        )
        f_cta = _font("cjk_bold", 9.5 * ss)
        ctw, cth = _text_size(draw, cta_label, f_cta)
        draw.text(((cx_l + cw_l / 2) * ss - ctw / 2, (cy_l + ch_l / 2) * ss - cth / 2 - 0.6 * ss),
                  cta_label, font=f_cta, fill=_rgb(brand_hex))
        hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, cta_id, "hand2"))
    elif secondary is not None:
        wx_l, wy_l, ww_l, wh_l = x + w - 124, y + 34, 110, 56
        draw.rounded_rectangle(
            (wx_l * ss, wy_l * ss, (wx_l + ww_l) * ss, (wy_l + wh_l) * ss),
            radius=p["MICRO_RADIUS"] * ss,
            fill=_rgb(p["BG_WELL"]),
            outline=_tint(p["BG_CARD"], p["BORDER"], 0.8),
            width=max(1, int(round(0.8 * ss))),
        )
        spct, sstale = secondary.get("pct"), bool(secondary.get("stale"))
        draw.text(((wx_l + 9) * ss, (wy_l + 5.5) * ss), secondary["label"], font=f_lbl, fill=_rgb(p["FG_DIM"]))
        draw.text(((wx_l + 9) * ss, (wy_l + 18.5) * ss), secondary["text"],
                  font=_font(_num_role(style), 15.0 * ss), fill=_rgb(_pct_num_color(spct, sstale, p)))
        snote = _ellipsize(draw, secondary.get("note") or "", _font("cjk", 8.3 * ss), (ww_l - 16) * ss)
        draw.text(((wx_l + 9) * ss, (wy_l + 37.5) * ss), snote, font=_font("cjk", 8.3 * ss), fill=_rgb(p["FG_DIM"]))
        _draw_progress_bar(draw, (wx_l + 9) * ss, (wy_l + wh_l - 6.5) * ss, (ww_l - 18) * ss, 3.0 * ss,
                           spct, _pct_color(spct, sstale, brand_hex, p), p["TRACK"], style, ss)
    else:
        _draw_gauge(draw, (x + w - 42) * ss, (y + 61) * ss, 22 * ss, pct,
                    _pct_color(pct, stale, brand_hex, p), p["TRACK"], p, ss,
                    label_text=f"{int(pct)}%" if pct is not None else "--")

    _draw_progress_bar(draw, (x + 14) * ss, (y + 98) * ss, (w - 28) * ss, 5.2 * ss,
                       pct, _pct_color(pct, stale, brand_hex, p), p["TRACK"], style, ss)

    if pill_rows:
        _render_pill_rows(draw, pill_rows, (x + 14) * ss, (y + 112) * ss,
                          pill_row_h * ss, pill_gap, f_sp, p, 6.2, 2.0, ss)


def _draw_bento_wide_dual(img, card, x, y, w, h, p, style, ss):
    brand_hex = p["BRANDS"].get(card["brand"], p["ACCENT"])
    _draw_card_surface(img, (x * ss, y * ss, (x + w) * ss, (y + h) * ss), p, None, ss, accent_hex=brand_hex)
    draw = ImageDraw.Draw(img, "RGBA")
    _draw_card_header(draw, card, x, y, w, p, ss)

    well_gap = 8
    well_w = (w - 28 - well_gap) / 2.0
    for idx, slot in enumerate((card["five_h"], card["weekly"])):
        wx = x + 14 + idx * (well_w + well_gap)
        wy, wh = y + 34, h - 46
        draw.rounded_rectangle(
            (wx * ss, wy * ss, (wx + well_w) * ss, (wy + wh) * ss),
            radius=p["MICRO_RADIUS"] * ss, fill=_rgb(p["BG_WELL"]),
            outline=_tint(p["BG_CARD"], p["BORDER"], 0.75), width=max(1, int(round(0.8 * ss))),
        )
        pct, stale = slot.get("pct"), bool(slot.get("stale"))
        draw.text(((wx + 10) * ss, (wy + 5.5) * ss), slot["label"], font=_font("cjk", 9.0 * ss), fill=_rgb(p["FG_DIM"]))
        draw.text(((wx + 10) * ss, (wy + 18) * ss), slot["text"], font=_font(_num_role(style), 16.5 * ss),
                  fill=_rgb(_pct_num_color(pct, stale, p)))
        note = _ellipsize(draw, slot.get("note") or "", _font("cjk", 8.4 * ss), (well_w - 20) * ss)
        draw.text(((wx + 10) * ss, (wy + 37.5) * ss), note, font=_font("cjk", 8.4 * ss), fill=_rgb(p["FG_DIM"]))
        _draw_progress_bar(draw, (wx + 10) * ss, (wy + wh - 7) * ss, (well_w - 20) * ss, 3.6 * ss,
                           pct, _pct_color(pct, stale, brand_hex, p), p["TRACK"], style, ss)


def _draw_bento_compact_dual(img, card, x, y, w, h, p, style, ss):
    brand_hex = p["BRANDS"].get(card["brand"], p["ACCENT"])
    _draw_card_surface(img, (x * ss, y * ss, (x + w) * ss, (y + h) * ss), p, None, ss, accent_hex=brand_hex)
    draw = ImageDraw.Draw(img, "RGBA")

    cy = (y + 17) * ss
    if style == "terminal":
        f_b = _font("mono", 10.5 * ss)
        b_txt = ">" + card["brand"].upper()
        bw, bh = _text_size(draw, b_txt, f_b)
        draw.text(((x + 11) * ss, cy - bh / 2 - 0.5 * ss), b_txt, font=f_b, fill=_rgb(brand_hex))
    elif style == "swiss":
        f_b = _font("cjk_bold", 9.5 * ss)
        bw, _ = _draw_pill(draw, int(round((x + 11) * ss)), int(round((y + 10) * ss)),
                           card["brand"], f_b, bg_rgba=_rgb(p.get("INK", p["FG_TEXT"])),
                           fg_rgba=_rgb("#FFFFFF"), pad_x=5.0, pad_y=1.4, ss=ss, sharp=True)
    else:
        cx = (x + 12) * ss
        dr = 3.4 * ss
        draw.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=_rgb(brand_hex))
        f_b = _font("cjk_bold", 11 * ss)
        bw, bh = _text_size(draw, card["brand"], f_b)
        draw.text(((x + 20) * ss, cy - bh / 2 - 0.7 * ss), card["brand"], font=f_b, fill=_rgb(p["FG_TEXT"]))

    plan = card.get("plan") or ""
    if plan:
        f_p = _font("mono" if style == "terminal" else "cjk", 8.3 * ss)
        ps = _ellipsize(draw, plan, f_p, (w - 30) * ss - bw)
        pw_t, ph_t = _text_size(draw, ps, f_p)
        draw.text(((x + w - 10) * ss - pw_t, cy - ph_t / 2 - 0.4 * ss), ps, font=f_p, fill=_rgb(brand_hex))

    weekly, five_h = card["weekly"], card["five_h"]
    wpct, wstale = weekly.get("pct"), bool(weekly.get("stale"))
    draw.text(((x + 12) * ss, (y + 33) * ss), "每周", font=_font("cjk", 8.8 * ss), fill=_rgb(p["FG_DIM"]))
    draw.text(((x + 12) * ss, (y + 45) * ss), weekly["text"], font=_font(_num_role(style), 19.5 * ss),
              fill=_rgb(_pct_num_color(wpct, wstale, p)))
    _draw_progress_bar(draw, (x + 12) * ss, (y + 72) * ss, (w - 24) * ss, 4.2 * ss,
                       wpct, _pct_color(wpct, wstale, brand_hex, p), p["TRACK"], style, ss)

    # Bottom 5h sub-row
    draw.line(((x + 12) * ss, (y + 84) * ss, (x + w - 12) * ss, (y + 84) * ss),
              fill=_rgb(p["BORDER"]), width=max(1, int(round(0.7 * ss))))
    fpct, fstale = five_h.get("pct"), bool(five_h.get("stale"))
    draw.text(((x + 12) * ss, (y + 90) * ss), "5小时", font=_font("cjk", 8.5 * ss), fill=_rgb(p["FG_DIM"]))
    f_5 = _font(_num_role(style), 11.2 * ss)
    fw, _ = _text_size(draw, five_h["text"], f_5)
    draw.text(((x + w - 12) * ss - fw, (y + 88.5) * ss), five_h["text"], font=f_5,
              fill=_rgb(_pct_num_color(fpct, fstale, p)))
    _draw_progress_bar(draw, (x + 12) * ss, (y + 106) * ss, (w - 24) * ss, 3.0 * ss,
                       fpct, _pct_color(fpct, fstale, brand_hex, p), p["TRACK"], style, ss)


def _draw_bento_radar(img, card, x, y, w, h, p, style, ss):
    brand_hex = p["BRANDS"].get(card["brand"], p["ACCENT"])
    _draw_card_surface(img, (x * ss, y * ss, (x + w) * ss, (y + h) * ss), p, None, ss, accent_hex=brand_hex, compact=True)
    draw = ImageDraw.Draw(img, "RGBA")
    rtxt = card.get("radar_text") or "待查询"
    rtone = card.get("radar_tone")
    ractive = bool(card.get("radar_active"))
    fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
    cy = (y + h / 2.0) * ss

    f_brand = _font(_label_role(style, bold=True), 11.2 * ss)
    brand = card["brand"]
    if style == "terminal":
        title_str = "> " + brand.upper()
        bw, bh = _text_size(draw, title_str, f_brand)
        draw.text(((x + 12) * ss, cy - bh / 2 - 0.5 * ss), title_str, font=f_brand, fill=_rgb(brand_hex))
        cur_x = (x + 12) * ss + bw + 6 * ss
    elif style == "swiss":
        f_inv = _font("cjk_bold", 9.4 * ss)
        _, ph_b = _measure_pill_w(draw, brand, f_inv, False, 5.5, ss)
        pw, _ = _draw_pill(draw, int(round((x + 12) * ss)), int(round(cy - ph_b / 2.0)),
                           brand, f_inv, bg_rgba=_rgb(p.get("INK", p["FG_TEXT"])),
                           fg_rgba=_rgb("#FFFFFF"), pad_x=5.5, pad_y=1.6, ss=ss, sharp=True)
        cur_x = (x + 12) * ss + pw + 6 * ss
    else:
        cx = (x + 15) * ss
        dr = 3.6 * ss
        draw.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=_rgb(brand_hex))
        bw, bh = _text_size(draw, brand, f_brand)
        draw.text(((x + 24) * ss, cy - bh / 2 - 0.6 * ss), brand, font=f_brand, fill=_rgb(p["FG_TEXT"]))
        cur_x = (x + 24) * ss + bw + 6 * ss

    plan = card.get("plan") or "雷达"
    f_plan = _font_for(plan, "mono" if style == "terminal" else "cjk", 8.5 * ss)
    _, ph_p = _measure_pill_w(draw, plan, f_plan, False, 4.8, ss)
    _draw_pill(draw, int(round(cur_x)), int(round(cy - ph_p / 2.0)), plan, f_plan,
               bg_rgba=_tint(p["BG_CARD"], brand_hex, 0.16 if p["DARK"] else 0.10),
               fg_rgba=_rgb(brand_hex), border_rgba=_tint(p["BG_CARD"], brand_hex, 0.42),
               pad_x=4.8, pad_y=1.6, ss=ss, sharp=style in ("swiss", "terminal"))

    f_rt = _font_for(rtxt, "mono" if style == "terminal" else "cjk", 9.0 * ss)
    rdisp = _ellipsize(draw, rtxt, f_rt, (w - 156) * ss)
    dot_c = _rgb(fg_hex) if ractive else None
    bg_c = _tint(p["BG_WELL"], fg_hex, 0.18 if (ractive and p["DARK"]) else 0.12 if ractive else 0.0)
    bd_c = _tint(p["BG_WELL"], fg_hex, 0.50) if ractive else _rgb(p["BORDER"])
    pw_r, ph_r = _measure_pill_w(draw, rdisp, f_rt, bool(dot_c), 6.0, ss)
    _draw_pill(draw, int(round((x + w - 12) * ss - pw_r)), int(round(cy - ph_r / 2.0)),
               rdisp, f_rt, bg_rgba=bg_c, fg_rgba=_rgb(fg_hex), border_rgba=bd_c,
               dot_rgba=dot_c, pad_x=6.0, pad_y=2.0, ss=ss, sharp=style in ("swiss", "terminal"))


def _draw_bento_deepseek(img, card, x, y, w, h, p, style, ss):
    brand_hex = p["BRANDS"].get("DeepSeek", p["ACCENT"])
    _draw_card_surface(img, (x * ss, y * ss, (x + w) * ss, (y + h) * ss), p, None, ss, accent_hex=brand_hex)
    draw = ImageDraw.Draw(img, "RGBA")
    _draw_card_header(draw, card, x, y, w, p, ss)

    lx = (x + 14) * ss
    draw.text((lx, (y + 36) * ss), "账户余额", font=_font("cjk", 9.0 * ss), fill=_rgb(p["FG_DIM"]))
    btone = card.get("balance_tone")
    bcol = p.get(btone, p["FG_TEXT"]) if btone else p["FG_TEXT"]
    draw.text((lx, (y + 50) * ss), card.get("balance_text") or "--", font=_font(_num_role(style), 23.0 * ss), fill=_rgb(bcol))

    wx_l, wy_l, ww_l, wh_l = x + w - 118, y + 36, 104, 48
    draw.rounded_rectangle(
        (wx_l * ss, wy_l * ss, (wx_l + ww_l) * ss, (wy_l + wh_l) * ss),
        radius=p["MICRO_RADIUS"] * ss, fill=_rgb(p["BG_WELL"]),
        outline=_tint(p["BG_CARD"], p["BORDER"], 0.8), width=max(1, int(round(0.8 * ss))),
    )
    draw.text(((wx_l + 10) * ss, (wy_l + 6) * ss), "今日估算", font=_font("cjk", 8.6 * ss), fill=_rgb(p["FG_DIM"]))
    draw.text(((wx_l + 10) * ss, (wy_l + 20) * ss), card.get("spend_text") or "--",
              font=_font(_num_role(style), 14.2 * ss), fill=_rgb(p["FG_TEXT"]))

    tok = card.get("token_text") or ""
    if tok:
        draw.line(((x + 14) * ss, (y + 93) * ss, (x + w - 14) * ss, (y + 93) * ss),
                  fill=_rgb(p["BORDER"]), width=max(1, int(round(0.7 * ss))))
        f_tok_l = _font("cjk", 8.6 * ss)
        f_tok_v = _font_for(tok, "mono" if style == "terminal" else "cjk", 8.6 * ss)
        draw.text((lx, (y + 99) * ss), "本机 Harness 消耗", font=f_tok_l, fill=_rgb(p["FG_DIM"]))
        tw, _ = _text_size(draw, tok, f_tok_v)
        draw.text(((x + w - 14) * ss - tw, (y + 99) * ss), tok, font=f_tok_v, fill=_rgb(p["FG_SUB"]))


# ---------------- 3. DOCK LAYOUT (Horizontal Edge HUD Strip!) ----------------

def _render_dock(vm, p, scale, hovered):
    """Sleek horizontal edge-docked HUD strip (~96px tall), modules left-to-right."""
    ss = max(1.0, float(scale)) * 2.0
    style = p["STYLE"]
    M = 8
    GAP = 7
    SPINE_W = 28

    cards = vm.get("cards") or []
    # Assign tailored module widths so Codex Tibo radar & DeepSeek tariff pill never clip
    modules = []
    for card in cards:
        kind = card["kind"]
        if kind == "dual":
            mw = 128
        elif kind == "flagship":
            # Wider if it has pills (e.g. Codex vouchers + Tibo radar)
            mw = 188 if card.get("pills") else 148
        elif kind == "radar":
            mw = 144
        elif kind == "deepseek":
            mw = 166
        else:
            mw = 136
        modules.append((card, mw))

    if not modules:
        W = M * 2 + SPINE_W + GAP + 200
    else:
        W = M * 2 + SPINE_W + GAP + sum(mw for _, mw in modules) + max(0, len(modules) - 1) * GAP

    max_pills = max((len(c.get("pills") or []) for c, _ in modules if c["kind"] == "flagship"), default=0)
    egress = vm.get("egress") or ""
    eg_line = " · ".join(ln.strip() for ln in egress.splitlines() if ln.strip())
    body_h = 98 + max(0, min(3, max_pills) - 2) * 12
    H = body_h + (17 if eg_line else 0)
    pw, ph = int(round(W * ss)), int(round(H * ss))
    img = _draw_bg(pw, ph, p, ss)
    draw = ImageDraw.Draw(img, "RGBA")
    hit_boxes = []

    # Left vertical control spine
    _draw_card_surface(img, (M * ss, M * ss, (M + SPINE_W) * ss, (body_h - M) * ss), p, None, ss, compact=True)
    draw = ImageDraw.Draw(img, "RGBA")
    st_tone = vm.get("status_tone", "ok")
    dot_hex = p["DANGER"] if st_tone == "error" else (p["WARNING"] if st_tone == "busy" else p["RADAR_DOWN"])
    scx = M + SPINE_W / 2.0
    draw.ellipse(((scx - 2.6) * ss, (M + 5) * ss, (scx + 2.6) * ss, (M + 10.2) * ss), fill=_rgb(dot_hex))

    btn_size = 16.5
    btn_defs = [("refresh", "refresh"), ("cycle_layout", "layout"), ("cycle_theme", "theme"), ("close", "close")]
    by = M + 21.5
    for act, icon in btn_defs:
        _draw_icon_button(draw, scx, by, btn_size, icon, p, hovered == act, ss)
        hit_boxes.append((scx - btn_size / 2, by - btn_size / 2, scx + btn_size / 2, by + btn_size / 2, act, "hand2"))
        by += 18.2

    # Horizontal provider modules
    cur_x = M + SPINE_W + GAP
    mh = body_h - M * 2
    f_b = _font(_label_role(style, bold=True), 10.0 * ss)
    f_num = _font(_num_role(style), 18.5 * ss)
    f_sub = _font("cjk", 8.2 * ss)

    if not modules:
        _draw_card_surface(img, (cur_x * ss, M * ss, (W - M) * ss, (body_h - M) * ss), p, None, ss, compact=True)
        draw = ImageDraw.Draw(img, "RGBA")
        draw.text(((cur_x + 12) * ss, (M + 20) * ss), "暂无启用的监控源", font=f_b, fill=_rgb(p["FG_TEXT"]))
        cw_l, ch_l = 96, 22
        cx_l, cy_l = cur_x + 12, M + 46
        draw.rounded_rectangle((cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
                               radius=4 * ss, fill=_tint(p["BG_CARD"], p["ACCENT"], 0.2), outline=_rgb(p["ACCENT"]))
        tw, th = _text_size(draw, "选择数据源", f_sub)
        draw.text(((cx_l + cw_l / 2) * ss - tw / 2, (cy_l + ch_l / 2) * ss - th / 2), "选择数据源", font=f_sub, fill=_rgb(p["ACCENT"]))
        hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, "open_setup", "hand2"))

    for card, mw in modules:
        brand = card["brand"]
        brand_hex = p["BRANDS"].get(brand, p["ACCENT"])
        _draw_card_surface(img, (cur_x * ss, M * ss, (cur_x + mw) * ss, (M + mh) * ss), p, None, ss, accent_hex=brand_hex, compact=True)
        draw = ImageDraw.Draw(img, "RGBA")

        # Module header
        if style == "terminal":
            draw.text(((cur_x + 8) * ss, (M + 7) * ss), ">" + _short_brand(brand).upper(), font=f_b, fill=_rgb(brand_hex))
        elif style == "swiss":
            _draw_pill(draw, int(round((cur_x + 8) * ss)), int(round((M + 6.5) * ss)),
                       _short_brand(brand), _font("cjk_bold", 8.5 * ss),
                       bg_rgba=_rgb(p.get("INK", p["FG_TEXT"])), fg_rgba=_rgb("#FFFFFF"),
                       pad_x=4.5, pad_y=1.0, ss=ss, sharp=True)
        else:
            draw.ellipse(((cur_x + 8) * ss, (M + 10.5) * ss, (cur_x + 13) * ss, (M + 15.5) * ss), fill=_rgb(brand_hex))
            draw.text(((cur_x + 16) * ss, (M + 6.5) * ss), brand, font=f_b, fill=_rgb(p["FG_TEXT"]))

        kind = card["kind"]
        if kind == "dual":
            wk, f5 = card["weekly"], card["five_h"]
            wpct, wstale = wk.get("pct"), bool(wk.get("stale"))
            draw.text(((cur_x + 8) * ss, (M + 24) * ss), wk["text"], font=f_num,
                      fill=_rgb(_pct_num_color(wpct, wstale, p)))
            _draw_progress_bar(draw, (cur_x + 8) * ss, (M + 48) * ss, (mw - 16) * ss, 3.8 * ss,
                               wpct, _pct_color(wpct, wstale, brand_hex, p), p["TRACK"], style, ss)
            draw.text(((cur_x + 8) * ss, (M + 59) * ss), f"5h {f5['text']}", font=f_sub,
                      fill=_rgb(_pct_num_color(f5.get("pct"), f5.get("stale"), p)))
            f5_note = _ellipsize(draw, f5.get("note") or "", f_sub, (mw - 58) * ss)
            if f5_note:
                ntw, _ = _text_size(draw, f5_note, f_sub)
                draw.text(((cur_x + mw - 8) * ss - ntw, (M + 59) * ss), f5_note, font=f_sub, fill=_rgb(p["FG_DIM"]))

        elif kind == "flagship":
            pri = card["primary"]
            pct, stale = pri.get("pct"), bool(pri.get("stale"))
            if card.get("cta"):
                cta_id, cta_lbl = card["cta"]
                cw_l, ch_l = mw - 18, 22
                cx_l, cy_l = cur_x + 9, M + 28
                is_hov = hovered == cta_id
                draw.rounded_rectangle(
                    (cx_l * ss, cy_l * ss, (cx_l + cw_l) * ss, (cy_l + ch_l) * ss),
                    radius=4 * ss if style in ("swiss", "terminal") else 11 * ss,
                    fill=_tint(p["BG_CARD"], brand_hex, 0.24 if is_hov else 0.14),
                    outline=_rgb(brand_hex), width=max(1, int(round(0.9 * ss))),
                )
                tw, th = _text_size(draw, cta_lbl, f_sub)
                draw.text(((cx_l + cw_l / 2) * ss - tw / 2, (cy_l + ch_l / 2) * ss - th / 2 - 0.3 * ss),
                          cta_lbl, font=f_sub, fill=_rgb(brand_hex))
                hit_boxes.append((cx_l, cy_l, cx_l + cw_l, cy_l + ch_l, cta_id, "hand2"))
            else:
                draw.text(((cur_x + 8) * ss, (M + 22) * ss), pri["text"], font=f_num,
                          fill=_rgb(_pct_num_color(pct, stale, p)))
                sec = card.get("secondary")
                if sec is not None:
                    s_txt = f"5h {sec['text']}"
                    stw, _ = _text_size(draw, s_txt, f_sub)
                    draw.text(((cur_x + mw - 8) * ss - stw, (M + 29) * ss), s_txt, font=f_sub,
                              fill=_rgb(_pct_num_color(sec.get("pct"), sec.get("stale"), p)))
                else:
                    n_txt = (pri.get("note") or "").replace(" 重置", "").strip()
                    if n_txt:
                        n_disp = _ellipsize(draw, n_txt, f_sub, (mw - 76) * ss)
                        ntw, _ = _text_size(draw, n_disp, f_sub)
                        draw.text(((cur_x + mw - 8) * ss - ntw, (M + 29) * ss), n_disp, font=f_sub, fill=_rgb(p["FG_DIM"]))
                _draw_progress_bar(draw, (cur_x + 8) * ss, (M + 45) * ss, (mw - 16) * ss, 3.6 * ss,
                                   pct, _pct_color(pct, stale, brand_hex, p), p["TRACK"], style, ss)

            # Up to 3 full-width crisp signal lines so Tibo radar & vouchers NEVER clip or drop!
            pills = card.get("pills") or []
            sy = M + 53
            for item in pills[:3]:
                tone = item.get("tone")
                fg_hex = p.get(tone, p["FG_SUB"]) if tone else p["FG_SUB"]
                line_txt = _ellipsize(draw, item["text"], f_sub, (mw - 16) * ss)
                draw.text(((cur_x + 8) * ss, sy * ss), line_txt, font=f_sub, fill=_rgb(fg_hex))
                sy += 12.2

        elif kind == "radar":
            rtxt = card.get("radar_text") or "待查询"
            rtone = card.get("radar_tone")
            ractive = bool(card.get("radar_active"))
            fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
            draw.text(((cur_x + 8) * ss, (M + 26) * ss), "重置雷达", font=f_sub, fill=_rgb(p["FG_DIM"]))
            f_rad = _font_for(rtxt, "mono" if style == "terminal" else "cjk", 9.0 * ss)
            rdisp = _ellipsize(draw, rtxt, f_rad, (mw - 20) * ss)
            if ractive:
                bg_c = _tint(p["BG_WELL"], fg_hex, 0.18 if p["DARK"] else 0.12)
                bd_c = _tint(p["BG_WELL"], fg_hex, 0.50)
                _draw_pill(draw, int(round((cur_x + 8) * ss)), int(round((M + 44) * ss)), rdisp, f_rad,
                           bg_rgba=bg_c, fg_rgba=_rgb(fg_hex), border_rgba=bd_c,
                           dot_rgba=_rgb(fg_hex), pad_x=5.0, pad_y=1.8, ss=ss,
                           sharp=style in ("swiss", "terminal"))
            else:
                draw.text(((cur_x + 8) * ss, (M + 46) * ss), rdisp, font=f_rad, fill=_rgb(fg_hex))

        elif kind == "deepseek":
            rtag = card.get("right_tag") or ""
            rtone = card.get("right_tone")
            if rtag:
                fg_hex = p.get(rtone, p["FG_DIM"]) if rtone else p["FG_DIM"]
                f_rt = _font("cjk", 7.8 * ss)
                pw_r, ph_r = _measure_pill_w(draw, rtag, f_rt, False, 4.5, ss)
                _draw_pill(
                    draw, int(round((cur_x + mw - 8) * ss - pw_r)), int(round((M + 13.0) * ss - ph_r / 2.0)), rtag, f_rt,
                    bg_rgba=_tint(p["BG_WELL"], fg_hex, 0.16 if p["DARK"] else 0.11),
                    fg_rgba=_rgb(fg_hex), border_rgba=_tint(p["BG_WELL"], fg_hex, 0.45),
                    pad_x=4.5, pad_y=1.4, ss=ss, sharp=style in ("swiss", "terminal"),
                )
            btone = card.get("balance_tone")
            bcol = p.get(btone, p["FG_TEXT"]) if btone else p["FG_TEXT"]
            draw.text(((cur_x + 8) * ss, (M + 26) * ss), card.get("balance_text") or "--",
                      font=_font(_num_role(style), 17.5 * ss), fill=_rgb(bcol))
            sp = card.get("spend_text") or "--"
            draw.text(((cur_x + 8) * ss, (M + 52) * ss), f"今日 {sp}", font=f_sub, fill=_rgb(p["FG_SUB"]))
            tok = card.get("token_text") or ""
            if tok:
                draw.text(((cur_x + 8) * ss, (M + 65) * ss), _ellipsize(draw, tok, f_sub, (mw - 16) * ss),
                          font=f_sub, fill=_rgb(p["FG_DIM"]))

        cur_x += mw + GAP

    if eg_line:
        draw = ImageDraw.Draw(img, "RGBA")
        eg = _ellipsize(draw, eg_line, f_sub, (W - M * 2 - 4) * ss)
        draw.text(((M + 2) * ss, (body_h - 1) * ss), eg, font=f_sub, fill=_rgb(p["FG_SUB"]))

    return _finalize(img, W, H, scale, hit_boxes)


# ---------------- Public Entry ----------------

def _finalize(img, W, H, scale, hit_boxes):
    out_w = max(1, int(round(W * scale)))
    out_h = max(1, int(round(H * scale)))
    final = img.resize((out_w, out_h), Image.Resampling.LANCZOS).convert("RGB")
    return final, W, H, hit_boxes


def render_cockpit(vm, theme_name="obsidian", scale=1.0, hovered=None, layout_name=None):
    """Render the complete widget surface and return (PIL.Image, logical_w, logical_h, hit_boxes)."""
    tid = resolve_theme(theme_name)
    p = THEMES[tid]
    lid = resolve_layout(layout_name or vm.get("layout") or DEFAULT_LAYOUT)
    if lid == "micro":
        return _render_micro(vm, p, scale, hovered)
    if lid == "dock":
        return _render_dock(vm, p, scale, hovered)
    return _render_bento(vm, p, scale, hovered)
