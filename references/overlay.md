# Track A · 原照手绘（确定性 Python 渲染为主 + 可选物理抓握混合）

## 默认主路径：Python 引擎直接出片（100% 保留原片像素）

对半身、全身、蹲坐、侧身、合影、宠物、穿搭和静物照，**直接调用 `scripts/make_doodle.py`**，不要走纯生图重绘：

```bash
# 全身/大半身站姿：背后绿松枝 + 3D 红绳 + 头顶连笔黄星
python scripts/make_doodle.py photo.jpg out.png --look tree_star --no-spec

# 全身/露腿站姿：贴身 3D 绿蜡笔螺旋树 + 实心黄星 + 彩色星芒
python scripts/make_doodle.py photo.jpg out.png --look ribbon_tree --no-spec

# 掌心绿礼盒 + 3D 绕线（可用 --anchor 精准落到伸出的手掌位置）
python scripts/make_doodle.py photo.jpg out.png --look gift_spiral --anchor 0.64,0.48 --no-spec

# 递红礼盒（--variant stars 星星款 / --variant eyes 大眼萌款）
python scripts/make_doodle.py photo.jpg out.png --look palm_gift --variant eyes --anchor 0.28,0.58 --no-spec

# 圣诞大口袋（自动向最宽一侧展开，也可用 --side left|right 和 --anchor 锁定肩/手起点）
python scripts/make_doodle.py photo.jpg out.png --look santa_sack --side right --no-spec

# 上方留白写粗红干蜡笔 MERRY / CHRISTMAS（头顶自动压过下排笔画）
python scripts/make_doodle.py photo.jpg out.png --look lettering --no-spec

# 三层远近彩点（近处大点裁边，远处小点被人物遮挡）
python scripts/make_doodle.py photo.jpg out.png --look confetti --no-spec
```

### 为什么优先走 Python？
1. **绝对保真**：除涂鸦笔画落点外，人脸、发丝、手指、衣服印字与背景像素零改动。
2. **稳定 3D 前后遮挡**：内置 `u2netp.onnx` 按高度逐段量取主体实际轮廓（`_mask_band`），绕线与松枝自动贴身收放，前弧跨衣裤、后弧隐身背。
3. **精准定位**：若画面有明确伸手/包带落点，先跑 `--grid /tmp/grid.png` 看清坐标，再把 `--anchor x,y` 传给 `make_doodle.py` 即可 1 秒落准。

---

## 可选混合增强 / 无 Python 沙盒降级：生图编辑 + 跨平台原片保护

仅在以下两种情况才调用 `image_gen` 直接在原照上手绘：
1. 用户明确要求**真实手指物理压住礼盒底边 / 真实手握口袋结**等需要改写局部遮挡关系的交互；
2. 当前环境完全没有 Python 沙盒。

### 生图约束要点
> 在输入照片的原机位、原画幅上只增加圣诞手绘。五官、年龄感、眼神、头发、眼镜、姿态、手指、衣着、衣服文字、背景物件、招牌和光照都沿用原片。保留原有清晰度和肤质，不重拍或美颜。用不规则的干蜡笔画，颜料饱和，留少量断纹。所有笔画按实际接触点、身体轴线、前后层次和相机透视组织，避免发光灯带、3D 立体玩具和统一贴纸白边。

### 跨平台原片保护（强烈推荐在生图编辑后运行）
若 `image_gen` 轻微改动了人脸、肤质或衣服印字，立即用内置跨平台脚本 `scripts/restore_original.py` 只提取新增涂鸦像素、无损恢复人脸与原背景（支持 Linux / macOS / Windows）：

```bash
python scripts/restore_original.py original.jpg ai_edit.png -o final.png
```

（macOS 上亦保留原 `scripts/place.swift` 可选使用。）
