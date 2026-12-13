---
name: christmas-doodle
description: "Code-First Hybrid 圣诞涂鸦写真 Skill：常规涂鸦 100% 走本地 Python 稳定引擎（零生图漂移、人物/动物五官与物品特征像素级原样保留）；02 红圆窗鱼眼与 05 绿树窗采用「生图俯视鱼眼底片 + 实拍透明毛毡与稳定粉笔合成」两步混合管线，兼得真正从上往下俯视鱼眼镜头的 3D 纵深感与稳定毛毡质感；大头照/证件照先拍干净 35mm 圣诞胶片底片再由 Python 稳定加涂鸦。"
---

# 圣诞涂鸦写真（Code-First Hybrid）

把日常人像、宠物、静物或大头照制作成高质感、零漂移的**圣诞干蜡笔涂鸦照**、**从上往下俯视鱼眼红毛毡圆窗照**、**俯视广角绿毛毡树形窗照**或**大头照 35mm 圣诞胶片涂鸦写真**。

---

## 铁律 0：零确认门 · 静默规划直接出齐全部成片

- **严禁任何形式的用户确认门**：不要先发选款表问“这个方案可以吗”、不要问“是否开始生成”、不要在多图之间问“是否继续”、不要把中间底片/网格图发给用户审批。
- 收到用户照片后，**在内部静默完成看图、分轨与防撞款分配，端到端直接跑完全部成片，一次性交付所有最终成片**（仅当用户压根没传照片或明确要求“先看方案别出图”时才询问）。

## 铁律 1：主体特征与 IP（人物 / 动物 / IP 角色 / 潮玩玩偶 / 物品）绝对零变化

1. **所有常规原照涂鸦（Track A）**：严禁调用生图模型重绘原图。统一走本地 Python 引擎 `scripts/make_doodle.py` 在原图像素上无损叠加干蜡笔、粉笔和扁平贴纸——**人物五官与配饰（含眼镜框型）、动物五官（眼神/毛色/斑纹/耳型）、IP 角色与潮玩/动漫/毛绒玩偶形象（造型/五官比例/配色/标志性配件）、衣物 Logo 与文字、静物结构 100% 像素级保持原样**。
2. **Track W（俯视鱼眼毛毡窗）只改相机视角与鱼眼镜头，绝不改动作与主体/IP**：
   - 必须把原照当作**完全冻结的同一瞬间**——**严禁改变人物、动物或 IP 角色的姿势、身体朝向、转头角度、视线方向、表情、手脚位置或抬手动作**，也绝不凭空新增手势或强迫转头看镜头！
   - 仅仅把虚拟相机挪到更高的俯视角度并换上 8–10mm 鱼眼镜头，拍出“仿佛另一台高机位鱼眼相机在同一瞬间拍下”的透视效果。
3. **所有涉及生图模型的场景（Track W & Track B）**：
   - 生图模型**只负责摄影镜头重拍**，**严禁在生图阶段画任何涂鸦、贴纸或英文文字**（避免模型分心导致五官/IP 漂移或文字乱码）。
   - 提示词必须显式锁死：**原人物五官比例、眼鼻嘴轮廓、发型、肤色、年龄感、眼镜款式/耳饰；原动物品种、毛色分布、眼鼻嘴与表情；原 IP 角色/动漫形象/潮玩手办/毛绒玩偶的精确造型、头身比例、五官样式、花纹配色与标志性道具；原衣物款式、印字/Logo 与物品结构特征**（Track W 还要锁死原姿势、手势、转头与视线方向），严禁任何美颜、换脸、磨皮、二次创作/同人化改绘 IP、改动作或改动物品外形。
   - 生成底片后必须先在内部对照原照放大验收；只要人物五官/眼镜、动作（Track W）、动物特征、**IP 形象细节**或物品印字出现任何变化，**绝不放行**，立即回到原照强化特征约束重拍（若仍无法保持 100% 一致，自动退回 Track A 原片无损涂鸦或本地 `--felt-mode composite` 像素级保真出片，绝不为了视角牺牲主体与 IP 一致性）。

---

## 第一步：分清图片用途并三轨分流

先一次看完所有用户上传的照片，区分**待处理照片**、同一人的身份补充图、风格参考和反例。只有待处理照片计入出图数量（默认严格 1 对 1 交付：`N` 张待处理照 → `N` 张独立成片，不合并拼贴）。

逐张判定走哪一条轨道：

