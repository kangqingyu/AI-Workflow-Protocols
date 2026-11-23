# HLC 混合逻辑时钟、2P-Set 永久删除台账与代际屏障

本文档定义跨设备离线同步中最核心的三项一致性原语：因果全序时钟（`HLC`）、防跨年离线编辑复活的永久删除台账（`DeletionLedger` 2P-Set），以及防全量删除后离线旧数据回灌的数据集代际屏障（`dataEpoch`）。

---

## 1. HLC（Hybrid Logical Clock）混合逻辑时钟

### 为什么不能只用设备 `Date()`（墙钟）做 LWW？

双设备离线或用户手动调快/调慢某台设备系统时间时，单纯比较 `updatedAt: Date` 会导致：
- 时钟偏慢设备的最新修改被旧值静默吞掉；
- 刚在设备 A 显式恢复的对象，因设备 B 曾留下过一个未来时间戳的墓碑而再次被误判为已删除。

### 标准编码格式（字典序 == 因果逻辑全序）

将 `HLC` 格式化为定长、可直接用字符串 `<` / `>`（包括在 SQLite 排序中）比较的紧凑文本：

```text
<15位零填充物理毫秒戳>-<4位十六进制逻辑计数器>-<本机稳定nodeID>
示例：001795341205123-0000-8f3c2a1b9e04
```

- **本机事件 `tick(now:)`**：
  - `nowMillis = max(0, millis(now))`
  - 若 `nowMillis > latest.physicalMillis`：`physicalMillis = nowMillis, counter = 0`
  - 否则（同毫秒并发或本机时钟回拨）：`physicalMillis = latest.physicalMillis, counter = latest.counter + 1`
- **远端合入 / 显式恢复事件 `observe(remote, now:)`**：
  - 先推进内部水位至 `max(latest, remote, nowMillis)`，随后下一次写入 `tick` 必定产出严格大于本地历史与远端因果前驱的 `HLC`！
- **持久化**：将本机首次随机生成的 `nodeID` 与最新 `latestHLCRaw` 存入本机库 `LocalSyncMetadataEntity`，冷启动恢复水位，确保跨进程重启永不回退。

---

## 2. 2P-Set 永久删除台账（`DeletionLedgerEntity`）：彻底终结“僵尸复活”

### 问题场景

设备 A 删除了记录 `R1`；设备 B 处于飞行模式（甚至系统时间被调到了 `+400 天` 后），在毫不知情的情况下编辑了 `R1` 的备注并保存，随后设备 B 联网同步。若按普通时间戳 LWW，`R1` 会在所有设备上“诈尸复活”。

### 2P-Set（双阶段单调集合）合并律

在主同步库建立**永久保留、不做 TTL 过期清理**的 `DeletionLedgerEntity`：
- 字段：`dataEpoch: Int64`、`entityKindRaw: String`、`entityKeyRaw: String`、`deletedHLC: String?`、`restoredHLC: String?`
- **多副本收敛合并律**（交换、结合、幂等 CRDT）：
  - `merged.deletedHLC = max(a.deletedHLC, b.deletedHLC)`
  - `merged.restoredHLC = max(a.restoredHLC, b.restoredHLC)`
- **存活/删除唯一判据**：
  - 当且仅当 `deletedHLC != nil && (restoredHLC == nil || deletedHLC! >= restoredHLC!)` 时，实体处于**已删除态**！

### 三条关键铁律

1. **普通 `save` 绝不写 `restoredHLC`**：
   - 任何设备的创建与编辑只更新业务表行的 `revisionHLC`，**绝不触碰 `DeletionLedgerEntity.restoredHLC`**。
   - 因此，哪怕离线编辑设备的墙钟比删除操作晚 `+400 天`，台账中 `deletedHLC != nil && restoredHLC == nil` 依然成立，`SyncRepairService` 会无条件将该离线编辑行压回 `isDeletedFlag = true`！
2. **唯有会话撤销期内的显式 `restore` 才允许写 `restoredHLC`**：
   - 执行显式恢复时，必须**同时对台账已有的 `deletedHLC`、`restoredHLC` 以及目标业务行自身的 `entity.revisionHLC` 调用 `clock.observe(...)`**，再 `clock.tick()` 生成严格更大的 `newRestoreHLC` 写入 `restoredHLC` 与 `entity.revisionHLC`！
   - *避坑警示*：若漏掉观测业务行自身的 `+400d` `entity.revisionHLC`，恢复后的正常时间 HLC 会在后续修复选主时输给之前被压制的未来墓碑副本！
3. **双向对齐 `isDeletedFlag`**：
   - `SyncRepairService` 对照收敛后的台账快照：台账判已删而 `isDeletedFlag == false` 时置 `true`；台账判已显式恢复（`restoredHLC > deletedHLC`）而 `isDeletedFlag == true` 时置 `false`。

---

## 3. 数据集代际契约（`dataEpoch`）：防「删除全部数据」后离线旧数据回灌

### 问题场景

设备 A 执行「删除全部数据」；长期离线的设备 B 随后重新联网，其本地积压的旧记录与 `NSPersistentCloudKitContainer` 镜像队列若直接同步回云端，会把已清空的账号重新灌满脏数据。

### 双通道控制面 + 业务表代际隔离

1. **控制面永不删除、只增不减**：
   - 主同步库保留 `DatasetEpochControlEntity(epoch: Int64, resetID: UUID)`（**明确排除在业务表清空范围外！**）；
   - 同时写入 `NSUbiquitousKeyValueStore` 的 `"control.dataEpoch"` 与 `"control.dataResetID"`（同样在清空 KVS 业务键时明确保留！），并在本机 App Group 缓存 `control-epoch.json`。
   - 当前活跃代次定义为：`activeEpoch = max(1, localEpoch, kvsEpoch, max(DatasetEpochControlEntity.epoch))`。
2. **所有同步业务表均携带 `dataEpoch: Int64`（默认 `1`，作为复合索引首列）**：
   - 一切业务读写 `#Predicate` 强制限定 `$0.dataEpoch == activeEpoch`。
3. **发起端协议（`DataStoreResetting.resetAllData()`）**：
   - **Step 0（必须最先执行）**：计算 `newEpoch = currentActiveEpoch() + 1`，同步写入 `DatasetEpochControlEntity`、KVS `"control.dataEpoch"` 与本机水位，并清空内存撤销窗口与专注会话缓存；
   - **Step 1..N（按序隔离执行各清理步骤）**：依次清理主库 `dataEpoch < newEpoch` 的全部业务行、已读记录、本机专注会话、媒体文件缓存、业务 KVS 等；**某一步抛错只记入 `failed` 数组并打脱敏日志，绝不中断其余步骤**，支持界面向用户汇报失败项并幂等重试。
4. **接收端 / 离线重连端自动清场**：
   - 离线设备重连收到 KVS 通知或 CloudKit 导入 `DatasetEpochControlEntity` 后，`reconcileAndPurgeStaleData()` 检测到 `activeEpoch > localDataEpoch`，立即在单事务内物理清除所有 `dataEpoch < activeEpoch` 的本地旧数据并清空本机设置/会话/媒体缓存，随后重置 `historyTokenData = nil`；
   - 即便某台离线设备在感知新代次前抢先上传了若干 `dataEpoch == 1` 的旧记录，在线设备因过滤 `$0.dataEpoch == 2` 对其**零可见**，且后台修复任务会将其静默物理删除。
