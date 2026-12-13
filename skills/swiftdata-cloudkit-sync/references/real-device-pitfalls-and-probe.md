# 真机 CloudKit 排障宝典与 10 项双机实测探针清单

本文档汇总在真实 iPhone + iPad 双设备联调 `SwiftData + CloudKit` 时实际踩过的所有高频真机坑点，以及新项目接入时的标准实测门禁清单。

---

## 1. 真机六大必踩坑与标准解法

### 坑 1：手写 `.entitlements` 漏配 `aps-environment` 导致 `.setup` 报 `CKError 2`

- **现象**：App 启动初始化 `NSPersistentCloudKitContainer` 时，`eventChangedNotification` 的 `.setup` 事件失败，底层报错 `CKErrorDomain Code=2 (partialFailure)`，子错误提示无法在私有库注册数据库推送订阅（`CKModifySubscriptionsOperation`）。
- **根因**：用脚本或手工创建 `.entitlements`（未点击 Xcode Capabilities UI 开关）时，只写了 `com.apple.developer.icloud-services` 与 `icloud-container-identifiers`，漏掉了 APNs 环境声明。
- **解法**：
  1. `.entitlements` **必须**包含 `<key>aps-environment</key><string>development</string>`（Archive 发布时由 Xcode Profile 自动替换为 `production`）；
  2. `Info.plist` / Build Settings 的 `UIBackgroundModes` **必须**包含 `remote-notification`。

### 坑 2：CLI 自动签名新建容器未在 CloudKit Console 初始化（`CKError 15 / 2000`）