### Track A — 原照直接涂鸦（默认主路径，100% 本地 Python，零生图调用）
- **适用**：所有常规涂鸦款（`01 tree_star`、`03 gift_spiral`、`04 confetti`、`06 lettering`、`07 palm_gift`、`08 santa_sack`、`09 ribbon_tree`、`10 holly_frame`、`11 santa_hat_pop`、`12 snow_doodle`），适配半身照、全身照、蹲坐、合影、宠物、花束/单车等静物照。
- **执行方式**：
  - **2 张及以上 Track A 照片（强制走 `--batch` 一键防撞款批处理）**：脚本在代码层全局规划视觉家族、自动避开同款与同类扎堆（**人形圣诞树类 `{tree_star, ribbon_tree}` 在 `<= 7` 张批次中硬性最多 1 张**），单条命令几秒出齐：
    ```bash
    python scripts/make_doodle.py --batch photo1.jpg photo2.jpg photo3.jpg --out-dir out_dir --no-spec
    ```
  - **单张出图**（或手动指定单款）：
    ```bash
    python scripts/make_doodle.py <photo> <out.png> --look <look> --no-spec
    ```
- **精准落点（可选）**：画面有明确伸手/包带/举手星点时，先跑 `--grid /tmp/grid.png` 看坐标，再传 `--anchor x,y` 精确定位。

### Track W — 极夸张 80°–85° 纯地面垂直俯视鱼眼毛毡窗（`02 red_window` / `05 felt_tree` 两步混合管线）
- **核心要求**：这两款**必须是「冻结同一瞬间、机位悬在头顶正上方 80°–85° 几乎垂直向下 + 8–10mm 鱼眼镜头、画面零地平线/零墙面、背景 100% 只有脚下地面」的极夸张大头小脚 3D 视角**——**绝不改变原人物/动物的姿势、手势、转头角度、视线方向与表情**，同时头/帽/上肩极大、腰腿急剧向下压缩成倒三角、双脚缩得很小落在地面上！
- **标准两步混合管线（详见 [references/windows.md](references/windows.md)）**：
  1. **Step W1（生图模型只出干净 3:4 极陡 80°–85° 纯地面垂直俯视鱼眼底片）**：仅传用户原照作唯一身份/动作/物品/场景参考，按 `references/windows.md` 在**完全锁死原动作、原表情、原视线与原五官/物品特征**的前提下，改用 **80°–85° 纯地面零墙面大头小脚鱼眼视角**，且**上方留足约 1/3 地面空隙（头顶自约 28%–34% 处开始、左右各留 ~20% 边距）**避免顶部毛毡遮挡头顶与手臂，保存到 `/tmp/w1_fisheye_<i>.png`（**严禁画毛毡框、涂鸦、文字**），并内部对照原照严格验脸、验动作、验物。
  2. **Step W2（Python 强鱼眼光学强化 + 实拍透明毛毡 + 干粉笔点缀）**：立刻用 `--felt-mode fisheye` 在 80°–85° 纯地面俯视底片上叠加明显的 8mm 球面鱼眼桶形弯曲（自动对齐头顶避开顶部 1/3 毛毡、中心主体与 IP 零走样、四周地面与边线强烈鱼眼外弯），并合成内置实拍透明素材 `assets/round-felt.png` 或 `assets/tree-felt.png` 及避脸避手干粉笔点缀：
     ```bash
     python scripts/make_doodle.py /tmp/w1_fisheye_1.png out_red.png  --look red_window --felt-mode fisheye --no-spec
     python scripts/make_doodle.py /tmp/w1_fisheye_2.png out_tree.png --look felt_tree  --felt-mode fisheye --no-spec
     ```
  - *（若底片本身鱼眼畸变已足够强不想二次弯曲，改传 `--felt-mode no_warp`；若 Step W1 已带毛毡前景一起生成，传 `--felt-mode accent_only`；仅当原照本身已是高机位俯拍且禁止生图时，用 `--felt-mode composite`。）*

### Track B — 大头照 / 证件照两步混合管线（干净胶片底片 + Python 稳定涂鸦）
- **适用**：纯大头照、证件照、极近脸部特写或背景极窄无法直接加涂鸦的输入。
- **Step B1（生图模型只出干净底片）**：按 [references/portrait.md](references/portrait.md) 以原照作唯一身份参考，严苛锁定五官特征，生成**完全不含涂鸦/文字/毛毡**的 35mm 圣诞胶片生活照，存到 `/tmp/cd_base_<i>.png` 并逐项验脸。
- **Step B2（Python 稳定素材合成）**：立刻对 `/tmp/cd_base_<i>.png` 运行 `scripts/make_doodle.py` 叠加对应涂鸦或毛毡。

---

## 第二步：14 套稳定模板与构图选款

