# 持久化历史增量修复管线与跨双库三步协调提交

本文档详述 `SyncRepairService` 基于 iOS 18 `HistoryDescriptor<DefaultHistoryTransaction>` 的 8 步幂等收敛流程，以及当业务操作同时跨越 CloudKit 主同步库与 App Group 本机库时的无半截状态提交协议。

---

## 1. 基于 `DefaultHistoryToken` 的增量同步修复（`SyncRepairService`）

由于 CloudKit 禁止 `@Attribute(.unique)`，双设备离线并发初始化种子、创建同模板实体或编辑同一业务主键时，本地 SQLite 中会合法并存多条业务主键相同的 `@Model` 行。`SyncRepairService` 负责在后台串行 `actor` 中将其确定性收敛为唯一权威状态。

### 增量水位短路机制（iOS 18+ 原生 API）

```swift
var descriptor = HistoryDescriptor<DefaultHistoryTransaction>()
if let previousTokenData, !previousTokenData.isEmpty {
    let lastToken = try JSONDecoder().decode(DefaultHistoryToken.self, from: previousTokenData)
    descriptor.predicate = #Predicate { $0.token > lastToken }
}
let transactions = try syncedContext.fetchHistory(descriptor)
if transactions.isEmpty && !forceFullScan {
    return // O(1) 快速短路，零业务表扫描开销
}
```

- 修复过程若自身产生了去重/清理提交（`syncedContext.hasChanges`），必须在 `syncedContext.save()` **之后**再次读取最新 `DefaultHistoryToken` 存入 `LocalSyncMetadataEntity.historyTokenData`，避免下一轮通知把修复器自己的提交当成新外部事务重复全扫。
- 纯内存测试容器（`isStoredInMemoryOnly: true`）不支持持久化历史事务时，`catch` 分支优雅回退至幂等全表扫描。

### 8 步确定性收敛顺序（严格幂等、可重入）

1. **`dataEpoch` 代际屏障与旧代次清除**：对齐 KVS 与 `DatasetEpochControlEntity` 最大代次，清除所有 `dataEpoch < activeEpoch` 的晚到行。
2. **远端 HLC 水位观测**：扫描当前代次远端行的最高 `revisionHLC` / `deletedHLC` / `restoredHLC` 并调用 `clock.observe(...)`，确保后续本机写入严格因果递增。
3. **2P-Set 永久删除台账合并**：同 `(entityKindRaw, entityKeyRaw)` 多行合并为 `(maxDeletedHLC, maxRestoredHLC)` 单行，生成内存 `LedgerConvergenceSnapshot`。
4. **同业务主键多副本确定性选主**：
   - **第一优先级（`D24` 种子定制优先）**：`!isSeed` 永远胜过 `isSeed`！首启自动插入的默认用户/内置度量/默认设置一律标 `isSeed = true`；用户一旦编辑即置 `isSeed = false`。这保证后买的新设备离线首启绝不会冲掉老设备已定制的数据。
   - **第二优先级**：`revisionHLC` 字典序较大者胜出；仍相同时按 `mutationID.uuidString` 决胜，保证所有设备选出同一胜方。
   - **组级 / 字段级无损合并**：对携带 `groupRevisionsData` 或 `fieldRevisionsData` 的非种子多副本（如 `RecordEntity`、`AchievementDefinitionEntity`、`SyncedSettingsEntity`），逐个原子组/字段取最高 HLC 的载荷合成到胜方行上，再物理删除败方重复行。
5. **同 `templateID` 跨设备模板收敛与外键重绑**：
   - 双设备首次离线从同一内置模板各自创建了不同随机 UUID 的事项/规则时，按 `(!isSeed, revisionHLC, id)` 选出唯一胜方，**在同一数据库事务内**将指向败方 UUID 的全部子表（记录、计划、分段、暂停、规则）外键重绑至胜方 UUID（含同步更新字符串索引键），随后移除败方行。用户自建（`templateID == nil`）对象互不影响。
6. **子表专有收敛律**：
   - 生效日分段表：不同生效日全部保留，同生效日按 `revisionHLC` LWW；
   - 只追加流水表（如暂停流水）：按 `entryID` 天然取并集；
   - 单调已读表（如 `UnlockSeen`）：同键多行永远取 **`min(seenAt)`**（最早已读时刻）。
7. **标量索引列单向重算与删除压制双向对齐**：对合并后的业务行重算标量索引列，并按 `LedgerConvergenceSnapshot` 强制压制已删行（`isDeletedFlag = true`）或放行显式恢复行（`isDeletedFlag = false`）。
8. **媒体 SHA-256 校验与延迟孤儿回收**：校验已下载 `MediaAssetEntity` 的 SHA-256 更新本机三态；仅对**已退出当前会话撤销期**且无任何存活记录引用的候选媒体，同步删除主库 `MediaAssetEntity`、本机 `LocalMediaStatusEntity` 及本地磁盘缓存文件。

