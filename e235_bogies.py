"""Bogie selection shared by both E235 generator front ends."""
import json
from pathlib import Path

BOGIES = ("new", "old")
DEFAULT_BOGIE = "new"
PACK_VERSION = "1.9"


def choose_bogie(prompt, retry):
    choices = {"": DEFAULT_BOGIE, "1": "new", "2": "old", "new": "new", "old": "old"}
    while True:
        choice = input(prompt).strip().lower()
        if choice in choices:
            return choices[choice]
        print(retry)


def default_train_id(livery, count, preset_id, bogie):
    # Preserve existing IDs for the default model, but let both variants coexist.
    suffix = "_oldbogie" if bogie == "old" else ""
    return f"e235_{livery}_{count}car_{preset_id or 'custom'}{suffix}"


def apply_bogie(model, bogie):
    """Replace the single shared bogie group after car models have been merged."""
    if bogie not in BOGIES:
        raise ValueError(f"Unknown bogie {bogie!r}; choose new or old")
    if bogie == "new":
        return model

    path = Path(__file__).resolve().parent / "cars" / "bogies" / "old.json"
    legacy = json.loads(path.read_bytes())
    # Both versions use a flat group named bogie_standard. Its name, not its
    # cuboid UUIDs, is referenced by every model_properties.json placement.
    index, = [i for i, g in enumerate(model["outliner"]) if g["name"] == "bogie_standard"]
    removed = set(model["outliner"][index]["children"])
    group, = legacy["outliner"]
    cubes = legacy["elements"]
    ids = {e["uuid"] for e in cubes}
    if (group["name"] != "bogie_standard" or not ids or len(ids) != len(cubes)
            or len(group["children"]) != len(ids) or set(group["children"]) != ids):
        raise ValueError(f"Invalid bogie model: {path}")
    remaining = [e for e in model["elements"] if e["uuid"] not in removed]
    if ids.intersection(e["uuid"] for e in remaining):
        raise ValueError("Bogie UUID conflicts with a car body element")
    model["outliner"][index] = group
    model["elements"] = remaining + cubes
    return model
