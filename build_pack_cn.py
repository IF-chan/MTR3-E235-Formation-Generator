#!/usr/bin/env python3
from __future__ import annotations
import argparse
import copy
import json
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from e235_bogies import BOGIES, DEFAULT_BOGIE, PACK_VERSION, apply_bogie, choose_bogie, default_train_id

ROOT = Path(__file__).resolve().parent
CARS = ROOT / "cars"
ASSETS = ROOT / "assets"
DEFAULT_OUTPUT_DIR = ROOT / "output"
PRESETS_FILE = ROOT / "presets.json"

LIVERIES = {
    "yamanote": {
        "texture": ASSETS / "textures" / "yamanote.png",
        "name": "JR East E235-0 - Yamanote Line",
        "color": "4DFF00",
        "series": "E235-0",
    },
    "chuo": {
        "texture": ASSETS / "textures" / "chuo_sobu.png",
        "name": "JR East E235-0 - Chuo-Sobu Line",
        "color": "FDD835",
        "series": "E235-0",
    },
    "yokosuka": {
        "texture": ASSETS / "textures" / "yokosuka.png",
        "name": "JR East E235-1000 - Yokosuka Line",
        "color": "003FFF",
        "series": "E235-1000",
    },
}

ALIASES = {
    "1": "yamanote", "y": "yamanote", "yamanote": "yamanote", "山手": "yamanote", "山手线": "yamanote", "山手線": "yamanote",
    "2": "chuo", "c": "chuo", "chuo": "chuo", "sobu": "chuo", "chuo-sobu": "chuo", "中央总武": "chuo", "中央総武": "chuo",
    "3": "yokosuka", "k": "yokosuka", "yokosuka": "yokosuka", "横须贺": "yokosuka", "横須賀": "yokosuka",
}

@dataclass(frozen=True)
class CarSpec:
    token: str
    role: str
    pantograph: str = "none"  # none/front/rear/both
    label: str = ""

# F = toward TCF side (model -Z); R = toward TCB side (model +Z).
TOKEN_SPECS = {
    "TCF": CarSpec("TCF", "tc_front", "none", "原版短窗前头车"),
    "TCFN": CarSpec("TCFN", "tc_front_normal", "none", "正常长窗前头车（车头外移）"),
    "T": CarSpec("T", "t", "none", "拖车/普通中间车"),
    "M": CarSpec("M", "t", "none", "无受电弓电动车（视觉同T）"),
    "MP1F": CarSpec("MP1F", "mp", "front", "单受电弓，靠TCF端"),
    "MP1R": CarSpec("MP1R", "mp", "rear", "单受电弓，靠TCB端"),
    "MP2": CarSpec("MP2", "mp", "both", "双受电弓电动车"),
    "TCBN": CarSpec("TCBN", "tc_back_normal", "none", "正常长窗后头车（车头外移）"),
    "TCB": CarSpec("TCB", "tc_back", "none", "原版短窗后头车"),
}
TOKEN_ALIASES = {
    "MP": "MP2", "M'": "MP2", "M’": "MP2", "M′": "MP2",
    "P": "MP2", "P2": "MP2",
    "MP1": "MP1F",  # convenience, documented as defaulting to TCF side
    "PF": "MP1F", "PR": "MP1R",
    "TCF-N": "TCFN", "TCF_NORMAL": "TCFN", "TCFNORMAL": "TCFN",
    "TCB-N": "TCBN", "TCB_NORMAL": "TCBN", "TCBNORMAL": "TCBN",
}
VALID_TOKENS = list(TOKEN_SPECS)


def load_presets() -> dict:
    if not PRESETS_FILE.exists():
        return {}
    data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    return data.get("presets", data)


def sanitize_id(value: str) -> str:
    value = value.strip().lower().replace(" ", "_")
    value = re.sub(r"[^a-z0-9_.-]", "_", value)
    value = re.sub(r"_+", "_", value).strip("_.-")
    if not value:
        raise ValueError("Resource-pack/train ID cannot be empty")
    return value


def normalize_token(token: str) -> str:
    t = token.strip().upper().replace("’", "'").replace("′", "'")
    # normalize apostrophe alias separately
    if t == "M'": return "MP2"
    t = TOKEN_ALIASES.get(t, t)
    if t not in TOKEN_SPECS:
        raise ValueError(f"Unknown car token {token!r}. Valid: {','.join(VALID_TOKENS)} (MP/M' alias MP2)")
    return t