| # | `--look` 参数 | 对应参考 | 轨道 | 视觉内容与稳定技术 | 最适合的照片 |
| --- | --- | --- | --- | --- | --- |
| 01 | `tree_star` | [01 树顶星](references/01-tree-star.png) | Track A | 四层斜扫干蜡笔绿松枝锥形轮廓（`u2netp` 人物遮挡）+ 连续 3D 细红 S 丝带 + 头顶连笔黄星 + 边缘彩点 | **单人全身/大半身站姿** |
| 02 | `red_window` | [02 红色圆窗](references/02-red-window.png) | **Track W** | **80°–85° 纯地面垂直俯视鱼眼底片** + 实拍透明红毛毡 `assets/round-felt.png` + 孔内白粉笔音符雪花 | 俏皮半身/全身、宠物仰望 |
| 03 | `gift_spiral` | [03 掌心与绕线](references/03-gift-spiral.png) | Track A（需 `--anchor`） | 仅用于**有明确伸掌托礼动作**的全身站姿：掌心绿礼盒 + 紧贴身体 3D 交叉绿蜡笔绕线 + 干蜡笔彩点 | **有伸手托物动作的站姿**（不自动套无伸手照） |
| 04 | `confetti` | [04 彩点](references/04-confetti.png) | Track A | 近中远三层红绿黄白蓝哑光干蜡笔彩点（近处裁边大点 + 远处被主体遮挡小点） | 蹲坐、合影、宠物、复杂背景 |
| 05 | `felt_tree` | [05 绿色树形窗](references/05-felt-tree.png) | **Track W** | **80°–85° 纯地面垂直俯视鱼眼底片** + 实拍透明绿毛毡 `assets/tree-felt.png` + 头侧干粉笔 `!!` | 俏皮单人、宠物仰望 |
| 06 | `lettering` | [06 手写贺词](references/06-lettering.png) | Track A | 粗红干蜡笔两行 `MERRY` / `CHRISTMAS` + 绿短线 + `I` 上迷你圣诞帽 + 头顶自然压字 | 上方有墙面、天空或地面留白 |
| 07 | `palm_gift` | [07 递礼物](references/07-palm-gift.png) | Track A（需 `--anchor`） | 仅用于**明确伸手递物动作**：掌心红礼盒（`stars`/`eyes`）+ 脸侧青色涂鸦/黄星芒 | **明确伸手动作**（不自动套无伸手照） |
| 08 | `santa_sack` | [08 圣诞口袋](references/08-santa-sack.png) | Track A | 圆润红干蜡笔大口袋从肩外侧向宽留白展开，内装 8 件哑光圣诞玩具 + 轻雪点 | 人物偏一侧、左右有大留白 |
| 09 | `ribbon_tree` | [09 螺旋树](references/09-ribbon-tree.png) | Track A | 上窄下宽 3D 绿蜡笔锥形螺旋贴身环绕（`u2netp` 前后遮挡）+ 实心黄星 + 粉/青/紫星芒 | **单人全身/露腿站姿**、侧弯站姿 |
| 10 | `holly_frame` | 扩展款 | Track A | 对角冬青叶红果干蜡笔角饰 + 红 L 线框 + 留白处手写 `Merry Christmas` | 单车/静物/宠物/对称构图 |
| 11 | `santa_hat_pop` | 扩展款 | Track A | 哑光干红毛绒圣诞帽轻戴于发顶（不压眉）+ 星芒雪花 + `merry & bright` | 近景人像、双人合影、宠物正面 |
| 12 | `snow_doodle` | 扩展款 | Track A | 白粉笔手绘雪花、星芒、少量红绿彩点 + `let it snow` 轻量点缀 | 花束、室内暗背景、轻量需求 |
| 13 | `fairy_garland` | 扩展款 | Track A | 顶部白粉笔弧形彩灯串 + 红金绿奶白微光灯泡 + `warm winter` 手写短句 | 花束人像、室内/夜景、咖啡店、日常照 |
| 14 | `ribbon_bow` | 扩展款 | Track A | 干蜡笔红/奶白手绘蝴蝶结 + 白粉笔雪花星芒 + `cozy december` 轻量手写体 | 花束、近景人像、甜美/静物照 |

---

## 第三步：多图批量分配与硬性必出配额（铁律，严禁漏掉红/绿毛毡窗！）

