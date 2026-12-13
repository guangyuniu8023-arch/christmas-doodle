# christmas-doodle（圣诞涂鸦写真 Skill · Code-First Hybrid）

把日常照片或大头照制作成具有真实空间透视与前后遮挡关系的**圣诞干蜡笔涂鸦照**、**真实红毛毡圆窗鱼眼照**、**真实绿毛毡圣诞树广角照**，或以大头照生成**同一人的 35mm 圣诞胶片涂鸦写真**。

采用 **Code-First Hybrid（代码稳定素材 + 俯视鱼眼/大头照两步混合 + 零五官偏移铁律）** 架构：
- **Track A 原照涂鸦绝对保真**：常规干蜡笔/粉笔/扁平贴纸全部由本地 Python 引擎像素级无损叠加，**人物五官、动物五官、IP 形象、衣物 Logo 与物品特征 100% 原样零变化**，单张 < 1 秒，多图 `--batch` 一键防撞款（人形圣诞树硬性 `<= 1`）。
- **Track W 俯视鱼眼毛毡窗（02 红圆窗 / 05 绿树窗，多图必出配额）**：默认走「生图 80°–85° 纯地面垂直俯视鱼眼底片（冻结原动作/原视线、零涂鸦、严苛验脸验 IP）+ Python `--felt-mode fisheye` 叠加 8mm 球面鱼眼与实拍透明毛毡 `assets/round-felt.png` / `tree-felt.png` 与干粉笔点缀」，2–3 张图必出 1 张，4–5 张图必出红圆窗 + 绿树窗各 1 张。
- **Track B 大头照两步混合管线**：对不适合直接涂鸦的大头照/证件照，先由生图模型在严格锁定五官特征下拍出**干净无涂鸦**的 35mm 圣诞胶片底片，再立刻由 Python 引擎叠加稳定涂鸦或毛毡。
- **全平台兼容**：跨平台 Python 引擎支持 Linux / macOS / Windows（依赖见 `requirements.txt`），同时保留跨平台原片保护脚本 `scripts/restore_original.py`。

---

## 快速开始

```bash
pip install -r requirements.txt

# 1. 运行自测（验证全部 14 套模板、批量防撞款、毛毡窗合成与原片保护）
python scripts/selftest.py

# 2. 多图一键防撞款批处理（无生图环境加 --include-felt 自动同时保底出红圆窗 + 绿树窗）
python scripts/make_doodle.py --batch p1.jpg p2.jpg p3.jpg p4.jpg p5.jpg --out-dir out_dir --include-felt --no-spec

# 3. 单张自动选款 / 指定经典款式渲染
python scripts/make_doodle.py photo.jpg out.png --look auto --no-spec
python scripts/make_doodle.py photo.jpg out_tree.png   --look tree_star --no-spec
python scripts/make_doodle.py photo.jpg out_red.png    --look red_window --felt-mode fisheye --no-spec
python scripts/make_doodle.py photo.jpg out_felt.png   --look felt_tree  --felt-mode fisheye --no-spec
python scripts/make_doodle.py photo.jpg out_sack.png   --look santa_sack --side right --no-spec
python scripts/make_doodle.py photo.jpg out_ribbon.png --look ribbon_tree --no-spec
```

---

## 14 套稳定模板