def parse_formation(text: str) -> list[CarSpec]:
    raw = [x.strip() for x in text.split(",") if x.strip()]
    if not raw:
        raise ValueError("Formation is empty")
    return [TOKEN_SPECS[normalize_token(t)] for t in raw]


def reverse_formation(specs: list[CarSpec]) -> list[CarSpec]:
    swap = {"TCF":"TCB", "TCB":"TCF", "TCFN":"TCBN", "TCBN":"TCFN", "MP1F":"MP1R", "MP1R":"MP1F"}
    result=[]
    for spec in reversed(specs):
        token = swap.get(spec.token, spec.token)
        result.append(TOKEN_SPECS[token])
    return result


def canonical_formation(specs: list[CarSpec]) -> str:
    return ",".join(s.token for s in specs)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def descendants(group: dict) -> list[str]:
    result=[]
    for child in group.get("children", []):
        if isinstance(child, str):
            result.append(child)
        elif isinstance(child, dict):
            result.extend(descendants(child))
    return result


def merge_models(specs: list[CarSpec], bogie: str = DEFAULT_BOGIE) -> dict:
    """Merge independent car BBModels into one MTR3 model for the consist."""
    unique_roles=[]
    for s in specs:
        if s.role not in unique_roles:
            unique_roles.append(s.role)
    models=[load_json(CARS / f"e235_{role}.bbmodel") for role in unique_roles]
    if not models:
        raise ValueError("No car models selected")
    merged=copy.deepcopy(models[0])
    element_map={e["uuid"]: copy.deepcopy(e) for e in merged.get("elements", [])}
    group_map={g.get("name"): copy.deepcopy(g) for g in merged.get("outliner", [])}
    group_order=[g.get("name") for g in merged.get("outliner", [])]
    for model in models[1:]:
        for e in model.get("elements", []):
            element_map.setdefault(e["uuid"], copy.deepcopy(e))
        for g in model.get("outliner", []):
            name=g.get("name")
            if name not in group_map:
                group_map[name]=copy.deepcopy(g)
                group_order.append(name)
    refs=[]
    for name in group_order:
        refs.extend(descendants(group_map[name]))
    missing=[u for u in refs if u not in element_map]
    if missing:
        raise ValueError(f"Merged BBModel has {len(missing)} missing element references")
    used=set(refs)
    merged_elements=[]; seen=set()
    for model in models:
        for e in model.get("elements", []):
            u=e["uuid"]
            if u in used and u not in seen:
                merged_elements.append(copy.deepcopy(element_map[u])); seen.add(u)
    merged["elements"]=merged_elements
    merged["outliner"]=[group_map[name] for name in group_order]
    merged.pop("groups", None)
    return apply_bogie(merged, bogie)


def keep_pantograph_part(part: dict, mode: str) -> bool:
    if part.get("name") != "pantograph":
        return True
    if mode == "both":
        return True
    if mode == "none":
        return False
    # Current tested template has one non-mirrored panto at Z=-144 and one mirrored at Z=+144.
    mirror = bool(part.get("mirror", False))
    positions = part.get("positions", [])
    z = positions[0][1] if positions and len(positions[0]) >= 2 else 0
    if mode == "front":
        return (not mirror) and z <= 0
    if mode == "rear":
        return mirror and z >= 0
    return True


def build_properties(specs: list[CarSpec]) -> dict:
    templates=[load_json(CARS / f"e235_{s.role}.json") for s in specs]
    out={k:copy.deepcopy(v) for k,v in templates[0].items() if k != "parts"}
    out["parts"]=[]
    for car_no,(spec,tpl) in enumerate(zip(specs,templates), start=1):
        for part in tpl.get("parts", []):
            if not keep_pantograph_part(part, spec.pantograph):
                continue
            p=copy.deepcopy(part)
            p["whitelisted_cars"]=str(car_no)
            p["blacklisted_cars"]="%1"
            out["parts"].append(p)
    return out


