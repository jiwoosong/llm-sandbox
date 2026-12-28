"""Two synthetic image checks with MTP enabled. Not a quality/speed benchmark."""
import base64
import json
import os
import struct
import sys
import urllib.request
import zlib


def png(rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = (b"\x00" + bytes(rgb) * 128) * 128
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 128, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def main():
    base, model = sys.argv[1:]
    base = base.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if os.environ.get("TOOL_EVAL_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["TOOL_EVAL_API_KEY"]

    def metrics():
        req = urllib.request.Request(base.removesuffix("/v1") + "/metrics", headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            return [line for line in response.read().decode().splitlines()
                    if not line.startswith("#") and "spec_decode" in line]

    before = metrics()
    for color, rgb in [("red", (255, 0, 0)), ("blue", (0, 0, 255))]:
        data = base64.b64encode(png(rgb)).decode()
        body = {"model": model, "temperature": 0, "max_tokens": 128,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": "What is the dominant color in this image? Reply with only the color name."},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + data}}]}]}
        req = urllib.request.Request(base + "/chat/completions",
                                     data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=180) as response:
            result = json.load(response)
        text = result["choices"][0]["message"].get("content") or ""
        print(color, "->", repr(text), flush=True)
        if color not in text.lower() or ({"red", "blue"} - {color}).pop() in text.lower():
            raise RuntimeError("image content check failed")
    print("Vision color checks PASS (not OCR/chart-quality validation).")
    print("MTP metrics BEFORE:", *before, sep="\n")
    print("MTP metrics AFTER:", *metrics(), sep="\n")
    print("Verify draft/accepted-token counter increases; a flag alone is not proof of MTP.")


if __name__ == "__main__":
    main()
