# iPhone Duo 硬件尺寸、安全区与 iOS 27.1+ API 速查

> 数据源自 Apple 官方发布规格、iOS/iPadOS 27 Design Resources 及 iOS 27.2 SDK 校验结果。
> **严禁在布局代码中硬编码任何像素/点数值**——仅用于心算溢出版面、准备设计稿与校验模拟器输出。

---

## 1. 屏幕与尺寸规格

| 指标 | 外屏（折叠态 Outer） | 内屏（展开态 Inner） | 内屏单侧半屏 |
|---|---|---|---|
| 对角线 | 5.4 in（5.36 in 矩形） | 7.6 in（7.58 in 矩形） | — |
| 逻辑点（pt，自然持握） | **466 × 678 pt**（竖屏） | **951 × 669 pt**（横屏） | **475.5 × 669 pt**（竖屏） |
| 物理像素（px） | **1398 × 2034 px**（460 ppi，精确 3×） | **2670 × 1878 px**（430 ppi） | ≈ 1335 × 1878 px |
| App Store 截图尺寸 | **1398 × 2034 px** / **2034 × 1398 px** | **2007 × 2853 px** / **2853 × 2007 px** | — |
| Size Class | 竖屏 `compact × regular`；横屏 `compact × compact` | 任意方向均为 **`regular × regular`** | — |
| 中轴折痕位置 | 无 | **475.5 pt**（951 pt 正中） | — |

### 关键硬件差异（容易踩坑）
- **生物识别**：侧边电源键 **Touch ID**，**无 Face ID**。涉及生物识别文案/图标时必须检查 `LAContext.biometryType`。
- **深度传感**：**无 LiDAR**。依赖 RoomPlan / 深度图的功能需要降级路径。
- **双前置摄像头**：外屏常规前置（最高 4K@120fps，常驻右上角遮挡区并可扩展为纵向灵动岛）+ 内屏屏下前置（最高 1080p@60fps，仅激活拍摄时出现遮挡区）。
- **方向行为**：外屏遵循 App 声明的方向；**内屏不遵守 `UISupportedInterfaceOrientations` 锁定，始终随姿态自由旋转**。

---

## 2. 安全区与垂直栏 Token（用于快速心算是否溢出）

| 机身状态 | Top | Bottom | Leading | Trailing | 安全内容区（pt） | 栏轴向 |
|---|---|---|---|---|---|---|
| 外屏竖屏（Outer Portrait） | 0 | 0 | 0 | **84** | **382 × 678** | 右侧垂直栏 |
| 外屏横屏（Outer Landscape） | 0 | 0 | 0 | **84**（靠镜头侧） | **594 × 466** | 右侧垂直栏 |
| 内屏横屏（平展 / Book） | 0 | 0 | 0 | **84** | **867 × 669** | 右侧垂直栏 |
| 内屏竖屏（平展 / Tabletop） | **84** | **95** | 0 | 0 | **669 × 772** | **唯一恢复顶部/底部横向栏的姿态** |

- **Split View（50/50 分屏）**：垂直栏位于**外侧边缘**——左侧 App 的垂直栏在 **leading** 侧，右侧 App 的垂直栏在 **trailing** 侧。**绝对不可假设 Safe Area 左右对称！**
- **垂直栏自上而下顺序**：返回/关闭（`.cancellationAction`）→ 置顶主操作（`.topBarPinnedTrailing`）→ 其余 Toolbar 分组 → Tab Bar（底部对齐）。空间紧张时从下往上自动收纳进系统溢出菜单。
- **标准布局边距**：双屏均为 `20 pt`；推荐触摸目标 `44 × 44 pt`（最小 `28 × 28 pt`）。

---

## 3. SDK-Verified iOS 27.0 / 27.1+ 核心 API 速查

> 若 App 的 `IPHONEOS_DEPLOYMENT_TARGET < 27.0`（如 iOS 18.0），使用下列新 API 必须加 `if #available(iOS 27, *)` 或 `if #available(iOS 27.1, *)` 保护。

### 3.1 垂直栏与工具栏（SwiftUI / UIKit）

