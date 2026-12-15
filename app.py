import zipfile
from io import BytesIO
from pathlib import Path
import streamlit as st
from PIL import Image, ImageOps

MAX_BYTES = 100 * 1024
MIN_QUALITY = 68

st.set_page_config(page_title="Görsel Küçültücü", page_icon="🖼️", layout="centered")

st.title("🖼️ Görsel Küçültücü & Kare Düzenleyici")
st.write("Görsellerinizi sürükleyip bırakın; otomatik olarak **kare (1:1)** formatına getirilsin ve **100 KB** sınırının altına düşürülsün.")

with st.expander("⚙️ Ayarlar (İsteğe Bağlı)", expanded=False):
    col1, col2 = st.columns(2)
    with col1:
        square_mode = st.radio(
            "Kare yapma yöntemi:",
            options=["pad", "crop"],
            format_func=lambda x: "Beyaz arka planla tamamla (Kesmeden)" if x == "pad" else "Ortadan kırp (Center Crop)",
            index=0,
        )
    with col2:
        max_kb = st.number_input("Maksimum dosya boyutu (KB):", min_value=20, max_value=1000, value=100, step=10)

max_bytes_limit = int(max_kb * 1024)


def make_square(img: Image.Image, mode: str = "pad") -> Image.Image:
    w, h = img.size
    if w == h:
        return img

    if mode == "pad":
        side = max(w, h)
        bg_color = (255, 255, 255, 0) if "A" in img.mode else (255, 255, 255)
        canvas = Image.new(img.mode, (side, side), bg_color)
        canvas.paste(img, ((side - w) // 2, (side - h) // 2))
        return canvas

    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    return img.crop((left, top, left + side, top + side))


def encode_image(img: Image.Image, ext: str, quality: int) -> bytes:
    buf = BytesIO()
    if ext in {".jpg", ".jpeg"}:
        img.save(
            buf,
            format="JPEG",
            quality=quality,
            optimize=True,
            progressive=True,
            subsampling=0 if quality >= 80 else 1,
        )
    elif ext == ".webp":
        img.save(buf, format="WEBP", quality=quality, method=6)
    else:
        img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def process_image(img: Image.Image, ext: str, max_bytes: int, mode: str) -> tuple[bytes, tuple[int, int]]:
    img = ImageOps.exif_transpose(img)

    if ext in {".jpg", ".jpeg"} and img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        bg.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
        img = bg
    elif ext in {".jpg", ".jpeg"} and img.mode != "RGB":
        img = img.convert("RGB")

    current = make_square(img, mode)

    while True:
        if ext in {".jpg", ".jpeg", ".webp"}:
            low, high = MIN_QUALITY, 95
            best_data = None

            while low <= high:
                mid = (low + high) // 2
                data = encode_image(current, ext, mid)
                if len(data) <= max_bytes:
                    best_data = data
                    low = mid + 1
                else:
                    high = mid - 1

            if best_data is not None:
                return best_data, current.size
        else:
            data = encode_image(current, ext, 95)
            if len(data) <= max_bytes:
                return data, current.size

        new_side = int(current.width * 0.90)
        if new_side < 100:
            return encode_image(current, ext, MIN_QUALITY), current.size

        current = current.resize((new_side, new_side), Image.Resampling.LANCZOS)


uploaded_files = st.file_uploader(
    "Görselleri seçin veya buraya sürükleyin",
    type=["jpg", "jpeg", "png", "webp"],
    accept_multiple_files=True,
)

if uploaded_files:
    if st.button("Görselleri İşle", type="primary", use_container_width=True):
        zip_buffer = BytesIO()
        results = []

        with st.spinner("Görseller işleniyor..."):
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for uploaded in uploaded_files:
                    ext = Path(uploaded.name).suffix.lower()
                    with Image.open(uploaded) as img:
                        out_bytes, (w, h) = process_image(img, ext, max_bytes_limit, square_mode)
                    zf.writestr(uploaded.name, out_bytes)
                    results.append((uploaded.name, len(out_bytes) / 1024, w, h, out_bytes))

        st.success(f"{len(results)} görsel başarıyla hazırlandı!")

        st.download_button(
            label="📦 Tümünü ZIP Olarak İndir",
            data=zip_buffer.getvalue(),
            file_name="kucultulmus_gorseller.zip",
            mime="application/zip",
            use_container_width=True,
        )

        st.divider()
        for name, kb, w, h, data in results:
            c1, c2, c3 = st.columns([1, 3, 1.5])
            with c1:
                st.image(data, width=64)
            with c2:
                st.markdown(f"**{name}**\n\n`{kb:.1f} KB` • `{w}x{h} px`")
            with c3:
                st.download_button(
                    label="İndir",
                    data=data,
                    file_name=name,
                    key=f"dl_{name}",
                )
