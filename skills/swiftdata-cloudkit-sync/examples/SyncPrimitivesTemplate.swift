//
//  SyncPrimitivesTemplate.swift
//  SwiftData + CloudKit Sync Reference Template (iOS 18+ / Swift 6)
//
//  可直接复制进新项目的持久化模块（internal 可见性），提供：
//  1. 字典序即因果全序的 HLC 混合逻辑时钟；
//  2. 防跨年离线晚到编辑复活的 2P-Set 永久删除台账语义；
//  3. 防「删除全部数据」后离线旧数据回灌的双通道 dataEpoch 控制面。
//

import Foundation
import SwiftData

// MARK: - 1. HLC 混合逻辑时钟

struct HLC: Comparable, Hashable, Sendable, Codable {
    let physicalMillis: Int64
    let counter: UInt16
    let nodeID: String

    init(physicalMillis: Int64, counter: UInt16, nodeID: String) {
        self.physicalMillis = max(0, physicalMillis)
        self.counter = counter
        self.nodeID = nodeID
    }

    init?(rawValue: String) {
        let parts = rawValue.split(separator: "-", maxSplits: 2).map(String.init)
        guard parts.count == 3,
              let millis = Int64(parts[0]),
              let count = UInt16(parts[1], radix: 16),
              !parts[2].isEmpty else {
            return nil
        }
        self.init(physicalMillis: millis, counter: count, nodeID: parts[2])
    }

    var rawValue: String {
        String(format: "%015lld-%04x-%@", physicalMillis, counter, nodeID)
    }

    static func < (lhs: HLC, rhs: HLC) -> Bool {
        if lhs.physicalMillis != rhs.physicalMillis { return lhs.physicalMillis < rhs.physicalMillis }
        if lhs.counter != rhs.counter { return lhs.counter < rhs.counter }
        return lhs.nodeID < rhs.nodeID
    }
}

struct HLCClock: Sendable {
    let nodeID: String
    private(set) var latest: HLC

    init(nodeID: String, initial: HLC? = nil) {
        self.nodeID = nodeID
        self.latest = initial ?? HLC(physicalMillis: 0, counter: 0, nodeID: nodeID)
    }

    mutating func tick(now: Date = Date()) -> HLC {
        let nowMs = max(0, Int64((now.timeIntervalSince1970 * 1_000.0).rounded(.down)))
        if nowMs > latest.physicalMillis {
            latest = HLC(physicalMillis: nowMs, counter: 0, nodeID: nodeID)
        } else {
            latest = HLC(physicalMillis: latest.physicalMillis, counter: latest.counter &+ 1, nodeID: nodeID)
        }
        return latest
    }

    mutating func observe(_ remote: HLC, now: Date = Date()) {
        let nowMs = max(0, Int64((now.timeIntervalSince1970 * 1_000.0).rounded(.down)))
        let maxPhysical = max(nowMs, max(latest.physicalMillis, remote.physicalMillis))
        let nextCounter: UInt16
        if maxPhysical == latest.physicalMillis && maxPhysical == remote.physicalMillis {
            nextCounter = max(latest.counter, remote.counter) &+ 1
        } else if maxPhysical == latest.physicalMillis {
            nextCounter = latest.counter &+ 1
        } else if maxPhysical == remote.physicalMillis {
            nextCounter = remote.counter &+ 1
        } else {
            nextCounter = 0
        }
        latest = HLC(physicalMillis: maxPhysical, counter: nextCounter, nodeID: nodeID)
    }
}

// MARK: - 2. 2P-Set 永久删除台账模型与收敛器

@Model
final class DeletionLedgerEntity {
    #Index<DeletionLedgerEntity>([\.dataEpoch, \.entityKindRaw, \.entityKeyRaw])

    var dataEpoch: Int64 = 1
    var entityKindRaw: String = ""
    var entityKeyRaw: String = ""
    var deletedHLC: String?
    var restoredHLC: String?

    init() {}
}

enum DeletionLedgerTemplate {
    /// 2P-Set 核心判据：普通 save 绝不写 restoredHLC；只要 deletedHLC >= restoredHLC 即永久压制。
    static func isDeleted(deletedHLC: String?, restoredHLC: String?) -> Bool {
        guard let deletedHLC, !deletedHLC.isEmpty else { return false }
        guard let restoredHLC, !restoredHLC.isEmpty else { return true }
        return deletedHLC >= restoredHLC
    }

    /// 显式恢复：必须同时观测台账 HLC 与目标业务行自身的 revisionHLC（防 +400d 偏移墓碑反扑）。
    static func recordExplicitRestore(
        ledgerRow: DeletionLedgerEntity,
        entityRevisionHLC: String?,
        clock: inout HLCClock,
        now: Date = Date()
    ) -> HLC {
        if let del = ledgerRow.deletedHLC, let hlc = HLC(rawValue: del) { clock.observe(hlc, now: now) }
        if let res = ledgerRow.restoredHLC, let hlc = HLC(rawValue: res) { clock.observe(hlc, now: now) }
        if let ent = entityRevisionHLC, let hlc = HLC(rawValue: ent) { clock.observe(hlc, now: now) }
        let next = clock.tick(now: now)
        ledgerRow.restoredHLC = next.rawValue
        return next
    }
}

// MARK: - 3. 数据集代际控制面模型（永不随业务表清空而删除）

@Model
final class DatasetEpochControlEntity {
    #Index<DatasetEpochControlEntity>([\.epoch])

    var epoch: Int64 = 1
    var resetID: UUID = UUID()
    var updatedAt: Date = Date()

    init() {}
}