| # | `--look` | 参考样片 | 视觉亮点 | 推荐场景 |
| --- | --- | --- | --- | --- |
| 01 | `tree_star` | [01-tree-star.png](references/01-tree-star.png) | 头顶连笔干黄星 + 四层斜扫绿松枝（`u2netp` 遮挡）+ 连续 3D 细红绳 + 边缘彩点 | 单人全身/大半身站姿 |
| 02 | `red_window` | [02-red-window.png](references/02-red-window.png) | 80°–85° 俯视鱼眼底片 + 8mm 球面鱼眼强化 + 实拍红毛毡圆窗 `round-felt.png` + 粉笔音符与雪花 | 俏皮半身/全身、宠物（多图必出） |
| 03 | `gift_spiral` | [03-gift-spiral.png](references/03-gift-spiral.png) | 扁平绿礼盒 + 贴身轮廓 3D 交叉绿蜡笔绕线 + 干蜡笔彩点（需 `--anchor` 伸掌位置） | 有伸掌托礼动作的站姿 |
| 04 | `confetti` | [04-confetti.png](references/04-confetti.png) | 近中远三层红绿黄白蓝哑光干蜡笔彩点（部分被人物遮挡） | 蹲坐、合影、宠物 |
| 05 | `felt_tree` | [05-felt-tree.png](references/05-felt-tree.png) | 80°–85° 俯视鱼眼底片 + 8mm 球面鱼眼强化 + 实拍绿毛毡树窗 `tree-felt.png` + 白粉笔 `!!` | 单人/宠物（多图必出） |
| 06 | `lettering` | [06-lettering.png](references/06-lettering.png) | 粗红干蜡笔 `MERRY` / `CHRISTMAS` + 绿短线 + `I` 上圣诞帽 + 头顶压字 | 上方留白/墙面/天空 |
| 07 | `palm_gift` | [07-palm-gift.png](references/07-palm-gift.png) | 扁平红礼盒（星星款 / 大眼萌款）+ 青色气泡涂鸦 / 黄星芒（需 `--anchor` 伸手位置） | 明确伸手递物动作 |
| 08 | `santa_sack` | [08-santa-sack.png](references/08-santa-sack.png) | 圆润红干蜡笔大口袋从肩外侧展开 + 8 件哑光圣诞玩具 + 轻雪点 | 人物偏一侧、宽侧留白 |
| 09 | `ribbon_tree` | [09-ribbon-tree.png](references/09-ribbon-tree.png) | 贴身 3D 绿蜡笔锥形螺旋树 + 实心黄星 + 粉/青/紫星芒 | 单人全身、侧弯站姿 |
| 10 | `holly_frame` | 扩展款 | 对角冬青叶红果角饰 + 红 L 线框 + `Merry Christmas` | 单车/静物/宠物/对称图 |
| 11 | `santa_hat_pop` | 扩展款 | 哑光干红毛绒圣诞帽轻戴发顶 + 黄星芒雪花 + `merry & bright` | 近景人像、合影、宠物 |
| 12 | `snow_doodle` | 扩展款 | 白粉笔手绘雪花、星芒、红绿小点 + `let it snow` | 花束、暗背景、轻量装饰 |
| 13 | `fairy_garland` | 扩展款 | 顶部白粉笔弧形彩灯串 + 红金绿奶白微光灯泡 + `warm winter` | 花束人像、室内/夜景、日常照 |
| 14 | `ribbon_bow` | 扩展款 | 干蜡笔红/奶白手绘蝴蝶结 + 白粉笔雪花星芒 + `cozy december` | 花束、近景人像、静物照 |

---

## 目录结构

```text
christmas-doodle/
├── SKILL.md                             # Code-First Hybrid 主规则、分流逻辑与多图防撞款
├── README.md                            # 仓库说明与快速开始
├── requirements.txt                     # Python 依赖（Pillow / numpy / opencv / onnxruntime）
├── LICENSE                              # MIT 开源许可证
├── assets/
│   ├── round-felt.png                   # 02 实拍红毛毡圆窗透明前景素材 (RGBA)
│   └── tree-felt.png                    # 05 实拍绿毛毡树窗透明前景素材 (RGBA)
├── fonts/                               # 精选英文手写体与开源字体协议
├── references/
│   ├── overlay.md                       # Track A 确定性渲染 + 可选物理抓握混合指南
│   ├── windows.md                       # 02 红圆窗鱼眼与 05 绿树窗广角指南
│   ├── portrait.md                      # Track B 大头照两步混合（干净胶片底片 + Python 涂鸦）
│   └── 01..09-*.png                     # 9 款视觉参考样片
└── scripts/
    ├── make_doodle.py                   # 12 套稳定模板主渲染脚本
    ├── doodlekit.py                     # 干蜡笔/粉笔/扁平贴纸笔刷 + 广角光学畸变 + 毛毡合成
    ├── segment.py                       # U²-Net-p 前景主体分割
    ├── restore_original.py              # 跨平台原片像素保护脚本（支持 image_gen 混合提取）
    ├── selftest.py                      # 自动化全量自测
    ├── place.swift                      # macOS 原生可选辅助脚本（保留兼容）
    ├── u2netp.onnx                      # 内置轻量人像/主体分割模型
    └── face_detection_yunet_2023mar.onnx# 内置轻量人脸检测模型
```

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源。
