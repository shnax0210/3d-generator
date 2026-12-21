from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest import TestCase

from three_d_generator.pipeline.steps.generate_models import generate_models
from three_d_generator.pipeline.steps.review_models import review_models
from three_d_generator.product.store import load_product, save_product

STEPS = "three_d_generator.pipeline.steps"
PART = {"id": "deer", "kind": "figure", "name": "Deer", "status": "UNSET", "description": "A deer"}
DETAILED = {"modelVersion": "v3.1-20260211", "geometryQuality": "detailed", "faceLimit": 1200000}

with TemporaryDirectory() as folder, patch(f"{STEPS}.generate_models.connect") as connect, patch(f"{STEPS}.generate_models.__save_glb") as export:
    root = Path(folder)
    tripo = connect.return_value.__enter__.return_value
    tripo.upload_image.return_value = "key"
    tripo.find_task.return_value = None
    tripo.submit.return_value = "task"
    tripo.wait.return_value = {"model_ids": ["id"], "export_id": "export"}
    export.side_effect = lambda url, path: path.touch()

    for invalid in [PART, PART | {"model": {"settings": {"modelSource": "text"}}}]:
        save_product(root, {"parts": [invalid]})
        with TestCase().assertRaisesRegex(ValueError, "reference image"):
            generate_models(root, None, False)
    tripo.submit.assert_not_called()
    image = PART | {"reference": {"file": "reference.png"}}
    save_product(root, {"parts": [image]})
    generate_models(root, None, False)
    tool, args = tripo.submit.call_args_list[0].args
    assert tool == "tripo_image_to_model" and args["image_key"] == "key" and "prompt_text" not in args
    assert args["model_version"] == "v3.5-20261108" and args["geometry_quality"] == "standard" and args["face_limit"] == 200000

    save_product(root, {"parts": [image | DETAILED]})
    generate_models(root, ["deer"], True)
    tool, args = tripo.submit.call_args_list[2].args
    assert tool == "tripo_image_to_model" and args["image_key"] == "key" and tripo.upload_image.call_count == 2
    assert args["model_version"] == DETAILED["modelVersion"] and args["geometry_quality"] == "detailed" and args["face_limit"] == 1200000

    product = load_product(root)
    part = product["parts"][0]
    part.update(modelVersion="v3.5-20261108", check={"passed": True}, renders=["front.png"])
    model = part["model"]
    model.pop("raw")
    model.pop("taskId")
    save_product(root, product)
    tripo.find_task.return_value = "existing"
    generate_models(root, None, False)
    tripo.find_task.assert_called_with("tripo_image_to_model", model["idempotencyKey"])
    assert tripo.submit.call_count == 4
    with patch(f"{STEPS}.review_models.default_ai") as ai:
        ai.return_value.ask.return_value = {"verdict": "APPROVED", "notes": "OK"}
        review_models(root, None, False)
        assert ai.return_value.ask.call_args.args[1] == [root / "parts/deer/reference.png", root / "parts/deer/front.png"]

print("test_models: OK")
