# Schema 建模、三区物理隔离与索引下推规范

本文档提炼自 iOS 18+ `SwiftData + CloudKit` 私有库真机实证与 3.65 万条记录压测实战。

---

## 1. 三区物理存储拓扑（根除 Widget / Intent `0xdead10cc` 崩溃）

开启 CloudKit 同步的 SQLite 数据库在后台同步期间会持有文件锁。**如果将 CloudKit 主同步库放进 App Group 共享目录并由 Widget Extension 直接挂载，系统挂起进程时极易因持有 SQLite 文件锁被内核以 `0xdead10cc` 强杀。**

必须采用物理路径级的**三区存储隔离**：

| 分区 | 物理目录 | `cloudKitDatabase` | 允许挂载的进程 | 承载内容 |
|---|---|---|---|---|
| **区 1：主同步库** (`Synced.store`) | 主 App 沙盒私有目录 `Application Support/Persistence/`（**严禁放入 App Group**） | `.private("iCloud.<bundle-id>")` | 仅主 App 进程与进程内 `LiveActivityIntent` | 全部跨设备同步业务实体、永久删除台账 `DeletionLedgerEntity`、数据集代次控制面 `DatasetEpochControlEntity`、独立媒体资产 `MediaAssetEntity` |
| **区 2：本机独立库** (`Local.store`) + 快照区 | App Group 容器 `Persistence/`、`MediaCache/`、`WidgetSnapshots/` | `.none` | 主 App；Widget Extension 仅只读 `WidgetSnapshots/` JSON 快照 | 本机设置（分列存储）、进行中会话与幂等回执、照片本机三态 `LocalMediaStatusEntity`、跨库预写意图 `PendingCoordinationEntity`、本机同步水位 `LocalSyncMetadataEntity` |
| **区 3：双通道控制面** | 主库 `DatasetEpochControlEntity` + `NSUbiquitousKeyValueStore` + App Group `control-epoch.json` | 私有库 + iCloud KVS | 主 App | 单调递增永不删除的 `control.dataEpoch` 与 `control.dataResetID` |

### 显式容器绑定铁律

- **绝不使用 `.automatic`**：`.automatic` 隐式依赖 `.entitlements` 中 `icloud-container-identifiers` 数组的第一个元素，后续一旦接入公共容器或调整顺序会导致线上用户数据静默指错容器。
- 始终在单一常量枚举（如 `PersistenceIdentifiers`）中固化容器 ID，并在 `ModelConfiguration` 中显式写出 `.private("iCloud.com.example.app")`。
- 从第一版起必须使用 `VersionedSchema`（`AppSchemaV1`、`AppLocalSchemaV1`）与 `SchemaMigrationPlan`。
- **静态只读内置资产不进入区 1**：App Bundle 内的只读经典库/静态模板不应写入 `Synced.store`；仅在用户复制生成可编辑副本后才按用户实体入云，既省配额又根除多端首启种子冲突。

---

## 2. CloudKit Schema 7 条硬性红线（单测自动守卫）

`NSPersistentCloudKitContainer` 对同步库内的每一个 `@Model` 有严格限制，违反任意一条都会在真机初始化时直接抛错或静默停止同步：

1. **零唯一约束**：严禁使用 `@Attribute(.unique)` 或 `#Unique`（CloudKit 不支持跨设备分布式唯一锁；同主键并发创建必须靠同步修复层幂等收敛）。
2. **全属性可空或带默认值**：每个持久化属性必须是 `Optional` 或在声明处提供默认值（如 `var title: String = ""`）。
3. **关系必须可选且双向显式声明 `inverse`**；删除规则严禁使用 `.deny`。
4. **跨表外键推荐显式存 `UUID` 值**：CloudKit 分批导入不保证父子表到达先后顺序。显式存储父实体 `UUID` 并在读取快照层实现“远端未就绪孤儿暂缓暴露”，比强依赖 Core Data 对象图关系更稳健、更易做跨设备模板外键重绑。
5. **大体积二进制拆表 + `@Attribute(.externalStorage)`**：原图与缩略图必须从高频查询主表（如 `RecordEntity`）拆出，放入独立 `MediaAssetEntity` 并标 `@Attribute(.externalStorage)`（自动映射为 `CKAsset`），实现：
   - 查询数万条主记录时零图片 I/O；
   - 修改主记录标题/备注时不重复上传数 MB 的 `CKAsset`；
   - 本机可用性（`available` / `missingLocally` / `failed`）独立存于本机库，绝不阻塞记录展示。
6. **Production Schema 只加不改**：一旦部署到 CloudKit Production 环境，严禁删除字段、重命名字段或修改字段类型；废弃字段只停止写入、保留定义。
7. **用反射/元数据单测锁死合规性**：在包单测中遍历 `Schema(versionedSchema: AppSchemaV1.self).entities`，断言 `uniquenessConstraints.isEmpty` 且无 `.deny` 级联。

---

## 3. 杜绝字段级混拼撕裂：原子字段组单 `Data` 列编码

### 实测根因（CP1 真机验证结论）

