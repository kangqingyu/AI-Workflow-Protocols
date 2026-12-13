//
//  PersistenceEngineTemplate.swift
//  SwiftData + CloudKit Sync Reference Template (iOS 18+ / Swift 6)
//
//  展示：
//  1. 三区物理隔离（主同步库置于 Application Support，本机库置于 App Group，防 0xdead10cc）；
//  2. iOS 18 原生 HistoryDescriptor<DefaultHistoryTransaction> 增量水位扫描；
//  3. SQLite B-Tree 复合索引谓词铁律（使用 row.isDeletedFlag == false 而非 !row.isDeletedFlag！）；
//  4. 零主动轮询的被动 CloudKitSyncStatusProvider。
//

import CloudKit
import CoreData
import Foundation
import SwiftData

// MARK: - 1. 三区物理路径隔离（防 Widget 0xdead10cc 锁崩溃）

struct StoreLocationsTemplate: Sendable {
    let syncedStoreURL: URL   // 主 App Application Support/Persistence/Synced.store（挂载 CloudKit）
    let localStoreURL: URL    // App Group Persistence/Local.store（cloudKitDatabase: .none）

    static func makeLive(appGroupID: String) throws -> StoreLocationsTemplate {
        let fm = FileManager.default
        let appSupport = try fm.url(
            for: .applicationSupportDirectory,
            in: .userDomainMask,
            appropriateFor: nil,
            create: true
        )
        let syncedDir = appSupport.appendingPathComponent("Persistence", isDirectory: true)
        let groupRoot = fm.containerURL(forSecurityApplicationGroupIdentifier: appGroupID)
            ?? appSupport.appendingPathComponent("AppGroupFallback", isDirectory: true)
        let localDir = groupRoot.appendingPathComponent("Persistence", isDirectory: true)

        try fm.createDirectory(at: syncedDir, withIntermediateDirectories: true)
        try fm.createDirectory(at: localDir, withIntermediateDirectories: true)

        return StoreLocationsTemplate(
            syncedStoreURL: syncedDir.appendingPathComponent("AppSynced.store"),
            localStoreURL: localDir.appendingPathComponent("AppLocal.store")
        )
    }
}

// MARK: - 2. iOS 18 DefaultHistoryToken 增量水位评估模板

enum PersistentHistoryIncrementalScanner {
    static func checkNewTransactions(
        in syncedContext: ModelContext,
        previousTokenData: Data?,
        forceFullScan: Bool
    ) -> (shouldScan: Bool, count: Int, newestTokenData: Data?) {
        do {
            var descriptor = HistoryDescriptor<DefaultHistoryTransaction>()
            if let previousTokenData, !previousTokenData.isEmpty {
                let lastToken = try JSONDecoder().decode(DefaultHistoryToken.self, from: previousTokenData)
                descriptor.predicate = #Predicate { $0.token > lastToken }
            }
            let transactions = try syncedContext.fetchHistory(descriptor)
            if let newest = transactions.last?.token {
                let encoded = try JSONEncoder().encode(newest)
                return (true, transactions.count, encoded)
            }
            return (forceFullScan, 0, previousTokenData)
        } catch {
            // 内存测试容器或历史 Token 过期时自动回退至幂等全表修复
            return (true, 0, nil)
        }
    }
}

// MARK: - 3. SQLite 复合索引 #Predicate 写法规范示例

/*
 ⚠️ 极易踩中的 SwiftData -> SQLite 索引退化大坑：
 在 `#Predicate` 中：
   ❌ 错误写法：`!$0.isDeletedFlag`
      CoreData 会将其翻译为 `NOT (t0.ZISDELETEDFLAG = 1)`（不等式匹配），导致复合索引
      `(dataEpoch, isDeletedFlag, activityKey, localDayKey)` 在第 2 列直接断掉，退化为全表扫描！
   ✅ 正确写法：`$0.isDeletedFlag == false`
      CoreData 翻译为 `t0.ZISDELETEDFLAG = 0`（精确等值匹配），完整解锁后续所有复合索引列与 ORDER BY！
 */

// MARK: - 4. Swift 6+ 严格并发 actor 扫描与 SQLite DDL 单测提示

/*
 1. Swift 6.4 严格并发（Region Isolation）：
    在后台串行 `actor PersistenceEngine` 的同步修复方法中统计 `maxRemoteHLC` 或聚合状态时，
    请优先使用显式 `for row in rows { ... }` 循环，避免在 `.forEach { ... }` 等嵌套闭包里
    捕获并修改局部可变值（在 Swift 6 严格并发下会触发 region isolation 编译错误）。

 2. SQLite `sqlite_master` 索引合规单测：
    SwiftData / CoreData 生成的实际 DDL 会在复合索引列名后插入 `COLLATE BINARY ASC`，例如：
      ON ZGRAPHENTITY (ZDATAEPOCH COLLATE BINARY ASC, ZISDELETEDFLAG COLLATE BINARY ASC, ZGRAPHID COLLATE BINARY ASC)
    单测断言时切勿直接 `contains("(ZDATAEPOCH, ZISDELETEDFLAG)")`，应匹配包含 `COLLATE BINARY ASC`
    的列序或先归一化修饰符后再做断言。
 */
