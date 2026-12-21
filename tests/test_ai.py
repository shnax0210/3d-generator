from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from three_d_generator.integrations.ai import default_ai


def test_ask_returns_json_object() -> None:
    with TemporaryDirectory() as folder:
        image = Path(folder) / "red.png"
        Image.new("RGB", (64, 64), "red").save(image)
        answer = default_ai().ask('Answer only with the JSON object {"color": "<main color of the attached image>"}.', [image])
    assert isinstance(answer.get("color"), str), answer


for test in [
    test_ask_returns_json_object,
]:
    test()
    print(f"{test.__name__}: ok")
