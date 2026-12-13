---
name: iphone-duo-audit
description: >-
  跨 App 通用的 iPhone Duo（Apple 折叠屏 iPhone）一次性适配体检与修复指南。整合 Apple Xcode 27 官方
  app-resizability 规范与开源社区 iphone-duo-skills 最佳实践，覆盖 SDK Tier 判定、Info.plist 3 项硬性门禁、
  陈旧 API 静态扫描、84 pt 垂直栏与双屏/折痕布局审查、iPhone Duo 模拟器构建验收与 6 姿态实机清单。
  当需要检查或改造任意 iOS/SwiftUI/UIKit 工程以适配 iPhone Duo 时触发（仅做代码适配与体检，不涉及商店截图生成与上传）。
---

# iPhone Duo 一次性适配体检与改造规范

> **核心心法**：**iPhone Duo 不是一种新设备类型（Idiom），而是更宽的尺寸连续体。**
> 一切适配问题都源于代码假设了某个固定值（固定设备形态、固定方向、固定屏幕、固定宽度、对称 Safe Area）。修复方向永远一致：**不要写 `if isIPhoneDuo`，而是按 Size Class、容器可用空间与系统容器来响应。**

---

## 参考文档与自动化脚本（按需加载）

1. **一键静态预扫描脚本（必跑）**：[`scripts/scan_iphone_duo.py`](scripts/scan_iphone_duo.py)
   - 自动检测本机 Xcode SDK Tier、可用 `iPhone Duo` 模拟器、Apple 3 项 Info.plist 门禁、P0 陈旧 API 与 P1 垂直栏/布局风险，输出 `file:line` 清单。
2. **硬件尺寸、安全区 Token 与 iOS 27.1+ API 速查**：[`references/device-metrics-and-apis.md`](references/device-metrics-and-apis.md)
   - 外/内屏点与像素尺寸、84 pt 垂直栏安全区、`ReservedRegion`、`ArrangementView`、`onHingeChange`、`CameraCaptureAccessory` 等 SDK 校验签名。
3. **模拟器 6 姿态实测矩阵与 UI/设计审查清单**：[`references/visual-pose-checklist.md`](references/visual-pose-checklist.md)
   - Closed 竖/横、Open 平展、Book 半折、Tabletop 桌面、Split View 左/右半屏验收表、Sheet/Paywall/Onboarding 规范与 App Store Duo 徽章检查。

---

## 标准执行流程（6 步闭环）

### Phase 1：运行自动化预扫描脚本

对目标工程根目录执行静态体检脚本：

```bash
python3 <skill_dir>/scripts/scan_iphone_duo.py /path/to/AppRepo
```

脚本会直接给出：
1. **SDK 适配等级（Tier）**：
   - `iOS 26 SDK 及以下`：仅兼容框居中运行（内屏四周留黑边），需升级 Xcode。
   - `iOS 27.0 SDK`：内屏可扩展，但仍避让右侧状态栏区域。
   - **`iOS 27.1+ SDK`（目标档）**：全屏铺满双屏，系统导航栏/工具栏/Tab Bar 在外屏及内屏横屏自动切换为右侧 `84 pt` 垂直栏，解锁 `ReservedRegion` / `ArrangementView`。
2. **Apple 官方 3 项硬性门禁（只读检查，未通过则 App 无法缩放或提审被拒）**：
   - **Launch Screen**：必须声明 `UILaunchScreen` / `INFOPLIST_KEY_UILaunchScreen_Generation` / `UILaunchStoryboardName`，否则 iOS 27 提审触发 `ITMS-90870`。
   - **iPad 方向**：`UISupportedInterfaceOrientations~ipad`（或通用键）必须包含全部 4 个方向（或未显式限制）。
   - **全屏锁退出**：不应设置已废弃的 `UIRequiresFullScreen`（除非已显式规划 `UIRequiresFullScreenIgnoredStartingWithVersion`）；确认 `UIApplicationSupportsMultipleScenes` 配置符合预期。

> 若本机为 Xcode 27.1+，也可运行 `xcrun agent skills export <temp_dir>` 参考 Apple 官方随 Xcode 分发的 `app-resizability` 与 `swiftui-whats-new-27` 原始细则。

