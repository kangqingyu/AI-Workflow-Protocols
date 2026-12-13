---
name: swiftdata-cloudkit-sync
description: iOS 18+ / Swift 6 基于 SwiftData + CloudKit 私有库的工业级离线优先持久化与跨设备同步架构指南。涵盖三区物理存储隔离（防 Widget 0xdead10cc 锁崩溃）、原子字段组单列编码防字段级混拼撕裂、HLC 混合逻辑时钟、2P-Set 永久删除台账（防跨年离线编辑复活）、dataEpoch 全量删除防回灌代际屏障、DefaultHistoryToken 增量去重修复、跨双库三步协调提交及 3万+ 记录亚百毫秒 SQLite 索引调优。当开发或评审需要支持 iCloud 数据同步的 Swift / SwiftUI / iOS / iPadOS / macOS 应用时使用。
---

# SwiftData + CloudKit 工业级数据同步架构

本技能将 `SwiftData + NSPersistentCloudKitContainer` 从“仅适合简单笔记 Demo”升级为**可承载复杂领域不变量、离线多端并发、全量重置防回灌与数万条记录亚百毫秒查询**的生产级底座。

---

## 阅读导航（按阶段加载参考文档）

1. **设计存储目录、Schema V1 与索引时**：必读 [Schema 建模、三区物理隔离与索引下推规范](references/schema-and-three-zone-isolation.md)
2. **实现时钟、软删除防复活与「删除全部数据」时**：必读 [HLC 逻辑时钟、2P-Set 永久删除台账与代际屏障](references/hlc-2pset-and-epoch-barrier.md)
3. **编写同步去重修复与跨双库原子更新时**：必读 [持久化历史增量修复与跨双库三步协调提交](references/sync-repair-and-cross-store-2pc.md)
4. **配置 Entitlements、上双真机联调或排查 `CKError` 时**：必读 [真机 CloudKit 排障宝典与 10 项双机探针](references/real-device-pitfalls-and-probe.md)
5. **直接复用核心代码骨架**：参考 [`examples/SyncPrimitivesTemplate.swift`](examples/SyncPrimitivesTemplate.swift) 与 [`examples/PersistenceEngineTemplate.swift`](examples/PersistenceEngineTemplate.swift)

---

## 核心架构七条铁律（不可违背）

### 1. 领域与平台严格解耦（MVVM + SOLID 依赖倒置）
- 领域层（`Domain` Package）只定义纯值类型（`Sendable`、`Equatable`、`Codable`）与 `async throws` Repository 协议；**严禁在 View 或 ViewModel 中直接出现 `@Query`、`@Model` 或 `ModelContext`**。
- 数据层（`Data` Package）内所有 `@Model` 实体、双向纯函数 `Mapper`、`PersistenceEngine` 与 `SyncRepairService` 一律声明为 `internal`，仅对外暴露组合门面（如 `AppDataStack`）与协议实现。
- 全部数据库读写收敛于脱离 `@MainActor` 的后台串行 `actor PersistenceEngine`，保证主线程零磁盘 I/O 阻塞。

### 2. 三区物理存储隔离（根除扩展进程 `0xdead10cc`）
- **开启 CloudKit 的主同步库**（`Synced.store`）固定放在主 App 私有 `Application Support/Persistence/` 目录，**绝不放进 App Group**，从物理路径杜绝 Widget Extension 挂载 CloudKit SQLite 触发后台文件锁强杀。
- **App Group 共享容器**内只放 `cloudKitDatabase: .none` 的本机独立库（`Local.store`：承载本机设置、进行中实时会话、媒体本机状态、跨库预写意图）以及供小组件只读的轻量 JSON 快照。
- 容器初始化严禁使用 `.automatic`，必须显式绑定 `.private("iCloud.<bundle-id>")`，并从首版起挂载 `VersionedSchema` + `SchemaMigrationPlan`。

### 3. 单 `Data` 原子字段组 + 独立追加子表（杜绝 `CKRecord` 跨列混拼撕裂）
- CloudKit 默认按列做 LWW 合并，裸露的关联标量列在双机并发编辑下**必然拼出非法中间态**。
- 强不变量字段组（如“时间 + 归属日”、“规则语义 + 语义修订 ID”）及有序/去重集合（参与人、标签、档位）必须整组 `Codable` 编码进单 `Data` 列，配合 `groupRevisionsData` 实现组级 HLC 无损合并；高频追加历史（如分段、暂停流水）拆为独立子表按 ID 并集收敛。
- 供 SQLite 查询的标量列（`localDayKey`、`activityKey` 等）只做从权威 `Data` 列的**单向派生**，并在同步修复后强制重算对齐。

### 4. HLC + 2P-Set 永久删除台账（终结跨年离线编辑“诈尸复活”）
- 放弃无保护物理删除与脆弱墙钟对比：主库维护永久保留的 `DeletionLedgerEntity(deletedHLC, restoredHLC)`。
- **普通 `save` 绝不写 `restoredHLC`**：只要 `deletedHLC >= restoredHLC`（或 `restoredHLC == nil`），哪怕离线设备系统时间快 400 天，晚到编辑也会被无条件压回 `isDeletedFlag = true`。
- **唯有显式撤销恢复（`restore`）才写 `restoredHLC`**：恢复前必须同时对台账 HLC 与目标行自身的 `revisionHLC` 执行 `clock.observe(...)` 再 `tick()`，确保因果递增压过一切历史墓碑。