---

## 2. 远端乱序分批导入孤儿保护（快照组装层）

CloudKit 大批量同步时不保证“父表 `Activity` 先于子表 `Record` 到达”。若界面派生引擎对缺失父实体的子记录直接报错，用户首启同步中途会看到整页报错闪烁。

**精准判据（基于 HLC `nodeID` 区分“远端未到达”与“本机悬空错误”）**：
- 解析子行 `HLC(rawValue: row.revisionHLC)?.nodeID`：
  - 若 `nodeID != localNodeID`（确系远端同步行），且所引用的父实体当前不在存活表、也**不在 `DeletionLedgerEntity`** 中 → 判定为**远端分批导入未就绪子行**，在本次派生快照中暂缓暴露并打 `Log.sync.debug` 标记，待下一批父实体到达后自动显现；
  - 若 `nodeID == localNodeID`（本机写入的非法悬空引用）或父实体确已删除 → 原样交给引擎按契约报错，绝不掩盖本地逻辑 Bug。
- **图谱/网状多级依赖扩展（如 `Graph → Node → Edge`）**：对同时引用多个前置实体的边表（如 `Edge` 依赖 `graphID`、`sourceNodeID`、`targetNodeID`），快照组装层除检查父图谱外，还须同步校验两端节点均已到达存活表且未进入 `DeletionLedgerEntity`；若仅为远端分批乱序导致节点尚未落地，暂缓暴露该边待下一批次到齐自动显现，彻底杜绝半截连线或渲染异常。

---

## 3. 跨主同步库与本机库的三步协调提交协议（Write-Ahead Intent）

当一次用户保存（如同时修改同步的“周起始日”与本机专属的“隐藏系统日历集合”）跨越两个独立 SQLite `ModelContainer` 时，无法共享单个 SQLite 事务。采用**以主同步库 `commitMutationID` 为唯一原子提交决策点**的三步协议：

```text
Step 1 [Local.store]  写入 PendingCoordinationEntity(commitMutationID = M, delta)
                      ├─ 失败 → 两库均未改动，直接抛错
                      ▼
Step 2 [Synced.store] 单事务提交 SyncedSettingsEntity(lastMutationID = M) + 关联表
                      ├─ 失败 → 主库回滚 + 清理 Step 1 挂起行，两库零副作用抛错
                      ▼  (★ 唯一原子提交点已持久化达成！)
Step 3 [Local.store]  将 delta 兑现进 LocalSettingsEntity 并删除 PendingCoordinationEntity(M)
                      └─ 若遭遇断电/崩溃/磁盘满：保留挂起行 M；
                         后续任何读取检测到 Local 存在 M 且 Synced 已提交 M 时，
                         读路径立即内存投影 delta（彻底消除半套生效中间态），并在后台幂等补做销账！
```

### 必备故障注入单测（4 项全覆盖）

通过 `PersistenceFaultInjector` 在本地磁盘双库上逐一注入故障断言：
1. `Step 1` 抛 `storageFull` → 两库与挂起表 `count == 0`；
2. `Step 2` 抛 `unavailable` → 自动清理挂起表，`Synced` 与 `Local` 完全保持更新前原值；
3. `Step 3` 抛 `storageFull` → `pendingCount == 1`，但读取接口经投影已立即返回完整新值（零半截状态）；
4. 清除故障并模拟冷启动重建栈 → 启动/首读自愈逻辑自动把挂起意图刷入 `LocalSettingsEntity`，`pendingCount` 归零。

### `@Observable` 外观/设置桥接防“乒乓同步风暴”守卫

将既有由 `@Observable` 单例驱动的外观/主题/偏好设置接入双库 2PC 时，若未做回环隔离，极易形成跨机死循环：`远端 CloudKit 导入 → 应用到 UI 单例 → 触发 setter 回调 → 再次发起 2PC 写入并推进 HLC → 触发新一轮上传`。桥接层必须同时具备两道护栏：

1. **重入锁（`isApplyingSyncedSnapshot`）**：将 `Synced.store` + `Local.store` 融合快照回填至 `@Observable` 单例期间置位守卫，期间所有本地变更回调一律忽略；
2. **值语义差值短路（`Equatable`）**：仅当新快照与 `lastAppliedSnapshot` 存在真实字段差异时才进入 2PC 提交，避免冷启水合或无实质变更的 UI 刷新制造空 HLC 写入与无意义 CloudKit 上传。
