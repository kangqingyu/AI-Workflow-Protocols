---
name: json-to-svg-ptt20261015
description: 根据 JSON 大纲生成 SVG 格式的 PPT 演示文稿。
---

# JSON 大纲转 SVG 演示文稿

## 核心约束

- 画布固定为 `viewBox="0 0 1280 720"`。
- 每个页面大纲 JSON 单独输出一页 `.svg` 文件；`outline-info.json` 是辅助元数据，不生成页面。
- 保持 JSON 中的正文文字与内容结构，避免添加额外解释；图片提示指令应转化为图片，不作为正文显示。
- **单行主标题原则（严禁重复渲染 `part_title`）**：正文页顶栏/左上角只渲染 `pages[0].title` 作为唯一主标题；`part_title` 仅作章节归组元数据（如跨页主题色映射），**严禁在主标题上方或旁边再输出一行 `part_title` 小字**（避免出现“第一行小字、第二行大字”的重复标题）。目录页同理，`table_of_contents.title`（如“目录”）全页只渲染一次。
- **默认采用「统一主题皮肤 + 5 种无框版式逐页动态混排」（去表盘方框模式）**：同一份演示文稿保持统一的主题配色与字体家族，但**每一页**根据 JSON 内容结构从 **① 杂志社论无框、② 瑞士极细顶线、③ 开放画布流线图、④ 非对称全出血分屏、⑤ 有机水彩漫射** 5 种无框骨架中动态选择最匹配的一种（相邻页原则上不重复，全篇 `0` 个描边 Bento 卡片框），彻底避免“表盘式方框分隔”；详细规则见 [无框动态混排规范](references/deboxed-dynamic-layouts.md)。仅当用户明确要求使用“Bento 卡片/方框网格”时，才启用传统 Bento Grid 卡片（卡片间距至少 `20px`）。
- 有图片要求时必须使用原文真实图片，并以 Base64 Data URI 内嵌；最终文件不得保留外部图片路径、未替换的占位符，也不得以手绘或文字占位替代原图。

## 执行流程与按需加载

所有规范路径均相对于本 `SKILL.md` 所在目录。

1. 读取页面大纲；若同目录存在 `outline-info.json`，核对各页的 `asset_refs` 与图片资源信息。
2. 根据用户指定的编号或名称匹配下方风格索引提取主题色板与字体；未指定时使用默认风格（若为人文/读书/通用主题，优先推荐风格四或风格九的温润暖纸色板）。指定风格无法匹配时先澄清，不擅自替换。
3. 生成前必须读取 [无框动态混排规范](references/deboxed-dynamic-layouts.md) 与选中风格的规范文件（仅加载这一种风格，提取其配色、字体与装饰母题，将其中的 Bento 卡片容器替换为 5 种无框版式动态混排；若用户指定只用某一种无框版式或明确要求传统 Bento 方框，按用户指令执行）。
4. 当某页 JSON 包含图片提示（如 `图片（使用附件中图片：xxx）`），或该页 `asset_refs` 非空时，必须读取并执行 [图片内嵌规范](references/image-embedding.md)。没有图片要求时跳过该文件。
5. 按大纲和已加载规范生成各页 SVG，交付前核对画布、文字、无框版式节奏、2D 文本防重叠边界和输出页数；有图片的页面同时完成图片内嵌校验。

已读取且仍在上下文中的规范可复用，无需逐页重读；需要恢复上下文时只补读当前任务所需规范。

## 风格索引

| 编号 | 名称 / 别名 | 规范文件 |
|---|---|---|
| 1 / 风格一 | Apple 暗黑毛玻璃风 / Dark Glassmorphism（默认） | [apple-dark-glass.md](styles/apple-dark-glass.md) |
| 2 / 风格二 | 圆角立体几何撞色 / Soft 3D Clay & Geometric Color-Blocking | [rounded-3d-colorblock.md](styles/rounded-3d-colorblock.md) |
| 3 / 风格三 | Teenage Engineering 精密工业机能风 / Industrial Retro-Tech | [te-industrial-retro.md](styles/te-industrial-retro.md) |
| 4 / 风格四 | 智性暖纸书卷风 / Warm Editorial Craft & Botanical Ink | [warm-editorial-craft.md](styles/warm-editorial-craft.md) |
| 5 / 风格五 | 新粗野主义瑞士波普风 / Neo-Brutalist Swiss Kinetic Grid | [neo-brutalist-swiss.md](styles/neo-brutalist-swiss.md) |
| 6 / 风格六 | VisionOS 极光珠光全息玻璃风 / VisionOS Iridescent Pearl & Holographic Prism | [visionos-aurora-pearl.md](styles/visionos-aurora-pearl.md) |
| 7 / 风格七 | 牛津学院与复古科学图谱风 / Oxford Collegiate & Monocle Infographics | [oxford-collegiate-atlas.md](styles/oxford-collegiate-atlas.md) |
| 8 / 风格八 | 神经多巴胺博弈与数字健康极简风 / Neuro-Balance & Digital Minimalism Lab | [neuro-dopamine-lab.md](styles/neuro-dopamine-lab.md) |
| 9 / 风格九 | 蔦屋书店森系呼吸感与现代策展书卷风 / Tsutaya & Kinfolk Mindful Reading Sanctuary | [tsutaya-kinfolk-sanctuary.md](styles/tsutaya-kinfolk-sanctuary.md) |
| 10 / 风格十 | 瑞士精密制表 × OmniFocus/Things 3 现代效能工作台风 / Swiss Horology & Zen Productivity Cockpit | [swiss-horology-gtd-cockpit.md](styles/swiss-horology-gtd-cockpit.md) |
| 11 / 风格十一 | HHKB 极客机械键帽 × macOS 效率启动器工作台风 / HHKB Tactile Keycap & macOS Power-User Workbench | [hhkb-macos-launcher-workbench.md](styles/hhkb-macos-launcher-workbench.md) |
| 12 / 风格十二 | 医学 3.0 生命体征仪表盘 × 北欧自然疗愈风 / Medicine 3.0 Longevity Biometrics & Mindful Sanctuary | [medicine3-longevity-biometrics.md](styles/medicine3-longevity-biometrics.md) |
| 13 / 风格十三 | Canyon × Rapha 破风车架几何工程蓝图 × 职业码表遥测风 / Canyon Aero Frame Geometry Blueprint & Rapha Peloton Telemetry | [canyon-aero-cycling-blueprint.md](styles/canyon-aero-cycling-blueprint.md) |
