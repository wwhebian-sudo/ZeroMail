"""Generate a premium 128x128 icon for ZeroMail (4x supersampled anti-aliased paper plane)."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 512  # 4x supersample for crisp anti-aliasing
OUT = 128

# 1. Smooth diagonal gradient background: Emerald/Cyan -> Deep Sapphire -> Indigo Violet
yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / (S - 1)
t = np.clip(0.55 * xx + 0.55 * yy - 0.05, 0.0, 1.0)

# Color stops: (14, 165, 233) -> (37, 99, 235) -> (124, 58, 237)
c0 = np.array([16.0, 185.0, 175.0])   # Teal-emerald glow (top-left)
c1 = np.array([29.0, 78.0, 216.0])    # Deep royal blue (mid)
c2 = np.array([109.0, 40.0, 217.0])   # Rich violet (bottom-right)

rgb = np.zeros((S, S, 3), dtype=np.float32)
m1 = t < 0.5
t1 = (t[m1] * 2.0)[:, None]
t2 = ((t[~m1] - 0.5) * 2.0)[:, None]
rgb[m1] = c0 * (1.0 - t1) + c1 * t1
rgb[~m1] = c1 * (1.0 - t2) + c2 * t2

# Soft warm specular orb in top-left corner for depth
dist = np.sqrt((xx - 0.22) ** 2 + (yy - 0.18) ** 2)
glow = np.clip(1.0 - dist / 0.55, 0.0, 1.0) ** 2.2
rgb += glow[:, :, None] * np.array([80.0, 110.0, 95.0])
rgb = np.clip(rgb, 0, 255).astype(np.uint8)

bg = Image.fromarray(rgb, mode="RGB").convert("RGBA")

# 2. Squircle rounded mask with subtle inner border
pad = 22
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([pad, pad, S - pad, S - pad], radius=112, fill=255)
canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
canvas.paste(bg, (0, 0), mask)

# Subtle glass inner highlight ring
ring = Image.new("RGBA", (S, S), (0, 0, 0, 0))
rd = ImageDraw.Draw(ring)
rd.rounded_rectangle(
    [pad + 4, pad + 4, S - pad - 4, S - pad - 4],
    radius=108,
    outline=(255, 255, 255, 68),
    width=6,
)
canvas = Image.alpha_composite(canvas, ring)

# 3. Soft sweeping light trails behind the paper plane
trails = Image.new("RGBA", (S, S), (0, 0, 0, 0))
td = ImageDraw.Draw(trails)
td.line([(92, 392), (176, 330)], fill=(167, 243, 208, 150), width=14)
td.line([(134, 412), (218, 356)], fill=(196, 181, 253, 120), width=10)
trails = trails.filter(ImageFilter.GaussianBlur(radius=3))
canvas = Image.alpha_composite(canvas, trails)

# 4. Drop shadow for 3D floating paper plane
plane_tip = (398, 116)
plane_top_tail = (104, 246)
plane_mid_crease = (242, 294)
plane_bottom_wing = (318, 404)
plane_fold_inner = (224, 344)

shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
off_x, off_y = 6, 22
sh_pts = [
    (plane_tip[0] + off_x, plane_tip[1] + off_y),
    (plane_top_tail[0] + off_x, plane_top_tail[1] + off_y),
    (plane_fold_inner[0] + off_x, plane_fold_inner[1] + off_y),
    (plane_bottom_wing[0] + off_x, plane_bottom_wing[1] + off_y),
]
sd.polygon(sh_pts, fill=(10, 14, 35, 115))
shadow = shadow.filter(ImageFilter.GaussianBlur(radius=14))
canvas = Image.alpha_composite(canvas, shadow)

# 5. Crisp 3-facet 3D origami paper plane (no envelope, no red dot!)
d = ImageDraw.Draw(canvas)

# Left / upper bright facet
d.polygon([plane_tip, plane_top_tail, plane_mid_crease], fill=(248, 251, 255, 255))

# Right / lower slightly cooler facet
d.polygon([plane_tip, plane_mid_crease, plane_bottom_wing], fill=(210, 232, 255, 255))

# Deep inner crease fold (gives strong 3D depth)
d.polygon([plane_tip, plane_mid_crease, plane_fold_inner], fill=(125, 180, 248, 255))

# Lower tiny under-wing shadow triangle
d.polygon([plane_fold_inner, (268, 336), plane_mid_crease], fill=(82, 134, 224, 255))

# Subtle crisp rim highlight on top leading edge
d.line([plane_top_tail, plane_tip], fill=(255, 255, 255, 255), width=4)

# 6. Warm golden 4-point sparkle star in upper-left sky (signature ZeroMail touch)
star = Image.new("RGBA", (S, S), (0, 0, 0, 0))
st = ImageDraw.Draw(star)
cx, cy, r_out, r_in = 148, 136, 26, 8
pts = [
    (cx, cy - r_out), (cx + r_in, cy - r_in),
    (cx + r_out, cy), (cx + r_in, cy + r_in),
    (cx, cy + r_out), (cx - r_in, cy + r_in),
    (cx - r_out, cy), (cx - r_in, cy - r_in),
]
st.polygon(pts, fill=(254, 240, 138, 245))
# Secondary tiny dot
st.ellipse([192, 102, 206, 116], fill=(167, 243, 208, 220))
canvas = Image.alpha_composite(canvas, star)

# 7. Downsample to crisp 128x128 PNG
final = canvas.resize((OUT, OUT), Image.Resampling.LANCZOS)
final.save("icon.png", optimize=True)
print("icon.png generated (128x128)")