def validate_formation(specs: list[CarSpec]) -> list[str]:
    warnings=[]
    if len(specs) < 2:
        warnings.append("编组少于2节，通常不适合作为列车使用。")
    if specs and specs[0].token not in ("TCF", "TCFN"):
        warnings.append("第一节不是 TCF/TCFN；生成器允许这样做，但通常头车应放在第一节。")
    if specs and specs[-1].token not in ("TCB", "TCBN"):
        warnings.append("最后一节不是 TCB/TCBN；生成器允许这样做，但通常尾车应放在最后一节。")
    for i,s in enumerate(specs[1:-1], start=2):
        if s.token in ("TCF","TCFN","TCB","TCBN"):
            warnings.append(f"第{i}节使用了 {s.token} 头车模型。")
    return warnings


def copy_common_assets(pack_root: Path, train_id: str, texture: Path, include_sound: bool=True):
    asset_dir=pack_root / "assets" / "mtr" / train_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(texture, asset_dir / "texture.png")
    for suffix in ("exterior", "floor", "roof", "side"):
        shutil.copy2(ASSETS / "gangway" / f"r103_connector_{suffix}.png", asset_dir / f"r103_connector_{suffix}.png")
    shutil.copy2(ASSETS / "pack.png", pack_root / "pack.png")
    if include_sound:
        mtr=pack_root / "assets" / "mtr"
        shutil.copy2(ASSETS / "sound" / "sounds.json", mtr / "sounds.json")
        sound_dst=mtr / "sounds" / "e235_sic"
        sound_dst.mkdir(parents=True, exist_ok=True)
        for src in (ASSETS / "sound" / "e235_sic").iterdir():
            if src.is_file(): shutil.copy2(src, sound_dst / src.name)
    return asset_dir


def zip_directory(root: Path, output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(root).as_posix())


