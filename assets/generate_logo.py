# assets/generate_logo.py
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

def draw_puffy_n(canvas: Image.Image, scale: int):
    size = canvas.size[0]
    
    # Titik koordinat huruf "N" yang proporsional & menggemaskan
    x_left = 178 * scale
    x_right = 334 * scale
    y_top = 165 * scale
    y_bottom = 347 * scale
    stroke_w = 64 * scale  # Sangat tebal agar menggembung seperti marshmallow

    def create_n_mask(offset_x=0, offset_y=0, width_adj=0):
        m = Image.new("L", (size, size), 0)
        d = ImageDraw.Draw(m)
        w = max(4, stroke_w + width_adj)
        r = w // 2
        pts = [
            (x_left + offset_x, y_bottom + offset_y),
            (x_left + offset_x, y_top + offset_y),
            (x_right + offset_x, y_bottom + offset_y),
            (x_right + offset_x, y_top + offset_y),
        ]
        # Gambar 3 segmen garis tebal & bulatkan setiap titik sudutnya
        for i in range(len(pts) - 1):
            d.line([pts[i], pts[i + 1]], fill=255, width=w)
        for px, py in pts:
            d.ellipse((px - r, py - r, px + r, py + r), fill=255)
        return m

    # 1. Bayangan lembut (drop shadow) di bawah huruf N agar terasa timbul/3D
    shadow_mask = create_n_mask(offset_x=4 * scale, offset_y=10 * scale, width_adj=4 * scale)
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(radius=10 * scale))
    shadow_layer = Image.new("RGBA", (size, size), (136, 19, 55, 95))
    canvas.paste(shadow_layer, (0, 0), shadow_mask)

    # 2. Badan utama huruf "N" marshmallow (putih krem sangat lembut)
    base_mask = create_n_mask()
    base_layer = Image.new("RGBA", (size, size), (255, 252, 253, 255))
    canvas.paste(base_layer, (0, 0), base_mask)

    # 3. Bayangan dalam (inner shading) di sisi bawah-kanan huruf agar terlihat menggembung
    inner_shadow_mask = create_n_mask(offset_x=-5 * scale, offset_y=-6 * scale)
    # Ambil selisih antara bentuk utama dan bentuk yang digeser ke kiri-atas
    from PIL import ImageChops
    rim_shadow = ImageChops.subtract(base_mask, inner_shadow_mask)
    rim_shadow = rim_shadow.filter(ImageFilter.GaussianBlur(radius=5 * scale))
    rim_shadow = ImageChops.multiply(rim_shadow, base_mask)
    pink_tint = Image.new("RGBA", (size, size), (244, 114, 152, 110))
    canvas.paste(pink_tint, (0, 0), rim_shadow)

    # 4. Kilau cahaya (marshmallow glossy highlight) di sisi kiri-atas huruf
    highlight_mask = create_n_mask(offset_x=7 * scale, offset_y=8 * scale, width_adj=-26 * scale)
    highlight_mask = highlight_mask.filter(ImageFilter.GaussianBlur(radius=6 * scale))
    highlight_mask = ImageChops.multiply(highlight_mask, base_mask)
    white_glow = Image.new("RGBA", (size, size), (255, 255, 255, 210))
    canvas.paste(white_glow, (0, 0), highlight_mask)

def generate_logo():
    assets_dir = Path(__file__).resolve().parent
    assets_dir.mkdir(parents=True, exist_ok=True)
    png_path = assets_dir / "logo_nutriscale.png"
    ico_path = assets_dir / "icon_nutriscale.ico"

    scale = 4
    size = 512 * scale
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Gradasi lingkaran Rose Pink lembut (#FB7185 -> #E11D48)
    grad = Image.new("RGBA", (size, size))
    grad_draw = ImageDraw.Draw(grad)
    c_top = (251, 113, 133)   # Soft Rose Pink
    c_bottom = (225, 29, 72)  # Vibrant Rose
    for y in range(size):
        ratio = y / size
        r = int(c_top[0] * (1 - ratio) + c_bottom[0] * ratio)
        g = int(c_top[1] * (1 - ratio) + c_bottom[1] * ratio)
        b = int(c_top[2] * (1 - ratio) + c_bottom[2] * ratio)
        grad_draw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    # Masking lingkaran penuh
    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    pad = 16 * scale
    mask_draw.ellipse((pad, pad, size - pad, size - pad), fill=255)
    img.paste(grad, (0, 0), mask)

    # Cincin tipis elegan di bagian dalam lingkaran
    ring_pad = 42 * scale
    draw.ellipse(
        (ring_pad, ring_pad, size - ring_pad, size - ring_pad),
        outline=(255, 255, 255, 115),
        width=9 * scale,
    )

    # Gambar huruf "N" marshmallow di tengah
    draw_puffy_n(img, scale)

    # Simpan resolusi akhir 512x512 & ICO Windows
    final_img = img.resize((512, 512), Image.Resampling.LANCZOS)
    final_img.save(png_path, format="PNG")
    final_img.save(ico_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
    return png_path, ico_path

if __name__ == "__main__":
    p, i = generate_logo()
    print(f"Logo N Marshmallow berhasil dibuat: {p} & {i}")