- **现象**：`xcodebuild -allowProvisioningUpdates` 编译安装真机成功，但运行报 `CKErrorDomain Code=15 (serverRejectedRequest)` / `CKInternalErrorDomain Code=2000`。
- **根因**：命令行自动刷新 Provisioning Profile 只在证书侧登记了容器 ID，未触发 CloudKit 服务端为该新容器分配 Development 数据库实例。
- **解法**：首次使用新容器 ID 时，在 Xcode **Signing & Capabilities** 勾选该 iCloud 容器，并打开一次 [CloudKit Console](https://icloud.developer.apple.com/) 确认看到该容器的 `Development` 环境就绪。

### 坑 3：国行 iPhone 首装未授无线局域网权限 + 自动化测试误调 `uninstall`

- **现象**：国行设备首次通过 `devicectl` 安装启动时，所有 CloudKit 请求立即报 `NSURLErrorDomain Code=-1009`（似乎已断开与互联网的连接），即使手机已连 Wi-Fi。
- **根因**：国行 iOS 对全新安装的 App 默认拦截无线数据，必须先在前台弹出系统“允许使用无线局域网与蜂窝网络”弹窗并由用户点选允许后才放行；**一旦自动化脚本执行 `devicectl device uninstall app`，系统会连同该网络授权一并抹除，导致下一轮测试再次断网！**
- **解法**：
  1. 首次安装后在真机点选“无线局域网与蜂窝网络”；
  2. 后续所有自动化回归一律只做**覆盖安装**（`devicectl device install app`）+ 通过启动参数清理沙盒内测试目录，**严禁在国行测试机上调用 `uninstall`**。

### 坑 4：在同步事件回调中主动轮询 `allRecordZones()` 触发 `CKError 6 / 7` 限流

- **现象**：双机密集同步期间偶发 `CKError 6 (serviceUnavailable)` 或 `CKError 7 (requestRateLimited)`，伴随 `retryAfterSeconds` 退避导致同步停滞数秒至数十秒。
- **根因**：`NSPersistentCloudKitContainer.eventChangedNotification` 在一次导入/导出周期内会高频触发多次（起止各一次、多批次叠加）；若在回调里主动调用 `CKContainer.privateCloudDatabase.allRecordZones()` 等 CloudKit RPC 探测状态，瞬间打满容器配额。
- **解法**：`SyncStatusProviding` **只被动消费 `eventChangedNotification` 的 `Event` 属性**（`endDate == nil` → `.syncing`；`succeeded` → `.synced(lastSyncedAt: endDate)`；`error` 递归解析 `CKPartialErrorsByItemIDKey` 提取 `.quotaExceeded` / `.notAuthenticated` / `.permissionFailure`），并对 `CKContainer.accountStatus()` 做至少 30 秒内存缓存（仅在收到 `.CKAccountChanged` 时主动失效）。

### 坑 5：高频只读查询每次新建 `ModelContext` 拖慢 3 万行级 SQLite 延迟

- **现象**：即使命中 SQLite 复合索引，`fetchCount` 只需 `1.5 ms`，但每次 `fetch` 100 条记录却稳定耗时 `80–100 ms`。
- **根因**：在后台 `actor` 中每次 `read` 都调用 `ModelContext(container)` 新建上下文并重复查询控制面元数据，产生显著的持久化协调器注册与元数据预检开销。
- **解法**：在串行 `PersistenceEngine` `actor` 内复用只读 `ModelContext` 与当前 `activeEpoch` 内存缓存，并在**每一次写事务提交、同步修复完成或全量重置时立即调用 `invalidateReadContexts()`** 置空重建，兼顾亚 10 ms 级读取性能与 100% 写后读一致性。

### 坑 6：iOS 18+ `devicectl` CLI 联调的日志盲区、传参陷阱与 App Group 访问限制

- **现象**：
  1. 用 `xcrun devicectl device process launch --device <id> <bundleID> -com.apple.CoreData.CloudKitDebug 1` 直接传参，被 `devicectl` 当成自身选项报错；
  2. 即使加上 `--` 分隔符与 `--console`，iOS 18+ 下 CoreData CloudKit 调试输出默认走系统统一 `os_log`，控制台 stdout 往往空无一物，误以为同步没启动；
  3. 用 `devicectl device copy from --domain-type appGroupDataContainer` 拉取 App Group 下 `Persistence/` 目录时报错 `com.apple.dt.remoteservices.error error 11007 (Access restricted)`，误以为 App Group Entitlements 失效。
- **解法（无损 CLI 真机验真法）**：
  1. **启动参数必须加 `--`**：`xcrun devicectl device process launch --device <UDID> <bundleID> -- -com.apple.CoreData.CloudKitDebug 1`；需保持真机 App 常驻供交互验收时，不要加 `--console`（退出 `--console` 会向进程发 `SIGTERM` 杀掉 App）。
  2. **直接拉取主同步库查 CoreData 内建镜像表（比文本日志更权威）**：
     ```bash
     xcrun devicectl device copy from --device <UDID> \
       --domain-type appDataContainer --domain-identifier <bundleID> \
       --source "Library/Application Support/Persistence" --destination /tmp/inspect_dev
     ```
     拷贝成功后（含 `.store` 与 `.store-wal`），用 `sqlite3` 直接检查 5 张系统表即可 100% 确认真实同步状态：
     - `ANSCKEVENT`：`ZCLOUDKITEVENTTYPE`（`0=setup, 1=import, 2=export`）、`ZSUCCEEDED`、`ZERRORCODE`、`ZERRORDOMAIN`；
     - `ANSCKDATABASEMETADATA`：`ZHASSUBSCRIPTIONNUM = 1`（APNs 静默推送订阅就绪）与 `ZLASTFETCHDATE`；
     - `ANSCKRECORDMETADATA`：`ZNEEDSUPLOAD = 0`、`ZNEEDSCLOUDDELETE = 0`，对比双机同一业务记录的 `ZCKRECORDNAME` 是否收敛一致；
     - `ATRANSACTION` + `ATRANSACTIONSTRING`：核验 `NSCloudKitMirroringDelegate.import` 事务到达后，本机 `SyncRepairService` 是否立刻在下一条事务完成去重/压制；
     - `Z_METADATA`：核对双机 `NSCloudKitMirroringDelegateCKIdentityRecordNameDefaultsKey` 是否为同一 iCloud 账号。
  3. **识别 App Group 11007 限制**：`devicectl` 仅允许从 `appGroupDataContainer` 读取受限子路径，报 `Error 11007` 且错误路径已解析出 `/Containers/Shared/AppGroup/<UUID>/...` 反而说明容器已创建生效；验证区 2（`Local.store`）状态应通过 App 内诊断视图或单测完成。

---

## 2. 新项目 CP1 双真机 10 项实测门禁清单（先探针、后正式 Schema）

在新 App 首次接入复杂同步语义时，先用独立本地文件（`ProbeSynced.store`）跑通以下 10 项双真机闭环，验收后再物理移除探针并 Reset Development 环境：

1. **P1 强不变量字段组防撕裂**：双机离线并发改同一对象的关联字段，验证单 `Data` 原子列合并后零非法组合。
2. **P2 有序/去重集合整组覆盖**：双机离线改参与人或标签集合，验证整组 LWW 不产生半截乱序拼合。
3. **P3 删除优先压制跨年离线编辑 + 显式恢复**：设备 A 删除对象 vs 设备 B 离线模拟 `+400d` 未来时间戳编辑，验证联网后不复活；随后测试会话内显式 `restore` 能因果推进 HLC 正常恢复。
4. **P4/P5 固定种子 `!isSeed` 定制优先**：设备 A 修改默认种子（如默认币种/个人资料）置 `isSeed = false`，设备 B 离线首启生成 `isSeed = true` 默认种子，验证合并后设备 A 的定制值胜出。
5. **P6 同 `templateID` 模板收敛与乱序孤儿隔离**：双机离线从同一模板创建实体并挂接子记录，验证收敛后自动重绑外键不丢记录，且分批导入中途不崩溃。
6. **P7 独立子表合并与单调最早时间**：验证分段表按生效日合并、只追加流水表取并集、`seenAt` 取 `min(seenAt)`。
7. **P8 `dataEpoch` 全量删除防回灌**：设备 A 执行 `resetAllData()` 升代，离线设备 B 带着旧代次积压数据重连，验证双端均自动清场、旧数据零回灌。
8. **P9 独立媒体表 `externalStorage` (`CKAsset`) 与三态**：验证大图同步期间主记录立即可读、本机状态从 `missingLocally` 平滑转为 `available`。
9. **P10 无 iCloud 账号离线读写与后续登录平滑上云**：未登录账号时本地全功能增删改查无弹窗报错，登录后存量数据自动同步。