| 用途 | SwiftUI | UIKit | 最低版本 |
|---|---|---|---|
| 标题 + 图标标准项 | `Label(title, systemImage:)` | `UIBarButtonItem(title:image:...)` | iOS 17+ |
| 置顶尾部主操作（不溢出） | `ToolbarItem(placement: .topBarPinnedTrailing)` | `pinnedTrailingGroup` | iOS 27.0 |
| 溢出优先级 | `.visibilityPriority(.high / .low / .automatic)` | `UIBarButtonItemVisibilityPriority` | iOS 27.0 |
| 系统溢出菜单收纳 | `ToolbarOverflowMenu { ... }` | `navigationItem.additionalOverflowItems` | iOS 27.0 |
| 强制横/纵轴行为 | `.axisBehavior(_:)`（`ToolbarItemAxisBehavior`） | `UIBarButtonItem.axisBehavior` | iOS 27.1 |
| 查询垂直栏偏好边 | `@Environment(\.toolbarVerticalEdge)`（`HorizontalEdge?`） | `traitCollection.verticalBarEdge`（`UIVerticalBarEdge`） | iOS 27.1 |
| 关闭某页面垂直栏（慎用） | `toolbarVerticalBehavior` | `preferredVerticalBarBehavior` | iOS 27.1 |
| Tab Bar 内屏侧边栏模式 | `.tabViewStyle(.sidebarAdaptable)` / preferred placement `.sidebar` | `UITabBarController` sidebar placement | iOS 18+/27.1 |

> ⚠ `toolbarVerticalEdge` / `verticalBarEdge` 表示系统在当前上下文中**偏好**放置垂直栏的一侧（不代表此刻一定显示了垂直栏），用于在自定义侧边控件时与系统保持对齐。

### 3.2 保留区域（Reserved Regions — 避开折痕与屏下摄像头，iOS 27.1）

```swift
// SwiftUI (GeometryProxy)
let folds = proxy.reservedRegions(
    kind: .division,                 // .division = 折痕; .occlusion = 摄像头/灵动岛/窗口控件
    options: [.includeInactive],     // 默认仅返回 active；加 .includeInactive 可提前预留折痕位
    layoutDirectionBehavior: .mirrors // RTL 自动镜像；需物理坐标时传 .fixed
)
```

- `region.frame` **已包含 `region.margins`（交互避让边距）**，不要重复叠加 `margins`。
- 仅在自定义手动定位控件时才需要直接查询 `reservedRegions`；标准容器（`NavigationStack`、`NavigationSplitView`、`TabView`、Sheet、Alert、Popover、Menu）已原生自带折痕避让。

### 3.3 双视图编排容器（Arrangements，iOS 27.1）

- **SwiftUI**：`ArrangementView(primary:secondary:)` + `.arrangementViewStyle(.split)` 或 `.overlay`
  - `.split`：横屏左右分栏、竖屏上下分栏（主/辅互补视图，如画布 + 检查器）。外屏横屏无法分栏时仅保留 `primary`。
  - `.overlay`：平展时 `primary` 叠在 `secondary` 上；半折时自动拆开，`secondary` 在左/上，`primary` 在右/下（更靠拇指侧）。
- **禁止嵌套**：不要把 `NavigationSplitView` / `TabView` 放进 `ArrangementView`，也不要把 `ArrangementView` 放进 `ScrollView` / `List`。

### 3.4 铰链交互与多窗口场景（iOS 27.1）

- **SwiftUI**：`.onHingeChange(isEnabled: true) { oldCtx, newCtx in ... }`
  - `newCtx.hinge == nil` 表示非折叠设备（必须安全降级）。
  - `DeviceHinge.Status` 是 **struct**（`.closed` / `.partiallyOpen` / `.fullyOpen`），`switch` 需要 `default`。
  - **铁律**：铰链角度只用于**连续交互动效**（如视差、揭幕动画），**严禁用来做布局计算**（布局交给 Size Class、`ArrangementView` 与 `ReservedRegion`）。
- **多窗口限制**：外屏**不能创建新窗口**（仅内屏可用），请求新 Scene 必须处理失败回调，或使用会自动隐藏的 `UIWindowSceneActivation`。
- **外屏相机副屏**：SwiftUI 用 `.sceneAccessory { CameraCaptureAccessory(isEnabled:) { ... } }`；UIKit 用 `UISceneAccessory.cameraCapture(sceneConfiguration:userInfo:)`。
