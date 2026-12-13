---
name: christmas-doodle
description: "Code-First Hybrid 圣诞涂鸦写真 Skill：以本地 Python 确定性渲染引擎（干蜡笔笔触、扁平圣诞贴纸、u2netp 3D 前后遮挡、YuNet 人脸避让、真实光学广角畸变 + 内置透明毛毡窗素材）为核心稳定出图；遇到大头照/证件照等不适合直接涂鸦的输入时，先用内置生图模型生成干净 35mm 圣诞胶片写真底片，再用 Python 叠加稳定涂鸦或毛毡窗。支持单张与多图批量不撞款出片。"
---

# 圣诞涂鸦写真（Code-First Hybrid）

把普通生活照或大头照做成高质感、零漂移的**圣诞干蜡笔涂鸦照**、**真实毛毡圆窗鱼眼照**、**真实毛毡树形窗广角照**或**大头照 35mm 圣诞胶片涂鸦写真**。

**核心原则：生图模型只干它最擅长的「人物写真底片」，所有涂鸦笔画、英文手写字、圣诞贴纸、3D 前后遮挡与毛毡窗前景统一由本地 Python 引擎用稳定素材确定性合成。** 这样既保留原片 100% 五官与衣物细节，又彻底杜绝纯生图模式下的拼字错乱、多手指、贴纸画崩与每张手动确认阻塞。

---

## 第一步：分清图片用途并双轨分流

先一次看完所有用户上传的照片，区分**待处理照片**、同一人的身份补充图、风格参考和反例。只有待处理照片计入出图数量（默认严格 1 对 1 交付：`N` 张待处理照 → `N` 张独立成片，不合并拼贴）。

然后逐张判定走 **Track A** 还是 **Track B**：

### Track A — 适合直接涂鸦的原照（默认 Python 引擎，零生图漂移）
- **适用条件**：半身照、全身照、蹲坐、侧身、合影、宠物、穿搭、花束/静物等本身构图自然的生活照。
- **执行方式**：
  - **常规涂鸦款（`tree_star` / `gift_spiral` / `confetti` / `lettering` / `palm_gift` / `santa_sack` / `ribbon_tree` / `holly_frame` / `santa_hat_pop` / `snow_doodle`）**：100% 走本地 Python 脚本 `scripts/make_doodle.py`，**不调用生图模型**：
    ```bash
    python scripts/make_doodle.py <photo> <out.png> --look <look> --no-spec
    ```
  - **两款毛毡透视窗（`02 red_window` / `05 felt_tree`）—— 注重真实广角透视**：
    - 当原照本身是**半身/全身中景**、背景有墙面/栏杆/树林可供弯曲时，直接跑 `make_doodle.py --look red_window`（内置 14mm 鱼眼桶形畸变 + `assets/round-felt.png`）或 `--look felt_tree`（内置 16mm 俯拍广角上宽下收透视 + `assets/tree-felt.png`），自动对齐开口并避脸加白粉笔点缀。
    - 当原照是**平视紧贴特写**，或用户想做出**人物探身/近处手掌放大/建筑强烈外弯的真实 3D 广角重拍透视**时，走 **两步毛毡混合管线**（详见 [references/windows.md](references/windows.md)）：Step W1 由 `image_gen` 结合 `assets/round-felt.png` / `tree-felt.png` 拍出真实 14–16mm 3D 广角透视（**严禁生图画任何涂鸦/文字**），Step W2 立刻运行 `make_doodle.py --felt-mode accent_only` 叠加稳定干净的白粉笔音符/雪花/`!!`！
- **精准落点（可选）**：当画面有明确伸出的手掌、包带或举高的指尖，需要把 `gift_spiral` / `palm_gift` / `santa_sack` / `tree_star` 严丝合缝贴到具体位置时，先输出 10% 网格定位，再传 `--anchor x,y`：
  ```bash
  python scripts/make_doodle.py <photo> /tmp/unused.png --grid /tmp/grid.png
  python scripts/make_doodle.py <photo> <out.png> --look palm_gift --anchor 0.34,0.58 --no-spec
  ```
- **仅在用户显式要求「真实手指物理压住礼盒/抓口袋」时**：才走 `image_gen` 编辑并用跨平台脚本 `scripts/restore_original.py` 锁死原片人脸与背景（详见 [references/overlay.md](references/overlay.md)）。