---

### Phase 2：排查 P0 硬性缺陷（陈旧共享状态 API）

逐条核对脚本命中的以下 API；**只要出现即属实打实的双屏/分屏缺陷，必须替换**：

| 禁用 / 陈旧模式 | 正确替代方式 |
|---|---|
| `UIScreen.main.bounds` | SwiftUI 用 `GeometryReader` / `onGeometryChange`；UIKit 用 `view.bounds` / `window.bounds` |
| `UIScreen.main.scale` | SwiftUI 用 `@Environment(\.displayScale)`；UIKit 用 `traitCollection.displayScale` |
| `UIWindow(frame: UIScreen.main.bounds)` | `UIWindow(windowScene:)` |
| `UIDevice.current.orientation` / `interfaceOrientation` / `statusBarOrientation` | 内屏**不遵守**方向锁定；改用容器 `width > height` 比较或 `horizontalSizeClass` / `verticalSizeClass` |
| `UIDevice.current.userInterfaceIdiom` (`== .pad` / `.phone`) | 改用 `horizontalSizeClass` 与可用空间（内屏 `horizontalSizeClass == .regular` 会命中 iPad 分支） |
| `topLayoutGuide` / `bottomLayoutGuide` / 对称安全区算术（如 `safeAreaInsets.left * 2`） | Safe Area 在 iPhone Duo 上**高度不对称**（84 pt 垂直栏只占一侧，且 Split View 会换边），必须逐边独立处理 |
| 硬编码 Face ID 或 LiDAR 假设 | iPhone Duo 使用**侧边键 Touch ID（无 Face ID）**且**无 LiDAR**；必须用 `LAContext.biometryType` 分支并提供降级方案 |

---

### Phase 3：人工语义审查 P1 高频体验坑（代码质量高的工程也容易中招）

即使 P0 全清零，高质量 SwiftUI 工程在升到 `iOS 27.1+ SDK` 后仍常踩以下 5 类坑，**必须逐页阅读核心 View 代码确认**：

1. **手写顶栏 / 底部栏 / 超高悬浮按钮条**
   - 审查 `.toolbar(.hidden, for: .navigationBar)` 搭配手写 `HStack` 顶栏，以及手写 `UIToolbar` / `UINavigationBar` / `UITabBar`。手写栏**无法参与** iPhone Duo 84 pt 垂直栏排版。
   - 审查画布/编辑器类的右侧垂直悬浮按钮列：外屏横屏安全高度仅 **`466 pt`**（叠加顶部栏或 PiP 后低于 `400 pt`），竖排超过 5–6 个按钮极易裁切，且会与系统右侧 `84 pt` 垂直栏形成“双竖栏”挤压。
   - **修复策略**：文档级操作迁入系统 `.toolbar`，画布悬浮条精简为高频视口控件（并在高度 `< 360 pt` 时自动改横排或折叠）。

2. **尺寸一次性缓存 / 折展后状态或视口错位**
   - 审查只在 `.onAppear` / `viewDidLoad` 读取一次 `geometry.size` 的画布、轮播、图表或自定义渲染视图：外屏（`382 × 678 pt`）展开到内屏（`867 × 669 pt`）是在**同一会话中动态缩放**，必须响应 `.onChange(of: geometry.size)`（重新 `zoomToFit` 或按新旧中心差保持焦点居中）。
   - 审查 `if horizontalSizeClass == .regular { ViewA() } else { ViewB() }`：结构分支切换会销毁局部 `@State`，重要进度/输入态必须留在 `@Observable` ViewModel 中，确保**状态跨折叠保留**。

3. **外屏横屏矮高度（`466 pt`）碰撞**
   - 审查只按宽度计算卡片高度（如 `height = cardWidth * 1.5`）的轮播、封面、Popover（`minHeight > 360`）或固定高度弹窗，必须同时受 `containerSize.height` 约束。