1. **红/绿毛毡俯视鱼眼窗（Track W）硬性保底配额——多图批次绝对不能漏！**：
   - `02 red_window`（红毛毡圆窗）和 `05 felt_tree`（绿毛毡树形窗）是本 Skill 最具辨识度的招牌款，**严禁偷懒把全部照片都扔进纯 Track A `--batch` 而一张毛毡窗都不出！**
   - **强制配额**：
     - **2–3 张照片**：**必须挑出 1 张**最合适的人像/宠物照走 **Track W**（`02 red_window` 或 `05 felt_tree`），其余走 Track A `--batch`；
     - **4–5 张照片**：**必须挑出 2 张**最合适的人像/宠物照走 **Track W**——**1 张做 `02 red_window` + 1 张做 `05 felt_tree`**，其余 2–3 张走 Track A `--batch`！
   - **标准执行流（以 5 张为例）**：
     1. 先挑 2 张跑 **Track W**（Step W1 并行调用生图模型拍 2 张干净 80°–85° 纯地面俯视鱼眼底片 → 内部验脸验动作 → Step W2 跑 `make_doodle.py --look red_window/felt_tree --felt-mode fisheye --no-spec` 贴实拍红/绿毛毡与粉笔点缀）；
     2. 剩余 3 张一条命令跑 `python scripts/make_doodle.py --batch p3 p4 p5 --out-dir DIR --no-spec`；
     3. *(仅当当前宿主**确实没有生图工具**或用户明确要求禁止调用生图时，才把全部 4–5 张直接跑 `python scripts/make_doodle.py --batch p1 p2 p3 p4 p5 --out-dir DIR --include-felt --no-spec`，由 Python 本地光学鱼眼 + 实拍毛毡直接保底同时出齐 `red_window` 和 `felt_tree`！)*
2. **人形圣诞树硬性封顶 + 零撞款（代码层与规划层双重锁死）**：
   - **严禁出现“5 张图里 2~3 张都是人形圣诞树”的单调输出！**
   - 在任何 `<= 7` 张的批次中，**人形圣诞树视觉家族（`tree_star` + `ribbon_tree` 合并计数）硬性最多只能出现 1 张（`<= 1`）**。
   - 同批每张照片必须落到**完全不同的款式与视觉家族**（典型 5 图黄金组合：`red_window` + `felt_tree` + `tree_star` + `lettering` / `fairy_garland` / `ribbon_bow` / `santa_hat_pop` / `holly_frame` / `confetti` / `snow_doodle`）。
3. **默认全英文手写文案**（每张不同短句，如 `MERRY CHRISTMAS`、`warm winter`、`cozy december`、`merry & bright`、`let it snow` 等），除非用户明确要求中文。
4. **临时文件隔离**：所有 `/tmp/w1_*.png`、`/tmp/cd_base_*.png`、`/tmp/grid*.png` 放 `/tmp/`，最终仅交付按原顺序排列的完整成片。

---

## 常用 CLI 参数速查

```bash
# Track A 多图防撞款批处理（配合 Track W 后处理剩余 Track A 照片；自动保证 0 撞款、人形圣诞树 <= 1）
python scripts/make_doodle.py --batch p3.jpg p4.jpg p5.jpg --out-dir out_dir --no-spec

# 纯 Python 无生图环境一键 5 图批处理（--include-felt 自动保底同时出齐 red_window + felt_tree + 3 款不同 Track A！）
python scripts/make_doodle.py --batch p1.jpg p2.jpg p3.jpg p4.jpg p5.jpg --out-dir out_dir --include-felt --no-spec

# Track A 单张原片无损涂鸦（100% 不改人物/动物五官与物品像素）
python scripts/make_doodle.py photo.jpg out.png --look tree_star --no-spec
python scripts/make_doodle.py photo.jpg out.png --look auto --exclude tree_star,ribbon_tree --no-spec
python scripts/make_doodle.py photo.jpg out.png --look palm_gift --variant eyes --anchor 0.32,0.62 --no-spec
python scripts/make_doodle.py photo.jpg out.png --look santa_sack --side right --no-spec

# Track W 毛毡窗混合收尾：
#   fisheye     -> Step W2 推荐！叠加明显 8mm 球面鱼眼桶形弯曲 + 顶部 1/3 安全留空 + 实拍透明毛毡 + 干粉笔点缀
#   no_warp     -> 仅做顶部 1/3 安全留空 + 贴实拍透明毛毡（不额外施加光学鱼眼）
#   accent_only -> 给 Step W1 已含毛毡前景的俯视鱼眼图仅加稳定干粉笔点缀
#   composite   -> 仅用于本身已是高机位俯拍的原照（纯本地零生图）
python scripts/make_doodle.py /tmp/w1_fisheye.png out_red.png  --look red_window --felt-mode fisheye --no-spec
python scripts/make_doodle.py /tmp/w1_fisheye.png out_tree.png --look felt_tree  --felt-mode fisheye --no-spec
python scripts/make_doodle.py /tmp/w1_felt.png    out_tree.png --look felt_tree  --felt-mode accent_only --no-spec

# 跨平台原片像素保护（如需从手动 image_gen 涂鸦中锁死原片人脸与背景）
python scripts/restore_original.py photo.jpg ai_edit.png -o out.png
```