### 5. `dataEpoch` 代际屏障（防「删除全部数据」后离线旧数据回灌）
- 主库 `DatasetEpochControlEntity` + `NSUbiquitousKeyValueStore("control.dataEpoch")` 双通道记录单调递增的活跃代次（清空业务数据时**严禁删除控制面键值与控制面表**）。
- 所有同步业务表携带 `dataEpoch: Int64` 作为复合 `#Index` 首列；`resetAllData()` 第一步先将 `dataEpoch + 1`，再按序执行各模块清理步骤（单步失败记入 `failed` 不中断后续步骤）。任何晚到的旧代次行对查询零可见并由修复器自动物理清除。

### 6. 基于 `DefaultHistoryToken` 的幂等同步修复（`!isSeed` 优先 + 模板重绑）
- 监听 `NSPersistentStoreRemoteChange` 与 `NSUbiquitousKeyValueStore.didChangeExternallyNotification`，利用 iOS 18 `HistoryDescriptor<DefaultHistoryTransaction>` 按本机持久化的 `DefaultHistoryToken` 增量短路扫描。
- 同业务主键去重时 **`!isSeed`（用户已定制）永远优先于 `isSeed`（首启默认种子）**；同非空 `templateID` 实体选主后在同一事务内重绑所有子表外键；大图拆入独立 `@Attribute(.externalStorage)` 表，在会话撤销期结束后再做孤儿资产与本地缓存物理回收。

### 7. 大数据量 SQLite 索引与真机配额红线
- **布尔等值铁律**：在 `#Predicate` 中**严禁写 `!$0.isDeletedFlag`**（CoreData 会译为 `NOT (ZISDELETEDFLAG = 1)` 不等式，直接截断复合 B-Tree 索引后续列！），**必须写 `$0.isDeletedFlag == false`**。
- **外键索引键类型**：高频复合 `#Index` 外键优先镜像为 `String`（`uuidString`）或 `Int`（`YYYYMMDD`），不在单个 `#Predicate` 中堆叠多重 `||` 析取；在串行 `PersistenceEngine` 内复用只读 `ModelContext` 并在每次写入/修复/重置后立即失效重建。
- **真机红线**：手写 `.entitlements` 必配 `aps-environment` + `remote-notification`；`SyncStatusProviding` 只被动监听 `eventChangedNotification` + 30s 缓存 `accountStatus()`，**严禁在回调中主动调 `allRecordZones()` 触发 `CKError 6/7` 限流**；国行真机自动化回归只覆盖安装、不 `uninstall` 以保留无线局域网授权。

---

## 标准三阶段落地工作流（推荐节奏）

1. **阶段 1（CP1 探针门禁，可选但复杂业务强推）**：
   - 先配妥 `.entitlements`（CloudKit + KVS + App Group + `aps-environment`）并在 CloudKit Console 确认容器 `Development` 就绪；
   - 若存在复杂领域冲突规则，用独立 `ProbeSynced.store` 在两台登录同一测试 Apple ID 的真机跑通 P1–P10 实测矩阵，确认无平台阻断后再删探针、Reset Development 环境。
2. **阶段 2（CP2 Schema V1 与控制面底座）**：
   - 落地 `AppSchemaV1` + `AppLocalSchemaV1` + `MigrationPlan`、三区物理路径、`HLCClock`、`DeletionLedgerSemantics`、`DatasetEpochCoordinator` 与 `DataStoreResetCoordinator`；
   - 编写 Schema 合规反射单测（零唯一约束、零 `.deny`、SQLite `CREATE INDEX` 核验）与重置容错单测。
3. **阶段 3（CP3 仓库、增量修复、跨库协调与压测）**：
   - 实现全套领域 Repository、Mapper、`SessionUndoState`、跨双库三步协调提交（含 Step 1/2/3 故障注入测试）与 `SyncRepairService`（含磁盘 `DefaultHistoryToken` 增量水位单测）；
   - 灌入万级代表性数据集在磁盘 SQLite 与 iOS Simulator 实测核心查询 `p95 < 100 ms` 且后台非主线程执行。

### 存量 App 改造补充守则
- **静态内置资产不入同步库**：App 内置只读内容（如预置书库、内置示例模板）保持只读本地加载，仅在用户新建或“复制编辑”后才写入主同步库 `Synced.store`，避免多端首启反复上传重复副本并浪费 CloudKit 配额。
- **既有本地文件幂等一次性迁移**：从旧手工 `CKDatabase` / JSON 文件切换时，在 `PersistenceEngine` 首次冷启动执行一次按稳定业务键去重的幂等迁入并持久化迁移完成标记，同时保留原导入导出格式作为离线灾备通道。
- **设置/主题桥接防乒乓回环**：若将既有 `@Observable` 主题或设置单例接入跨双库 2PC，必须配置 `isApplyingSyncedSnapshot` 重入锁与值语义 `Equatable` 差值短路，防止远端刷新再次触发写盘死循环（详见 `references/sync-repair-and-cross-store-2pc.md`）。
