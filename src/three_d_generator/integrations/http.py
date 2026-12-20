from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

__HTTP_TIMEOUT_SECONDS = 300


def download(url: str, file: Path) -> None:
    response = httpx.get(url, timeout=__HTTP_TIMEOUT_SECONDS, follow_redirects=True).raise_for_status()
    file.parent.mkdir(parents=True, exist_ok=True)
    if file.suffix != ".png":
        file.write_bytes(response.content)
        return
    # Tripo delivers JPEG images; the contract names them .png.
    Image.open(BytesIO(response.content)).save(file)
