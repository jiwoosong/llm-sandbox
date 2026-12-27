"""Download a pinned snapshot without executing model code, then verify its Python entry points."""
import hashlib
from pathlib import Path
import sys


# RadixArk/Qwen4-35B-A3B-NVFP4 b5e5f103d0413640b83981af5b9cb932fd0e6d53.
# Cover the processor/tokenizer dispatch tables as well as every shipped Python file.
CHECKSUMS = {
    "config.json": "a8ef46632c62dbc4a69372d806da844df0a7add1da899a8c9d4b973666f684e7",
    "preprocessor_config.json": "87f21cf5bc2c54d3932ae6f9c1a7a7bae4fa08f622a78b92242ff291f1aaad3b",
    "processor_config.json": "7d9a7834fe6f1b1510142f99002d51cef1654761976925642f08997b4dc276af",
    "tokenizer_config.json": "905ca410d792e6ac350c8b3047f49ea51ab5e9a2e83f054226a68cf458112d15",
    "video_preprocessor_config.json": "c84e9c5e79d3d05b7cdd19362a03d9b41cc1cc1af4c41b7ddabe399c1628a85a",
    "encoding_qwen4.py": "65b904c1196040fce39387469b9c94a80d005a031eef441fdcdc282f2ee50ad7",
    "processing_qwen4.py": "8dc71255f89c3011b1b5ff58fc273b924c758a7cc08b80655a319d41b582bef8",
    "tokenization_qwen4.py": "ce4252e2cbc736892abbb28b20270c3aa72246c42699367d926de1128e6eaa18",
    "qwen4_detector.py": "c2d6667ed07497bda43030ad7e5b971d5248dd36a1e95f85fa2d80c8f42c3e05",
    "test_compat_tool_order.py": "6c02c514b97a609ed7274b633ec3bd6cf05460b8c5cad89e68c29768af879426",
    "test_tokenization_qwen4.py": "c9d7e9943b01edd2540d3bf4fe5e0bab5a19913845ee8bee9ead916b2a9adb44",
}


def verify(root):
    for name, digest in CHECKSUMS.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Qwen4 snapshot checksum mismatch: {name}")
    files = ["model.safetensors.index.json", "tiktoken.model", "tokenizer-compat/tokenizer.json"]
    for name in files + [f"model-{i:05d}-of-00011.safetensors" for i in range(1, 12)]:
        if not (root / name).is_file():
            raise SystemExit(f"Incomplete Qwen4 snapshot: missing {name}")


if __name__ == "__main__":
    from huggingface_hub import snapshot_download

    verify(Path(snapshot_download(sys.argv[1], revision=sys.argv[2], cache_dir="/hf/hub", max_workers=4)))
