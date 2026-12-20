"""
图片压缩工具：发送 AI 前把商品图片压到合理体积，避免请求体过大被上游 413 拒绝。

背景（2026-12-20 实测）：闲鱼商品原图可达 5760x4320，8 张图 base64 后请求体 28.9MB
（含 base64 共约 60MB），被 SenseNova Token Plan / 商汤小浣熊网关 413。
实测长边 1280 + JPEG q80：8 张图 28.9MB -> 1.9MB（base64 2.6MB），体积降 93%。

可用 .env 调整（不配就用默认值）：
  IMAGE_COMPRESS_ENABLED=true    # false = 走原来的原图直传
  IMAGE_COMPRESS_MAX_SIDE=1280   # 压缩后长边最大像素
  IMAGE_COMPRESS_QUALITY=80      # JPEG 质量 1-100
"""
import base64
import io
import os

try:
    from PIL import Image, ImageOps
except Exception:  # Pillow 缺失时降级为原图直传
    Image = None
    ImageOps = None

DEFAULT_MAX_SIDE = 1280
DEFAULT_QUALITY = 80
# 小于这个体积的图不动它（避免「越压越大」）
SKIP_COMPRESS_BYTES = 250 * 1024


def _env_int(name, default):
    try:
        return max(1, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _compress_enabled():
    value = os.getenv("IMAGE_COMPRESS_ENABLED", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def compress_image_to_jpeg_bytes(image_path):
    """把图片压成 JPEG 字节；失败返回 None（调用方回退原图）。"""
    if Image is None or ImageOps is None or not _compress_enabled():
        return None
    max_side = _env_int("IMAGE_COMPRESS_MAX_SIDE", DEFAULT_MAX_SIDE)
    quality = min(100, _env_int("IMAGE_COMPRESS_QUALITY", DEFAULT_QUALITY))
    try:
        with Image.open(image_path) as im:
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass
            if im.mode in ("RGBA", "LA") or (
                im.mode == "P" and "transparency" in im.info
            ):
                rgba = im.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb = background
            else:
                rgb = im.convert("RGB")
            rgb.thumbnail((max_side, max_side), Image.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, "JPEG", quality=quality, optimize=True)
            return buf.getvalue()
    except Exception:
        return None


def encode_image_file(image_path):
    """读图片 -> 压缩 -> base64 字符串；异常一律回退原图直传（返回 None=读不了）。"""
    if not image_path or not os.path.exists(image_path):
        return None
    try:
        with open(image_path, "rb") as f:
            raw = f.read()
    except Exception:
        return None
    if _compress_enabled() and len(raw) > SKIP_COMPRESS_BYTES:
        compressed = compress_image_to_jpeg_bytes(image_path)
        if compressed and len(compressed) < len(raw):
            raw = compressed
    return base64.b64encode(raw).decode("utf-8")