def build_pack(livery: str, formation: str|None, train_id: str, output: Path, name: str|None=None, color: str|None=None,
               description: str|None=None, pack_format: int=15, preset_id: str|None=None, reverse: bool=False,
               include_sound: bool=True, bogie: str=DEFAULT_BOGIE):
    presets=load_presets()
    preset=None
    if preset_id:
        if preset_id not in presets:
            raise ValueError(f"Unknown preset {preset_id!r}. Use --list-presets")
        preset=presets[preset_id]
        livery=preset["livery"]
        formation=preset["formation"]
    livery=ALIASES.get((livery or "").strip().lower(), (livery or "").strip().lower())
    if livery not in LIVERIES:
        raise ValueError("Unknown livery. Use yamanote, chuo, or yokosuka")
    if not formation:
        raise ValueError("Formation is required")
    specs=parse_formation(formation)
    if reverse:
        specs=reverse_formation(specs)
    canonical=canonical_formation(specs)
    warnings=validate_formation(specs)
    train_id=sanitize_id(train_id)
    liv=LIVERIES[livery]
    default_title = preset.get("name") if preset else f"{liv['name']} ({len(specs)}-car custom consist)"
    name=name or default_title
    color=(color or liv["color"]).replace("#", "").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", color):
        raise ValueError("Color must be a 6-digit RGB hex value, e.g. 003FFF")
    description=description or f"{liv['series']} formation: {canonical} | generated for MTR 3.2.2"

    model=merge_models(specs, bogie)
    props=build_properties(specs)
    panto_count=sum(2 if s.pantograph=="both" else 1 if s.pantograph in ("front","rear") else 0 for s in specs)
    formation_report={
        "generator_version": 5,
        "source_version": PACK_VERSION,
        "bogie": bogie,
        "preset": preset_id,
        "livery": livery,
        "series": liv["series"],
        "train_id": train_id,
        "name": name,
        "cars": len(specs),
        "formation": canonical,
        "reversed": bool(reverse),
        "pantographs": panto_count,
        "car_details": [
            {"car":i, "token":s.token, "role":s.role, "pantograph":s.pantograph, "label":s.label}
            for i,s in enumerate(specs,1)
        ],
        "warnings": warnings,
    }
    with tempfile.TemporaryDirectory(prefix="e235_mtr3_") as td:
        root=Path(td)
        asset_dir=copy_common_assets(root, train_id, liv["texture"], include_sound)
        (asset_dir / "model.bbmodel").write_text(json.dumps(model,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
        (asset_dir / "model_properties.json").write_text(json.dumps(props,ensure_ascii=False,indent=2),encoding="utf-8")
        train_def={
            "name": name,
            "description": description,
            "wikipedia_article": "e235_series",
            "color": color,
            "gangway_connection_id": f"mtr:{train_id}/r103",
            "train_barrier_id": "",
            "door_animation_type": "R179",
            "render_door_overlay": False,
            "rider_offset": 0.0,
            "texture_id": f"mtr:{train_id}/texture",
            "model": f"mtr:{train_id}/model.bbmodel",
            "model_properties": f"mtr:{train_id}/model_properties.json",
        }
        if include_sound:
            train_def["bve_sound_base_id"]="e235_sic"
        custom={"custom_trains": {train_id: train_def}}
        mtr=root / "assets" / "mtr"
        (mtr / "mtr_custom_resources.json").write_text(json.dumps(custom,ensure_ascii=False,indent=2),encoding="utf-8")
        pack_mcmeta={"pack":{"pack_format":int(pack_format),"description":f"{name} - generated for MTR 3.2.2"}}
        (root / "pack.mcmeta").write_text(json.dumps(pack_mcmeta,ensure_ascii=False,indent=2),encoding="utf-8")
        (root / "formation.json").write_text(json.dumps(formation_report,ensure_ascii=False,indent=2),encoding="utf-8")
        (root / "FORMATION.txt").write_text(
            f"{name}\nID: {train_id}\nLivery: {livery}\nFormation: {canonical}\nCars: {len(specs)}\nPantographs: {panto_count}\n" +
            f"E235 version: {PACK_VERSION}\nBogie: {bogie}\n" +
            ("Warnings:\n- " + "\n- ".join(warnings) + "\n" if warnings else ""), encoding="utf-8")
        zip_directory(root, output)
    return {"output": output, "cars": len(specs), "parts": len(props["parts"]), "groups": len(model.get("outliner",[])),
            "elements": len(model.get("elements",[])), "id":train_id, "name":name, "formation":canonical,
            "pantographs":panto_count, "warnings":warnings, "preset":preset_id, "bogie":bogie}


def print_tokens():
    print("\n可用车厢代码：")
    for k in VALID_TOKENS:
        s=TOKEN_SPECS[k]
        print(f"  {k:<5} {s.label}")
    print("  MP / M'  = MP2 的兼容别名")
    print("  TCF-N / TCB-N = TCFN / TCBN 的兼容别名")
    print("\nTCFN/TCBN 是已实机验证的正常长窗车头；TCF/TCB 保留作者原版短窗车头。")
    print("MP1F/MP1R 方向定义：F 靠列车前端，R 靠列车后端。")


def print_presets():
    presets=load_presets()
    print("\n内置/可编辑预设：")
    for pid,p in presets.items():
        print(f"  {pid:<22} {p.get('name',pid)}")
        print(f"    {p['livery']}: {p['formation']}")


def interactive(bogie=None):
    presets=load_presets()
    print(f"\nMTR3 E235 v{PACK_VERSION} 编组及资源包生成器")
    print("-----------------------------------")
    preset_keys=list(presets)
    print("0) 自定义编组")
    for i,pid in enumerate(preset_keys,1):
        print(f"{i}) {presets[pid].get('name',pid)}")
    choice=input("选择预设，或 0 自定义 [0]: ").strip() or "0"
    preset_id=None
    if choice.isdigit() and 1 <= int(choice) <= len(preset_keys):
        preset_id=preset_keys[int(choice)-1]
        p=presets[preset_id]
        livery=p["livery"]
        formation=p["formation"]
        print(f"预设编组：{formation}")
    else:
        print("\n1) 山手线 E235-0\n2) 中央·总武线 E235-0\n3) 横须贺线 E235-1000")
        livery=input("选择涂装 [1/2/3]: ").strip() or "1"
        livery=ALIASES.get(livery.lower(), livery.lower())
        print_tokens()
        formation=input("输入编组，例如 TCFN,M,MP2,TCBN: ").strip()
        if not formation: raise ValueError("编组不能为空")
    specs=parse_formation(formation)
    if bogie is None:
        bogie=choose_bogie("转向架：1) 新版（1.9）  2) 旧版（1.7） [1]: ", "请输入 1 或 2。")
    default_id=default_train_id(livery, len(specs), preset_id, bogie)
    train_id=input(f"资源 ID [{default_id}]: ").strip() or default_id
    custom_name=input("显示名称 [直接回车使用默认]: ").strip() or None
    rev=(input("是否反转整列方向？[y/N]: ").strip().lower() in ("y","yes","1","是"))
    out_name=input(f"输出 ZIP 文件名 [{train_id}.zip]: ").strip() or f"{train_id}.zip"
    if not out_name.lower().endswith(".zip"): out_name += ".zip"
    return livery,formation,train_id,DEFAULT_OUTPUT_DIR/out_name,custom_name,preset_id,rev,bogie


def main():
    ap=argparse.ArgumentParser(description="Generate a complete MTR 3.2.2 E235 resource-pack ZIP")
    ap.add_argument("--bogie", choices=BOGIES, help="转向架：new = 1.9 新版（默认），old = 1.7 旧版")
    ap.add_argument("--preset", help="Preset ID from presets.json")
    ap.add_argument("--list-presets", action="store_true")
    ap.add_argument("--list-tokens", action="store_true")
    ap.add_argument("--livery", choices=["yamanote","chuo","yokosuka"])
    ap.add_argument("--formation", help="Comma separated detailed car tokens")
    ap.add_argument("--reverse", action="store_true", help="Reverse consist and swap cab/single-panto orientation")
    ap.add_argument("--id", dest="train_id", help="MTR custom train/resource ID")
    ap.add_argument("--name", help="Display name")
    ap.add_argument("--color", help="6-digit RGB hex without #")
    ap.add_argument("--description")
    ap.add_argument("--pack-format", type=int, default=15, help="Minecraft 1.20/1.20.1 = 15")
    ap.add_argument("--no-sound", action="store_true", help="Do not bundle/register E235 SiC BVE sounds")
    ap.add_argument("--output", help="Output ZIP path; defaults to output/<id>.zip")
    args=ap.parse_args()
    try:
        if args.list_presets:
            print_presets(); return
        if args.list_tokens:
            print_tokens(); return
        any_cli = any([args.preset,args.livery,args.formation,args.train_id,args.output,args.name,args.color,args.description,args.reverse,args.no_sound])
        if not any_cli:
            livery,formation,train_id,output,name,preset_id,reverse,bogie=interactive(args.bogie)
            color=None; description=None; pack_format=15; include_sound=True
        else:
            preset_id=args.preset
            presets=load_presets()
            if preset_id:
                if preset_id not in presets: raise ValueError(f"Unknown preset {preset_id!r}; use --list-presets")
                livery=presets[preset_id]["livery"]
                formation=presets[preset_id]["formation"]
            else:
                if not args.livery or not args.formation:
                    ap.error("custom CLI mode requires --livery and --formation (or use --preset)")
                livery=args.livery; formation=args.formation
            specs=parse_formation(formation)
            bogie=args.bogie or DEFAULT_BOGIE
            default_id=default_train_id(livery, len(specs), preset_id, bogie)
            train_id=args.train_id or default_id
            output=Path(args.output) if args.output else DEFAULT_OUTPUT_DIR/f"{sanitize_id(train_id)}.zip"
            name,color,description,pack_format=args.name,args.color,args.description,args.pack_format
            reverse=args.reverse; include_sound=not args.no_sound
        info=build_pack(livery,formation,train_id,Path(output),name,color,description,pack_format,preset_id,reverse,include_sound,bogie=bogie)
        print("\n生成完成：")
        print("  转向架：" + ("旧版（1.7）" if bogie == "old" else "新版（1.9）"))
        print(f"  {info['output']}")
        print(f"  ID: {info['id']}")
        print(f"  编组: {info['formation']}")
        print(f"  车数: {info['cars']} | 受电弓: {info['pantographs']}")
        print(f"  Properties: {info['parts']} 条")
        print(f"  模型: {info['groups']} groups / {info['elements']} elements")
        if info['warnings']:
            print("  警告：")
            for w in info['warnings']: print(f"    - {w}")
        print("\n把这个 ZIP 直接放进 .minecraft/resourcepacks 即可。")
    except Exception as e:
        print(f"\n错误：{e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
