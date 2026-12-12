# christmas-doodle（圣诞涂鸦写真 Skill）

用内置生图工具把人像照片做成具有真实空间透视关系的**圣诞手绘涂鸦照**、**红色圆窗鱼眼照**、**绿色圣诞树镂空广角照**，或以大头照作为身份参考生成**同一人的 35mm 圣诞胶片写真**。支持单张与多张批处理——多图先整组看图分配，逐张搭配不同主元素与互动方式，避免撞款。

---

## 三种处理方式（按原照构图自动选款）

1. **原照手绘（保留原片）** — 详见 [references/overlay.md](references/overlay.md)
   - 适合半身、全身、蹲坐、侧身或合影等有合适手势、轮廓或留白的照片。
   - 按原相机机位（俯拍/平视/仰拍）、身体轴线、接触点与前后遮挡关系设计干蜡笔涂鸦笔画，仅修改笔画覆盖处，保留原片人物五官、肤质、穿搭与环境。
   - 若生图模型轻微改动了人脸、衣服印字或背景细节，可在 macOS 上运行内置的 [scripts/place.swift](scripts/place.swift) 仅提取新增涂鸦或贴合透明层，将人脸与原背景像素无损保留。
2. **毛毡透视取景（02 红圆窗鱼眼 / 05 绿树窗广角）** — 详见 [references/windows.md](references/windows.md)
   - 适合在镂空开口中能看清脸部与手势的照片，搭配内置毛毡前景素材 [assets/round-felt.png](assets/round-felt.png) 与 [assets/tree-felt.png](assets/tree-felt.png)。
   - **02 红色圆窗**：约 13–15mm 超广角鱼眼近距离取景，人物略向圆孔探近，周边建筑/栏杆随桶形畸变自然外弯，近处红毛毡虚焦。
   - **05 绿色树形窗**：约 15–18mm 俯拍广角取景，突出靠近镜头的手与脸，身体向树干方向自然收小，树形剪口露出浅色绒纤维。
3. **大头照生成胶片写真** — 详见 [references/portrait.md](references/portrait.md)
   - 当输入仅包含头肩、脸占满画面或无法直接放置涂鸦互动时，以原照作为唯一人物身份参考，生成同一人的半身至全身 35mm 彩色胶片圣诞生活照，并叠加克制手绘元素（亦可结合毛毡广角取景）。

---

## 九款视觉参考

| 款式 | 样片 | 构图与空间互动 |
| --- | --- | --- |
| 01 树顶星 | [references/01-tree-star.png](references/01-tree-star.png) | 手臂举高时连笔黄星位于指尖上方，绿枝顺身体轴线在背后展开，细红绳部分绕到身前 |
| 02 红色圆窗 | [references/02-red-window.png](references/02-red-window.png) | 从近镜头红毛毡圆孔后探身，鱼眼弯曲周边环境，配白色蜡笔音符或掌心小雪花 |
| 03 掌心与绕线 | [references/03-gift-spiral.png](references/03-gift-spiral.png) | 小绿礼盒坐在掌面上，蜡笔线从盒边引出并沿身体前后穿行 |
| 04 彩点 | [references/04-confetti.png](references/04-confetti.png) | 蹲坐、合影或复杂动作周围疏落分布近大远小的红绿黄白蓝彩点，部分被人遮挡 |
| 05 绿色树形窗 | [references/05-felt-tree.png](references/05-felt-tree.png) | 绿色毛毡剪出圣诞树形透窗，借俯拍广角突出靠近镜头的手与脸 |
| 06 手写贺词 | [references/06-lettering.png](references/06-lettering.png) | 利用墙面、天空或地面分两行写粗蜡笔 `MERRY` / `CHRISTMAS`，随承载面透视倾斜 |
| 07 递礼物 | [references/07-palm-gift.png](references/07-palm-gift.png) | 沿伸出的手放置近大远小的红礼盒，盒底贴掌，近侧指尖压住盒沿 |
| 08 圣诞口袋 | [references/08-santa-sack.png](references/08-santa-sack.png) | 从握物手或提袋系出红线，袋口朝镜头展开，姜饼人、雪人、糖杖由远至近变大 |
| 09 螺旋树 | [references/09-ribbon-tree.png](references/09-ribbon-tree.png) | 适配侧弯或修长站姿，绿线绕身体轴线形成上窄下宽椭圆，后弧被挡、前弧跨过衣裤 |

---

## 原片保护脚本（macOS Swift）

在原照手绘模式下，当构图与姿态已对齐、需要严格锁死原图人脸与衣物细节时，可在技能目录调用 `scripts/place.swift`（依赖 macOS 原生 `CoreGraphics` / `ImageIO` / `Vision`，零第三方依赖）：

```bash
# 从构图对齐的生图结果中仅保留指定区域 (--only) 内的高彩度涂鸦笔画，并保护人脸/印字区域 (--keep)
# 坐标均为原片转正后左上角为原点的百分比 (0~100)
swift scripts/place.swift photo.png generated.png out.png \
  --ink --only 20,8,60,85 --keep 37,19,28,19

# 若包含明显亮于原背景的白色粉笔笔画，可加 --white
swift scripts/place.swift photo.png generated.png out.png \
  --ink --white --only 15,10,70,80 --keep 35,18,30,22

# 将独立透明 PNG 素材按 --box 等比缩放贴合，或加 --behind 利用 Vision 人像分割置于人物背后
swift scripts/place.swift photo.png sticker_rgba.png out.png \
  --box 42,48,18,18
```

---

## 目录结构

```text
christmas-doodle/
├── SKILL.md                 # Skill 主规则、选款逻辑、多图去重与验收清单
├── README.md                # 仓库说明文档
├── LICENSE                  # MIT 开源许可证
├── agents/
│   └── openai.yaml          # Agent 界面展示名称与默认提示词配置
├── assets/
│   ├── round-felt.png       # 02 红色圆窗无人物毛毡前景素材
│   └── tree-felt.png        # 05 绿色树形窗无人物毛毡前景素材
├── references/
│   ├── overlay.md           # 原照手绘透视规则与原片保护指南
│   ├── windows.md           # 02 红圆窗鱼眼与 05 绿树窗广角取景指南
│   ├── portrait.md          # 大头照生成 35mm 圣诞胶片写真指南
│   └── 01..09-*.png         # 9 款圣诞涂鸦构图与笔触参考样片
└── scripts/
    └── place.swift          # macOS 原生笔画提取、透明层贴合与人像前景保护脚本
```

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源。