### Track B — 不适合直接涂鸦的输入（两步混合管线：生图底片 + Python 稳定涂鸦）
- **适用条件**：纯大头照、证件照、极近脸部特写、画幅极窄无留白，或用户明确要求重拍圣诞氛围写真。
- **Step B1（生图模型只出干净底片）**：
  - 仅以本人原照作唯一身份参考，按 [references/portrait.md](references/portrait.md) 调用内置 `image_gen` 生成一张**干净、完全不含任何涂鸦/文字/毛毡框**的 35mm 圣诞胶片生活照，保存到 `/tmp/cd_base_<i>.png`。
  - **强约束**：Step B1 绝对不画涂鸦、不写字、不贴毛毡，让生图模型把全部注意力集中在人物相似度、自然手势和胶片光影上。
  - 若多张均走 Track B，在平台支持时尽量合并批处理或按序生成，生成后先快速验脸再进 Step B2。
- **Step B2（Python 稳定素材合成）**：
  - 立即对 `/tmp/cd_base_<i>.png` 运行 `scripts/make_doodle.py`，按本张底片的动作和留白套用对应的稳定涂鸦或真实毛毡窗素材，输出最终成片！

> **无 Python 沙盒时的自动降级**：仅当当前运行环境完全无法执行 Python 命令时，再退回纯生图模式，分别按 [references/overlay.md](references/overlay.md)、[references/windows.md](references/windows.md) 和 [references/portrait.md](references/portrait.md) 执行。

---

## 第二步：12 套稳定模板与构图选款

内置全部 **9 款视觉参考**（`01`–`09`）+ **3 款同色系干蜡笔扩展款**（`10`–`12`），全部采用饱满圣诞红/绿/黄/白/蓝干蜡笔、粉笔与扁平贴纸语言，不发虚、不加奇怪几何图形、不乱加荧光发光边：

| # | `--look` 参数 | 对应参考 | 视觉内容与稳定技术 | 最适合的照片 |
| --- | --- | --- | --- | --- |
| 01 | `tree_star` | [01 树顶星](references/01-tree-star.png) | 头顶连笔干蜡笔黄星 + 背后绿松枝（`u2netp` 人物遮挡）+ 3D 前后穿绕细红绳 + 边缘彩点 | **单人全身/大半身站姿**（尤其居中或抬手） |
| 02 | `red_window` | [02 红色圆窗](references/02-red-window.png) | 14mm 真实光学鱼眼桶形畸变 + 内置透明实拍红毛毡 `assets/round-felt.png` + 孔内白粉笔音符与雪花 | 俏皮半身、近景人像、室内外生活照 |
| 03 | `gift_spiral` | [03 掌心与绕线](references/03-gift-spiral.png) | 扁平绿礼盒（黄丝带红蝴蝶结）+ 紧贴身体轮廓的 3D 绿蜡笔绕线 + 大颗远近彩点 | **单人全身/半身站姿**（有伸手或体侧留白） |
| 04 | `confetti` | [04 彩点](references/04-confetti.png) | 近中远三层红绿黄白蓝哑光彩点（近处边缘裁切大点 + 远处被人物遮挡小点） | 蹲坐、合影、宠物、动作复杂或背景较满 |
| 05 | `felt_tree` | [05 绿色树形窗](references/05-felt-tree.png) | 16mm 俯拍广角透视 + 内置透明实拍绿毛毡 `assets/tree-felt.png` + 头侧白粉笔 `!!` | 表情生动的单人半身/近景人像 |
| 06 | `lettering` | [06 手写贺词](references/06-lettering.png) | 粗红干蜡笔两行 `MERRY` / `CHRISTMAS` + 绿短线装饰 + `I` 上迷你圣诞帽 + 头发/帽顶自然压字 | 上方有墙面、天空或俯拍留白的照片 |
| 07 | `palm_gift` | [07 递礼物](references/07-palm-gift.png) | 扁平红礼盒（`--variant stars` 星星款 / `--variant eyes` 大眼萌款）+ 脸侧青色涂鸦/黄星芒 | 半身/特写，有手部或一侧空位 |
| 08 | `santa_sack` | [08 圣诞口袋](references/08-santa-sack.png) | 红色干蜡笔大口袋向留白侧展开，内装 8 件扁平圣诞玩具（姜饼人/雪人/糖杖/铃铛/圣诞袜/花环/彩球/礼盒）+ 轻雪点 | 人物偏一侧、左右有大面积留白 |
| 09 | `ribbon_tree` | [09 螺旋树](references/09-ribbon-tree.png) | 上窄下宽 3D 绿蜡笔锥形螺旋贴身环绕（`u2netp` 前后遮挡）+ 头顶实心黄星 + 粉/青/紫星芒 | **单人全身/露腿站姿**、侧弯或修长站姿 |
| 10 | `holly_frame` | 扩展款 | 对角冬青叶红果干蜡笔角饰 + 红 L 线框 + 留白处手写 `Merry Christmas` | 静物（单车/咖啡/花束）、宠物、对称构图 |
| 11 | `santa_hat_pop` | 扩展款 | 干红毛绒边圣诞帽自动贴合头顶 + 黄色星芒 + 干净留白处 `merry & bright` | 近景人像、双人合影、宠物正面照 |
| 12 | `snow_doodle` | 扩展款 | 白粉笔手绘雪花、星芒、少量红绿彩点 + `let it snow` 轻量点缀 | 花束、室内暗背景、要求“只加一点点”的图 |

