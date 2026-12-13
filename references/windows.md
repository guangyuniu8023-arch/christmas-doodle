# 02 和 05 · 从毛毡开口向内拍（真实透视双模式）

`02 red_window`（红色圆窗鱼眼）与 `05 felt_tree`（绿色树形窗俯拍广角）的核心魅力在于**合理的 14–16mm 镜头透视感**，绝不能只是给一张平直贴脸照硬盖一个平面相框。

内置实拍高分辨率透明毛毡素材 [round-felt.png](../assets/round-felt.png) 与 [tree-felt.png](../assets/tree-felt.png)，按原照构图提供两种稳定管线：

---

## 方式一：本地光学广角透视 + 实拍透明毛毡（`--felt-mode composite`）

**适用**：原照本身是**半身至全身中景**（人物周围有一定环境、墙线、栏杆、树林或街景），且希望 100% 保留原片五官像素、零生图漂移。

`scripts/make_doodle.py` 会自动完成：
1. **14mm 强鱼眼桶形畸变（`red_window`）**：以圆孔中心为光轴，让周围立柱、墙缝、栏杆明显外弯，光轴中心的人物自然不拉伸。
2. **16mm 俯拍广角上宽下收透视（`felt_tree`）**：放大并突出靠前的头肩与抬手动作，让腰腿自然向底部圣诞树干方向收小，同时自动约束映射范围杜绝底部像素拉丝。
3. **自适应任意比例实拍毛毡合成**：外缘自动无缝延展，绝不裁切或复制镂空开口，并叠加毛毡厚度内阴影。
4. **孔内避脸粉笔点缀**：自动在开口暗部或留白处绘制白/红干粉笔音符、雪花或 `!!`。

```bash
# 02 红色圆窗鱼眼（本地光学畸变 + 实拍 round-felt.png + 孔内白粉笔音符雪花）
python scripts/make_doodle.py photo.jpg out_red.png --look red_window --felt-mode composite --no-spec

# 05 绿色树形窗广角（本地俯拍广角透视 + 实拍 tree-felt.png + 头侧粉笔 !!）
python scripts/make_doodle.py photo.jpg out_tree.png --look felt_tree --felt-mode composite --no-spec
```

---

## 方式二：Hybrid 真 3D 广角重拍 + Python 稳定素材收尾（推荐用于紧贴特写或需要人物探身/伸手穿窗）

当原照是**平视紧贴近景/大头照**，或希望获得只有 3D 相机重拍才能产生的**人物向镜头探身、近处手掌明显放大、下身远去收小、周边建筑强烈桶形弯曲**时，拆成两步避免生图画崩粉笔涂鸦：

### Step W1：生图模型只负责真实 14–16mm 镜头透视（严禁画任何涂鸦/符号/文字）
- 第一输入放用户本人原片，第二输入放对应的无人物毛毡素材（`assets/round-felt.png` 或 `assets/tree-felt.png`）。
- **红色圆窗鱼眼（无涂鸦底片）提示词**：
  > 图一是唯一人物和场景依据，图二只参考红毛毡材质与圆形开口。像朋友把镜头紧贴红毛毡圆孔，用约 13–15mm 超广角鱼眼镜头近距离拍到同一瞬间。人物微微向镜头探近，眼睛靠近光轴保持五官自然，周边墙面/栏杆/建筑直线随桶形畸变明显外弯，人与环境共用同一广角透视。前景红毛毡虚焦且有真实绒纤维与边缘厚度，人物清晰。**画面中不要画任何手绘涂鸦、音符、雪花或文字。**
- **绿色树形窗广角（无涂鸦底片）提示词**：
  > 图一提供唯一人物、服装、动作和场景，图二只参考绿毛毡纤维与圣诞树剪口。镜头紧贴绿色毛毡，从树形开口微俯拍，约 15–18mm 广角透视：离镜头最近的手和脸更大更突出，肩膀、腰、腿向树干方向自然收小，背景两侧线条呈可见弧度。树尖在发顶上方，翠绿毛毡前景柔焦并露浅色切口绒毛，焦点在眼睛。**画面中不要画任何涂鸦、感叹号或文字。**
- 将 Step W1 干净底片保存到 `/tmp/w1_felt.png` 并检查五官与透视是否自然。

### Step W2：Python 稳定叠加白粉笔涂鸦（或给无毛毡广角底片贴真实毛毡）
```bash
# 若 /tmp/w1_felt.png 已包含真实红/绿毛毡前景 -> 仅叠加稳定干净的孔内白粉笔音符/雪花或 !!
python scripts/make_doodle.py /tmp/w1_felt.png out_red.png  --look red_window --felt-mode accent_only --no-spec
python scripts/make_doodle.py /tmp/w1_felt.png out_tree.png --look felt_tree  --felt-mode accent_only --no-spec

# 若 /tmp/w1_wide.png 是无毛毡的干净鱼眼/广角底片 -> 不重复畸变，直接贴真实透明毛毡 + 粉笔点缀
python scripts/make_doodle.py /tmp/w1_wide.png out_red.png  --look red_window --felt-mode no_warp --no-spec
python scripts/make_doodle.py /tmp/w1_wide.png out_tree.png --look felt_tree  --felt-mode no_warp --no-spec
```
