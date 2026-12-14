"""Generate the skeuomorphic PitchLab icon (HD, multi-size).

Draws a realistic-looking brushed-metal gauge with a glossy knob and a glowing
teal arc on a dark rounded tile. Rendered at 2x and downsampled for crisp edges.
Outputs:
  build/icon_1024.png     master
  src/assets/icon.png     256px runtime asset
  build/app.ico           multi-size exe icon
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 2                      # supersampling factor
W = 1024 * S               # working canvas


def px(v: float) -> int:
    return int(round(v * S))


def lin_gradient(size, stops, vertical=True):
    """stops: [(pos0..1, (r,g,b,a)), ...]"""
    w, h = size
    n = h if vertical else w
    t = np.linspace(0.0, 1.0, n)
    pos = [s[0] for s in stops]
    cols = np.array([s[1] for s in stops], dtype=np.float64)
    ch = [np.interp(t, pos, cols[:, c]) for c in range(4)]
    arr = np.stack(ch, axis=1)  # n x 4
    if vertical:
        arr = np.repeat(arr[:, None, :], w, axis=1)
    else:
        arr = np.repeat(arr[None, :, :], h, axis=0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def radial_gradient(size, center, radius, stops):
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    d = np.sqrt((x - center[0]) ** 2 + (y - center[1]) ** 2) / radius
    d = np.clip(d, 0, 1)
    pos = [s[0] for s in stops]
    cols = np.array([s[1] for s in stops], dtype=np.float64)
    ch = [np.interp(d, pos, cols[:, c]) for c in range(4)]
    arr = np.stack(ch, axis=2)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def rounded_mask(box, radius):
    m = Image.new("L", (W, W), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([px(box[0]), px(box[1]), px(box[2]), px(box[3])], radius=px(radius), fill=255)
    return m


def circle_mask(cx, cy, r):
    m = Image.new("L", (W, W), 0)
    ImageDraw.Draw(m).ellipse([px(cx - r), px(cy - r), px(cx + r), px(cy + r)], fill=255)
    return m


def colorize(mask, color, alpha=255):
    layer = Image.new("RGBA", (W, W), color)
    a = mask.point(lambda v: int(v * alpha / 255))
    layer.putalpha(a)
    return layer


def add(base, layer):
    return Image.alpha_composite(base, layer)


def main():
    # ------------------------------------------------------------------ tile
    base = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    tile_mask = rounded_mask((40, 40, 984, 984), 222)

    tile = lin_gradient((W, W), [
        (0.00, (30, 74, 78, 255)),
        (0.45, (16, 44, 48, 255)),
        (1.00, (7, 18, 21, 255)),
    ], vertical=True)
    # soft top-left sheen
    sheen = radial_gradient((W, W), (px(330), px(280)), px(620), [
        (0.0, (140, 240, 226, 60)),
        (0.6, (60, 140, 135, 18)),
        (1.0, (0, 0, 0, 0)),
    ])
    tile = add(tile, sheen)
    # inner edge shadow (darkening at the rim)
    inv = Image.new("L", (W, W), 0)
    inv.paste(tile_mask)
    inv = Image.eval(inv, lambda v: 255 - v)
    blur = inv.filter(ImageFilter.GaussianBlur(px(46)))
    edge_dark = Image.new("RGBA", (W, W), (0, 0, 0, 255))
    edge_dark.putalpha(blur.point(lambda v: int(v * 0.62)))
    tile = add(tile, edge_dark)
    # top bevel highlight
    bevel = Image.new("L", (W, W), 0)
    bd = ImageDraw.Draw(bevel)
    bd.rounded_rectangle([px(48), px(48), px(976), px(976)], radius=px(214), outline=255, width=px(2))
    bevel_img = bevel.filter(ImageFilter.GaussianBlur(px(0.6)))
    tile = add(tile, colorize(bevel_img, (255, 255, 255), 46))
    base.paste(tile, (0, 0), tile_mask)

    # ------------------------------------------------------------------ dial geometry
    cx, cy = 512, 498
    r_metal, r_face = 352, 320

    # dial drop shadow
    shadow = Image.new("L", (W, W), 0)
    ImageDraw.Draw(shadow).ellipse(
        [px(cx - r_metal), px(cy - r_metal + 20), px(cx + r_metal), px(cy + r_metal + 20)], fill=255
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(px(26)))
    base = add(base, Image.merge("RGBA", (
        Image.new("L", (W, W), 0), Image.new("L", (W, W), 0), Image.new("L", (W, W), 0),
        shadow.point(lambda v: int(v * 0.55)),
    )))

    # metal ring (big circle minus inner face)
    inner = circle_mask(cx, cy, r_face)
    ring_mask = Image.new("L", (W, W), 0)
    ring_mask.paste(255, mask=circle_mask(cx, cy, r_metal))
    ring_mask.paste(0, mask=inner)
    ring = lin_gradient((W, W), [
        (0.0, (236, 245, 243, 255)),
        (0.25, (150, 172, 170, 255)),
        (0.55, (74, 94, 93, 255)),
        (0.78, (150, 172, 170, 255)),
        (1.0, (40, 54, 54, 255)),
    ], vertical=False)
    base.paste(ring, (0, 0), ring_mask)

    # face
    face = radial_gradient((W, W), (px(cx - 40), px(cy - 60)), px(430), [
        (0.0, (44, 78, 83, 255)),
        (0.55, (22, 44, 48, 255)),
        (1.0, (9, 20, 23, 255)),
    ])
    base.paste(face, (0, 0), inner)

    # inner shadow on top edge of the face
    face_inv = Image.new("L", (W, W), 0)
    face_inv.paste(inner)
    face_inv = Image.eval(face_inv, lambda v: 255 - v)
    face_edge = face_inv.filter(ImageFilter.GaussianBlur(px(18)))
    edge_layer = Image.new("RGBA", (W, W), (0, 0, 0, 255))
    edge_layer.putalpha(face_edge.point(lambda v: int(v * 0.5)))
    # clip to face
    edge_layer = Image.composite(edge_layer, Image.new("RGBA", (W, W), (0, 0, 0, 0)), inner)
    base = add(base, edge_layer)

    # ------------------------------------------------------------------ gauge
    def arc_point(cx_, cy_, r_, deg):
        a = math.radians(deg)
        return cx_ + r_ * math.cos(a), cy_ + r_ * math.sin(a)

    start_angle, sweep = 135.0, 270.0
    fraction = 0.36                       # points at ~1.6x
    r_arc = 258

    # track
    track = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    td = ImageDraw.Draw(track)
    td.arc([px(cx - r_arc), px(cy - r_arc), px(cx + r_arc), px(cy + r_arc)],
           start_angle, start_angle + sweep, fill=(120, 150, 148, 70), width=px(18))
    base = add(base, track)

    # ticks
    ticks = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    tk = ImageDraw.Draw(ticks)
    n_ticks = 37
    for i in range(n_ticks):
        ang = start_angle + sweep * i / (n_ticks - 1)
        major = (i % 4 == 0)
        r0 = 292 if major else 300
        r1 = 312
        x0, y0 = arc_point(cx, cy, r0, ang)
        x1, y1 = arc_point(cx, cy, r1, ang)
        col = (230, 250, 247, 150) if major else (200, 225, 222, 80)
        tk.line([px(x0), px(y0), px(x1), px(y1)], fill=col, width=px(3 if major else 2))
    base = add(base, ticks)

    # progress arc + glow
    end_angle = start_angle + sweep * fraction
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.arc([px(cx - r_arc), px(cy - r_arc), px(cx + r_arc), px(cy + r_arc)],
           start_angle, end_angle, fill=(110, 245, 225, 220), width=px(20))
    glow = glow.filter(ImageFilter.GaussianBlur(px(14)))
    base = add(base, glow)

    arc = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc)
    ad.arc([px(cx - r_arc), px(cy - r_arc), px(cx + r_arc), px(cy + r_arc)],
           start_angle, end_angle, fill=(110, 242, 222, 255), width=px(16))
    # highlight on top of arc
    ad.arc([px(cx - r_arc), px(cy - r_arc), px(cx + r_arc), px(cy + r_arc)],
           start_angle, end_angle, fill=(225, 255, 250, 130), width=px(5))
    base = add(base, arc)

    # knob
    r_knob = 176
    knob_shadow = Image.new("L", (W, W), 0)
    ImageDraw.Draw(knob_shadow).ellipse(
        [px(cx - r_knob), px(cy - r_knob + 12), px(cx + r_knob), px(cy + r_knob + 12)], fill=255
    )
    knob_shadow = knob_shadow.filter(ImageFilter.GaussianBlur(px(18)))
    sh_layer = Image.new("RGBA", (W, W), (0, 0, 0, 255))
    sh_layer.putalpha(knob_shadow.point(lambda v: int(v * 0.55)))
    base = add(base, sh_layer)

    knob_mask = circle_mask(cx, cy, r_knob)
    knob = radial_gradient((W, W), (px(cx - 60), px(cy - 70)), px(330), [
        (0.0, (86, 128, 130, 255)),
        (0.35, (44, 74, 78, 255)),
        (0.7, (22, 42, 46, 255)),
        (1.0, (8, 18, 20, 255)),
    ])
    base.paste(knob, (0, 0), knob_mask)

    # rim of knob
    rim = Image.new("L", (W, W), 0)
    ImageDraw.Draw(rim).ellipse(
        [px(cx - r_knob), px(cy - r_knob), px(cx + r_knob), px(cy + r_knob)], outline=255, width=px(3)
    )
    rim = Image.composite(rim, Image.new("L", (W, W), 0), circle_mask(cx, cy, r_knob))
    base = add(base, colorize(rim, (200, 235, 230), 70))

    # gloss crescent on knob
    gloss = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gld = ImageDraw.Draw(gloss)
    gld.ellipse([px(cx - 140), px(cy - 150), px(cx + 60), px(cy - 20)], fill=(255, 255, 255, 34))
    gloss = gloss.filter(ImageFilter.GaussianBlur(px(8)))
    base = add(base, Image.composite(gloss, Image.new("RGBA", (W, W), (0, 0, 0, 0)), circle_mask(cx, cy, r_knob - 6)))

    # pointer
    ang = math.radians(135 + 270 * fraction)
    p0 = (cx + 56 * math.cos(ang), cy + 56 * math.sin(ang))
    p1 = (cx + 150 * math.cos(ang), cy + 150 * math.sin(ang))
    pointer_glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(pointer_glow).line(
        [px(p0[0]), px(p0[1]), px(p1[0]), px(p1[1])], fill=(120, 250, 230, 200), width=px(18)
    )
    pointer_glow = pointer_glow.filter(ImageFilter.GaussianBlur(px(9)))
    base = add(base, Image.composite(pointer_glow, Image.new("RGBA", (W, W), (0, 0, 0, 0)), circle_mask(cx, cy, r_knob - 4)))

    pointer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(pointer).line(
        [px(p0[0]), px(p0[1]), px(p1[0]), px(p1[1])], fill=(232, 255, 250, 255), width=px(10)
    )
    base = add(base, Image.composite(pointer, Image.new("RGBA", (W, W), (0, 0, 0, 0)), circle_mask(cx, cy, r_knob - 4)))

    # hub
    hub_mask = circle_mask(cx, cy, 46)
    hub = radial_gradient((W, W), (px(cx - 14), px(cy - 16)), px(90), [
        (0.0, (230, 244, 241, 255)),
        (0.5, (140, 168, 166, 255)),
        (1.0, (50, 68, 68, 255)),
    ])
    base.paste(hub, (0, 0), hub_mask)
    hub_rim = Image.new("L", (W, W), 0)
    ImageDraw.Draw(hub_rim).ellipse(
        [px(cx - 46), px(cy - 46), px(cx + 46), px(cy + 46)], outline=255, width=px(2)
    )
    base = add(base, colorize(hub_rim, (20, 30, 30), 120))

    # ------------------------------------------------------------------ output
    master = base.resize((1024, 1024), Image.LANCZOS)
    build = os.path.join(ROOT, "build")
    assets = os.path.join(ROOT, "src", "assets")
    os.makedirs(build, exist_ok=True)
    os.makedirs(assets, exist_ok=True)

    master.save(os.path.join(build, "icon_1024.png"))
    master.resize((256, 256), Image.LANCZOS).save(os.path.join(assets, "icon.png"))
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(os.path.join(build, "app.ico"), sizes=sizes)
    print("wrote", os.path.join(build, "app.ico"))


if __name__ == "__main__":
    main()
