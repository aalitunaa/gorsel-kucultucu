import zipfile
from io import BytesIO
from pathlib import Path
import streamlit as st
from PIL import Image, ImageOps

MIN_QUALITY = 68

st.set_page_config(page_title="Image Resizer & Formatter", page_icon="🖼️", layout="centered")

st.title("🖼️ Image Resizer & Formatter")
st.write("Drag and drop your images below; they will automatically be formatted to your chosen aspect ratio and compressed under **100 KB**.")

# Output format selection directly visible on the main page
output_format = st.radio(
    "Select output format:",
    options=["square", "16:9"],
    format_func=lambda x: "Square (1:1)" if x == "square" else "Landscape (16:9)",
    horizontal=True,
)

with st.expander("⚙️ Settings (Optional)", expanded=False):
    col1, col2 = st.columns(2)
    with col1:
        fit_mode = st.radio(
            "Fit method:",
            options=["pad", "crop"],
            format_func=lambda x: "Fit with white background (No cropping)" if x == "pad" else "Center Crop",
            index=0,
        )
    with col2:
        max_kb = st.number_input("Maximum file size (KB):", min_value=20, max_value=1000, value=100, step=10)
    add_suffix = st.checkbox(
        "Append format & method suffix to filenames (e.g., _square1x1_fitwhitebg)",
        value=True,
    )

max_bytes_limit = int(max_kb * 1024)


def build_output_name(original_name: str, fmt: str, mode: str, use_suffix: bool) -> str:
    if not use_suffix:
        return original_name
    p = Path(original_name)
    fmt_tag = "square1x1" if fmt == "square" else "landscape16x9"
    mode_tag = "fitwhitebg" if mode == "pad" else "centercrop"
    return f"{p.stem}_{fmt_tag}_{mode_tag}{p.suffix}"


def fit_to_aspect(img: Image.Image, target_w: int, target_h: int, mode: str = "pad") -> Image.Image:
    w, h = img.size
    target_ratio = target_w / target_h
    current_ratio = w / h

    if mode == "pad":
        if abs(current_ratio - target_ratio) < 0.001:
            return img
        if current_ratio > target_ratio:
            new_w = w
            new_h = int(round(w / target_ratio))
        else:
            new_h = h
            new_w = int(round(h * target_ratio))

        bg_color = (255, 255, 255, 0) if "A" in img.mode else (255, 255, 255)
        canvas = Image.new(img.mode, (new_w, new_h), bg_color)
        canvas.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
        return canvas

    # Center crop to target aspect ratio
    if abs(current_ratio - target_ratio) < 0.001:
        return img
    if current_ratio > target_ratio:
        new_w = int(round(h * target_ratio))
        left = (w - new_w) // 2
        return img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(round(w / target_ratio))
        top = (h - new_h) // 2
        return img.crop((0, top, w, top + new_h))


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


def process_image(img: Image.Image, ext: str, max_bytes: int, mode: str, fmt: str) -> tuple[bytes, tuple[int, int]]:
    img = ImageOps.exif_transpose(img)

    if ext in {".jpg", ".jpeg"} and img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        bg.paste(img, mask=img.split()[-1] if "A" in img.mode else None)
        img = bg
    elif ext in {".jpg", ".jpeg"} and img.mode != "RGB":
        img = img.convert("RGB")

    if fmt == "16:9":
        current = fit_to_aspect(img, 16, 9, mode)
    else:
        current = fit_to_aspect(img, 1, 1, mode)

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

        new_w = int(current.width * 0.90)
        new_h = int(current.height * 0.90)
        if new_w < 100 or new_h < 100:
            return encode_image(current, ext, MIN_QUALITY), current.size

        current = current.resize((new_w, new_h), Image.Resampling.LANCZOS)


uploaded_files = st.file_uploader(
    "Select images or drag and drop them here",
    type=["jpg", "jpeg", "png", "webp"],
    accept_multiple_files=True,
)

if uploaded_files:
    if st.button("Process Images", type="primary", use_container_width=True):
        zip_buffer = BytesIO()
        results = []

        with st.spinner("Processing images..."):
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for uploaded in uploaded_files:
                    ext = Path(uploaded.name).suffix.lower()
                    out_name = build_output_name(uploaded.name, output_format, fit_mode, add_suffix)
                    with Image.open(uploaded) as img:
                        out_bytes, (w, h) = process_image(img, ext, max_bytes_limit, fit_mode, output_format)
                    zf.writestr(out_name, out_bytes)
                    results.append((out_name, len(out_bytes) / 1024, w, h, out_bytes))

        st.success(f"{len(results)} image(s) successfully processed!")

        st.download_button(
            label="📦 Download All as ZIP",
            data=zip_buffer.getvalue(),
            file_name="resized_images.zip",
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
                    label="Download",
                    data=data,
                    file_name=name,
                    key=f"dl_{name}",
                )
