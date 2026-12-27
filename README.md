# MTR3 E235编组及资源包生成器 / MTR3 E235 Formation & Resource-Pack Generator
[English](#english) | 中文

## 中文
基于[[MTR3] JR东日本 E235系](https://modrinth.com/resourcepack/e235-series-train-mtr3)资源包制作的列车编组及资源包生成器，能够自由生成你想要的编组。

本版使用 **E235 v1.9 的 MTR3 移植版**，包含新版车体、三种线路贴图、SiC 音效和 LED 显示修复。生成器只用 Python 标准库，无需另行下载列车包。

安装 Python 3.10 或更新版本，下载并解压完整源码，双击 `build_pack.bat`。选择语言和预设（或输入 `0` 自定义），再选择全列转向架，生成的 ZIP 位于 `output/`。

| 交互选择 | 命令行 | 转向架 | 默认列车 ID |
| --- | --- | --- | --- |
| `1` 或回车 | `--bogie new` | 1.9 新版，148 个方块 | 沿用原有命名 |
| `2` | `--bogie old` | 1.7 旧版，14 个方块 | 原 ID 追加 `_oldbogie` |

两种选择只改变转向架模型，均使用 1.9 车体、贴图和 LED 配置。每节车的两个安装位置均为 Z = ±108.8。新版模型内置于 `cars/` 的车厢模板中；选择旧版时，用 `cars/bogies/old.json` 替换合并模型中的 `bogie_standard` 组。

```sh
# 同一山手线预设，分别生成新旧两版
python build_pack_cn.py --preset yamanote_11 --bogie new
python build_pack_cn.py --preset yamanote_11 --bogie old

# 四节长窗车：车头、双弓车、无弓车、车尾
python build_pack_cn.py --livery yamanote --formation TCFN,MP2,M,TCBN --bogie old --id e235_custom_4_old
```

- 不指定 `--bogie` 的原有生成命令默认使用新版。`--list-presets` 和 `--list-tokens` 可查看预设与车厢代码。
- 仍支持 `--reverse`、`--no-sound`、`--name`、`--description`、`--color`、`--pack-format` 和 `--output`。`--color` 仅设置列表颜色，不会给贴图染色。
- 手动指定的 `--id` 和 `--output` 优先。若要两个版本共存，请使用不同的 ID 和 ZIP 文件名。可在压缩包内的 `formation.json` 和 `FORMATION.txt` 查看所选转向架。

### 车厢模型库（位于cars文件夹下）
| 车厢类型 | 文件 |
| --- | --- |
| 普通/受电弓车 | e235_t.bbmodel<br>e235_mp.bbmodel |
| 原版短窗头车 | e235_tc_front.bbmodel<br>e235_tc_back.bbmodel |
| 正常长窗头车 | e235_tc_front_normal.bbmodel<br>e235_tc_back_normal.bbmodel |

### 正常长窗头车相关
正常长窗头车基于原版短窗头车修改而来：
- 最靠头端第一扇客门调整至正常门位 `±120`
- 靠车头窗不使用短窗 `window_front`，而改用普通长窗 `window` / `window_exterior` / `window_gls`，位置为 `±80`
- 车头专属模块整体外移：
  `head` / `head_exterior` / `head_gls` /
  `display_head_dest` / `display_head_number` /
  `headlights` / `taillights`
  由 `±144` 改为 `±160`
- 中间车、受电弓、门动画、方向幕、声音均不变

<a id="english"></a>

## English
Formation & Resource Pack Generator based on [[MTR3] JR東日本 E235系 | JR East E235 series](https://modrinth.com/resourcepack/e235-series-train-mtr3)

You can generate any formation you want freely.

Download and extract the full source tree. Use Python 3.10+ (standard library only) and run `build_pack.bat`. Choose a preset or custom formation, then select **1 / Enter** for new v1.9 bogies or **2** for old v1.7 bogies. Both use the v1.9 body, textures, sounds and LED fixes. The ZIP is saved in `output/`.

```sh
python build_pack_en.py --preset yamanote_11 --bogie new
python build_pack_en.py --livery yamanote --formation TCFN,MP2,M,TCBN --bogie old
```

Existing CLI commands default to `new`. The `old` option adds `_oldbogie` to the automatic train ID and ZIP name. Explicit IDs and output paths take precedence; keep them distinct if installing both variants. Check `formation.json` or `FORMATION.txt` in the ZIP to confirm your choice. Run `--help`, `--list-presets` or `--list-tokens` for details.