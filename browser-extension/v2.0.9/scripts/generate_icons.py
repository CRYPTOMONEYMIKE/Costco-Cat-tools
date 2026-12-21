#!/usr/bin/env python3
"""
Generate crisp 16x16, 48x48, and 128x128 Costco Cat Safety Shield PNG icons
using Pillow with 4x supersampling for clean anti-aliased edges.
"""
import os
from PIL import Image, ImageDraw

OUT_DIR = "/workspace/costco_cat_tools/browser_extension/icons"


def draw_icon(size: int) -> Image.Image:
    # Supersample at 512x512 then downscale with LANCZOS
    S = 512
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Outer shield silhouette (Costco Navy/Blue gradient-inspired solid with bright red border)
    shield_outer = [
        (S * 0.50, S * 0.05),
        (S * 0.89, S * 0.19),
        (S * 0.86, S * 0.56),
        (S * 0.72, S * 0.79),
        (S * 0.50, S * 0.95),
        (S * 0.28, S * 0.79),
        (S * 0.14, S * 0.56),
        (S * 0.11, S * 0.19),
    ]
    d.polygon(shield_outer, fill=(227, 24, 55, 255))  # Costco Red #E31837

    shield_inner = [
        (S * 0.50, S * 0.105),
        (S * 0.835, S * 0.23),
        (S * 0.81, S * 0.55),
        (S * 0.685, S * 0.755),
        (S * 0.50, S * 0.895),
        (S * 0.315, S * 0.755),
        (S * 0.19, S * 0.55),
        (S * 0.165, S * 0.23),
    ]
    d.polygon(shield_inner, fill=(13, 35, 72, 255))  # Deep Costco Navy #0D2348

    # Subtle blue top highlight half inside shield
    shield_highlight = [
        (S * 0.50, S * 0.105),
        (S * 0.835, S * 0.23),
        (S * 0.81, S * 0.50),
        (S * 0.50, S * 0.50),
    ]
    d.polygon(shield_highlight, fill=(0, 93, 170, 120))  # Costco Blue #005DAA

    # Cat head silhouette (warm white/cream with crisp gold outline)
    cx, cy = S * 0.50, S * 0.52
    # Left ear
    left_ear = [
        (S * 0.30, S * 0.44),
        (S * 0.28, S * 0.24),
        (S * 0.44, S * 0.35),
    ]
    # Right ear
    right_ear = [
        (S * 0.70, S * 0.44),
        (S * 0.72, S * 0.24),
        (S * 0.56, S * 0.35),
    ]
    d.polygon(left_ear, fill=(255, 248, 235, 255))
    d.polygon(right_ear, fill=(255, 248, 235, 255))

    # Inner ear pink/red accent
    d.polygon([
        (S * 0.325, S * 0.41),
        (S * 0.315, S * 0.295),
        (S * 0.405, S * 0.365),
    ], fill=(227, 24, 55, 220))
    d.polygon([
        (S * 0.675, S * 0.41),
        (S * 0.685, S * 0.295),
        (S * 0.595, S * 0.365),
    ], fill=(227, 24, 55, 220))

    # Head oval
    d.ellipse([S * 0.28, S * 0.33, S * 0.72, S * 0.72], fill=(255, 248, 235, 255))

    # Eyes (emerald green safety eyes)
    d.ellipse([S * 0.365, S * 0.465, S * 0.445, S * 0.545], fill=(16, 185, 129, 255))
    d.ellipse([S * 0.555, S * 0.465, S * 0.635, S * 0.545], fill=(16, 185, 129, 255))
    # Pupils
    d.ellipse([S * 0.39, S * 0.48, S * 0.425, S * 0.53], fill=(13, 35, 72, 255))
    d.ellipse([S * 0.575, S * 0.48, S * 0.61, S * 0.53], fill=(13, 35, 72, 255))
    # Eye highlights
    d.ellipse([S * 0.405, S * 0.485, S * 0.422, S * 0.502], fill=(255, 255, 255, 255))
    d.ellipse([S * 0.59, S * 0.485, S * 0.607, S * 0.502], fill=(255, 255, 255, 255))

    # Nose
    d.polygon([
        (S * 0.47, S * 0.565),
        (S * 0.53, S * 0.565),
        (S * 0.50, S * 0.60),
    ], fill=(227, 24, 55, 255))

    # Whiskers
    w_col = (13, 35, 72, 200)
    d.line([(S * 0.24, S * 0.55), (S * 0.36, S * 0.57)], fill=w_col, width=7)
    d.line([(S * 0.24, S * 0.61), (S * 0.36, S * 0.60)], fill=w_col, width=7)
    d.line([(S * 0.76, S * 0.55), (S * 0.64, S * 0.57)], fill=w_col, width=7)
    d.line([(S * 0.76, S * 0.61), (S * 0.64, S * 0.60)], fill=w_col, width=7)

    # Green verification checkmark badge at bottom of shield
    d.ellipse([S * 0.58, S * 0.64, S * 0.84, S * 0.90], fill=(16, 185, 129, 255), outline=(255, 255, 255, 255), width=12)
    d.line([(S * 0.645, S * 0.77), (S * 0.695, S * 0.82), (S * 0.785, S * 0.71)], fill=(255, 255, 255, 255), width=18, joint="curve")

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for sz in (16, 48, 128):
        out = os.path.join(OUT_DIR, f"icon{sz}.png")
        draw_icon(sz).save(out, "PNG", optimize=True)
        print(f"Generated {out} ({os.path.getsize(out):,} bytes)")


if __name__ == "__main__":
    main()