---

## 第三步：多图批量分配与防撞款规则

当用户一次上传 `N` 张照片（例如 3–12 张）时：

1. **先整组看图，再一次性写完分配表**：
   - 单人全身/大半身照优先把稀缺款给 **`tree_star`、`ribbon_tree`、`gift_spiral`**。
   - 表情俏皮的半身照主动安排 **`red_window`** 和 **`felt_tree`**（用真实毛毡素材，辨识度极高）。
   - 左右有大留白的给 **`santa_sack`** 或 **`palm_gift`**；上方有大留白的给 **`lettering`**。
   - 蹲坐/合影/宠物/静物按构图错开分配 **`confetti`、`holly_frame`、`santa_hat_pop`、`snow_doodle`**。
2. **同批零重复**：同一批次中每张必须使用不同的 `--look`；超过 12 张时通过切换 `--variant`（`stars`/`eyes`）、`--side`、`--text` 和 `--font` 保证视觉差异。
3. **一次脚本批量出齐（Track A）**：在一条 shell 命令中循环调用 `scripts/make_doodle.py`（每张约 0.8 秒，9 张不到 10 秒全部完成），严禁逐张停下问用户“是否继续”。
4. **文案默认全英文**：`MERRY CHRISTMAS`、`merry & bright`、`let it snow`、`ho ho ho` 等；除非用户明确要求中文文案，否则不要默认写中文。

---

## 常用 CLI 参数速查

```bash
# 基本用法（自动选款或指定款）
python scripts/make_doodle.py photo.jpg out.png --look auto --no-spec
python scripts/make_doodle.py photo.jpg out.png --look tree_star --no-spec

# 精准指定手掌/肩部/头顶落点（0~1 或 0~100 百分比均可）
python scripts/make_doodle.py photo.jpg out.png --look palm_gift --variant eyes --anchor 0.32,0.62 --no-spec
python scripts/make_doodle.py photo.jpg out.png --look santa_sack --side right --anchor 0.56,0.46 --no-spec

# 自定义英文文案与字体（bold / tall / kid / coming / indie / caps / script）
python scripts/make_doodle.py photo.jpg out.png --look lettering --text "MERRY\nCHRISTMAS" --font bold --no-spec
python scripts/make_doodle.py photo.jpg out.png --look holly_frame --text "Merry & Bright" --font tall --no-spec

# 毛毡窗混合模式：composite（本地14-16mm光学畸变+实拍毛毡）| no_warp（给已拍好的广角图贴实拍毛毡）| accent_only（给生图已含毛毡的广角图仅加稳定白粉笔点缀）
python scripts/make_doodle.py photo.jpg out_red.png --look red_window --felt-mode composite --no-spec
python scripts/make_doodle.py /tmp/w1_felt.png out_felt.png --look felt_tree --felt-mode accent_only --no-spec

# 跨平台原片保护（仅用于手动 image_gen 涂鸦后锁死人脸与原背景）
python scripts/restore_original.py photo.jpg ai_edit.png -o out.png
```

---

## 交付前验收清单

1. **逐张看成片**：用图片查看工具检查每张输出，核对：
   - 涂鸦/文字/毛毡窗未遮挡眼睛与五官；
   - `tree_star`、`gift_spiral`、`ribbon_tree` 前后 3D 遮挡自然、紧贴主体轮廓；
   - `red_window`、`felt_tree` 开口完整容纳面部且无边缘镜像瑕疵；
   - Track B 底片与原照身份一致、手指自然。
2. **微调快修**：若某张落点稍偏，直接换 `--anchor`、`--side`、`--seed` 或改配更贴合构图的 `--look` 在 1 秒内重跑。
3. **干净交付**：所有临时底片（`/tmp/cd_base_*.png`）、网格图（`/tmp/grid*.png`）与 spec JSON 一律放 `/tmp/`，最终仅交付按原输入顺序编号的完整成片。