`SwiftData + CloudKit` 默认以 `CKRecord` 单个字段为粒度做 Last-Writer-Wins 合并。若设备 A 与设备 B 离线并发修改同一实体的两个强关联标量列（例如规则的 `scope` 与 `calculation`，或记录的 `time` 与 `localDay`，或有序数组拆多列），CloudKit 服务端合并后会拼出**两边从未存在过的非法组合**，直接破坏领域不变量！

### 标准解法：单列原子组 + 组级 HLC + 单向派生索引列

1. **强不变量字段组整组编码为单个 `Data` 属性**：
   - 将必须同生共死的字段（如 `SemanticSpec = RuleSemantics + semanticRevisionID`、`RecordTime + localDay`）封装为 `Codable` 值类型，编码进单个 `Data` 列；
   - 有序列表与去重集合（如 `participantIDs`、`tagIDs`、`measurements`、`tiers`）各自编码进独立 `Data` 列；
   - 若同一实体允许不同业务分组跨设备无损并发修改（例如设备 A 改时间、设备 B 改备注），额维护一个 `groupRevisionsData: Data` 记录每个原子组各自的 `HLC` 字符串。
2. **高频可变子集合拆分为独立追加子表**：
   - 例如事项的“主信息”与“频率变更历史 / 暂停流水”拆表存储：主表 `save` 绝不触碰子表，跨设备离线一边改名称、一边加暂停天然无冲突合并。
3. **SQLite 标量查询列严格“单向派生”**：
   - 为了支持数万条记录下的 `#Predicate` 索引下推，将 `localDayKey: Int`（`YYYYMMDD`）、`activityKey: String`、`subjectKey: String`、`isDeletedFlag: Bool` 冗余为标量列；
   - **铁律**：标量列永远只由 Mapper 从权威 `Data` 原子组单向计算写出，并在 `SyncRepairService` 合并后调用 `realignDerivedIndexColumns` 强制重算校准，绝不拿标量列反推业务值。

---

## 4. 大数据量（3万+ 行）SQLite 索引与 `#Predicate` 性能调优

1. **复合索引首列固定为 `(dataEpoch, isDeletedFlag, ...)`，且布尔等值严禁写成 `!$0.isDeletedFlag`**：
   - 所有业务查询都过滤当前代次与未删除行。
   - **致命避坑（实测 90 倍性能差距）**：在 SwiftData `#Predicate` 中写 `!$0.isDeletedFlag`，CoreData SQL 生成器会将其翻译为 `NOT (t0.ZISDELETEDFLAG = 1)`（不等式匹配！），导致 SQLite 复合 B-Tree 索引 `(dataEpoch, isDeletedFlag, activityKey, localDayKey)` 在第 2 列直接断掉，后续外键与 `ORDER BY` 全部失效退化为全表扫描！**必须显式写成 `$0.isDeletedFlag == false`**，使其翻译为 `t0.ZISDELETEDFLAG = 0` 精确等值匹配！
2. **复合索引列优先使用 `Int` / `String` 而非 `UUID`**：
   - SwiftData 在 SQLite 底层将 `UUID` 存为 16 字节二进制 `BLOB`，在复杂复合索引 + `ORDER BY` 组合下容易退化为全表扫描；对高频过滤外键镜像冗余 `String` 键（如 `activityKey = activityID.uuidString`）可确保 100% 命中 SQLite `VARCHAR` B-Tree 索引。
3. **禁止在单个 `#Predicate` 中堆叠多重 `(!flag || col == val)` 析取**：
   - 7 层以上的 `&&` / `||` 组合不仅会导致 Swift 编译器 `#Predicate` 宏类型推导超时，还会阻碍 SQLite 查询规划器命中复合索引。
   - **正确做法**：在 Swift 代码中按筛选器的主轴（按事项 / 按人物 / 按日期范围）分流 `switch`，每个分支返回仅含 2–4 个纯合取（`&&`）条件的精简 `#Predicate`，并在无日期范围过滤时省略 `localDayKey >= Int.min && localDayKey < Int.max`，防止优化器误选日期索引而放弃高区分度外键索引。
4. **定界符检索串加速小基数集合包含查询**：
   - 对参与人、标签等集合，镜像生成标准化串 `"|<uuid1>|<uuid2>|"`（`EntityTokenFormatter`），通过 `participantTokens.contains("|<uuid>|")` 在 SQLite 层预筛后再解码，避免全表 JSON 反序列化。
5. **SQLite `CREATE INDEX` 合规单测须适配 `COLLATE BINARY ASC`**：
   - SwiftData / CoreData 生成的实际 SQLite DDL 会在复合索引列名后附加排序规则，形如：
     `CREATE INDEX ... ON ZGRAPHENTITY (ZDATAEPOCH COLLATE BINARY ASC, ZISDELETEDFLAG COLLATE BINARY ASC, ZGRAPHID COLLATE BINARY ASC)`
   - 在 `sqlite_master` 单测中断言复合索引存在时，**不要硬编码匹配 `(ZDATAEPOCH, ZISDELETEDFLAG)`**（会因中间的 `COLLATE BINARY ASC` 误报失败），应匹配带 `COLLATE BINARY ASC` 的完整列序或先归一化空白与排序修饰符后再断言。