4. **`ToolbarItem` 缺少“标题 + 图标”双声明**
   - 在 iPhone Duo 垂直栏中，带图标的项可进入垂直轴，**纯文本项无法进入垂直轴**；而仅传 `Image(systemName:)` 的项进入溢出菜单和无障碍时会缺失文案。
   - **铁律**：所有 `ToolbarItem` 统一用 `Label(L10n..., systemImage: "...")`，关闭/取消用 `.cancellationAction`，确认用 `.confirmationAction`，主要操作用 `.primaryAction` / `.topBarTrailing`（替代已过时的 `.navigationBarLeading` / `.navigationBarTrailing`）。

5. **折痕区交互避让与网格列数**
   - 半折（Book Pose）时中轴折痕位于 `475.5 pt`。按钮、弹窗操作区、Paywall 价格与购买按钮禁止横跨折痕；网格在内屏优先偶数列表现更稳妥；连续滚动的列表/文档允许跨折痕。
   - 若涉及自定义定位悬浮控件必须主动避开折痕或屏下摄像头，再按需引入 iOS 27.1 `ReservedRegion` / `ArrangementView`（见 [`references/device-metrics-and-apis.md`](references/device-metrics-and-apis.md)）。

---

### Phase 4：在 `iPhone Duo` 模拟器编译与单测验收

1. 查找可用 `iPhone Duo` 模拟器 UDID：
   ```bash
   xcrun simctl list devices available | grep -i "iPhone Duo"
   ```
2. 执行构建与单元测试（优先验证 `iOS 27.1+` SDK 编译通过且无新增告警；**含 CloudKit / App Group 等 Entitlements 的 App 实机/模拟器启动验证时不要加 `CODE_SIGNING_ALLOWED=NO`**，否则会剥离 entitlements 导致初始化 `CKContainer` 崩溃）：
   ```bash
   xcodebuild -workspace <App>.xcworkspace -scheme <Scheme> \
     -destination 'platform=iOS Simulator,id=<DUO_UDID>' \
     build
   ```
3. 检查生成包内合并后的 `Info.plist`，确认 `DTPlatformVersion >= 27.1`、`UILaunchScreen`、`UIDeviceFamily` 与 `UISupportedInterfaceOrientations` 均正确生效。

---

### Phase 5：模拟器运行验证与姿态实测边界

- **诚实汇报静态检测边界**：姿态相关的视觉重叠、垂直栏自动折叠顺序、折痕点击手感无法仅靠静态代码分析 100% 保证。
- 启动 `iPhone Duo` 模拟器安装运行，按 [`references/visual-pose-checklist.md`](references/visual-pose-checklist.md) 逐项目测或截屏检查（外屏竖/横、内屏平展、Book 半折、Tabletop 桌面、Split View 左/右半屏）。
- **Xcode 27.2 双屏截屏参数**：iPhone Duo 模拟器有两块屏幕，`simctl` 必须显式指定 `--display`：
  - 外屏（`1398 × 2034`）：`xcrun simctl io <DUO_UDID> screenshot --display=1 outer.png`
  - 内屏（`2007 × 2853`）：`xcrun simctl io <DUO_UDID> screenshot --display=3 inner.png`
- 注：`xcrun simctl` **不支持**命令行折叠/展开机身（折叠态下内屏为黑屏）；自动化切换需 XCUITest `XCUIHinge`，手动测试在 Xcode Simulator / Device Hub 中拖动铰链滑块即可。

---

### Phase 6：标准体检报告输出格式

每次对新 App 执行本 Skill，最终必须按以下结构交付结论，做到**问题有 `file:line`、改法克制、边界透明**：

1. **基线总览表**：Xcode/SDK Tier、3 项 Apple 硬性门禁、模拟器编译与单测结果、P0 陈旧 API 命中数。
2. **问题分级清单**：
   - `🔴 P0（阻断/必改）`：陈旧 API、门禁缺失、崩坏布局（附 `file:line` 与精准替代）。
   - `🟠 P1（建议修复）`：手写栏未入垂直轴、矮屏溢出、折展视口失焦、`ToolbarItem` 缺 `Label`（附极简改法）。
   - `🟡 P2（可选打磨 / 实测确认项）`：奇数网格列、长语种窄屏拥挤、多窗口弹窗锚点、半折态瞬态提示条。
3. **待模拟器实测的 6 姿态清单**：明确指出哪些视觉项需拖动铰链滑块目测确认。
