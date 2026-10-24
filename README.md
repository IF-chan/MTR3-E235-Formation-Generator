# MTR3 E235编组及资源包生成器 / MTR3 E235 Formation & Resource-Pack Generator
[English](#english) | 中文

## 中文
基于[[MTR3] JR东日本 E235系](https://modrinth.com/resourcepack/e235-series-train-mtr3)资源包制作的列车编组及资源包生成器，能够自由生成你想要的编组。

直接下载源代码，然后双击 `build_pack.bat`，可直接选择预设编组，也可以自定义编组，生成的资源包在 `output` 文件夹下。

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

Download the source code and click `build_pack.bat`. You can directly use preset formation or generate a custom formation. Check the custom resource pack in `output` folder.