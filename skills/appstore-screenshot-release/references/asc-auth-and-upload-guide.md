# App Store Connect API 认证与双模式上传指南

本 Skill 同时支持 **模式 A（`asc` CLI 全自动 API 上传，推荐）** 与 **模式 B（本地校验 + 标准可拖拽目录降级）**。

---

## 1. 模式 A：一次性配置 App Store Connect API Key（跨 App 永久复用）

只需在开发机上配置一次，名下所有 App 均可免网页登录直接上传截图。

### 步骤 1：在 App Store Connect 生成 API Key
1. 打开 [App Store Connect → 用户和访问 → 集成 → App Store Connect API](https://appstoreconnect.apple.com/access/integrations/api)。
2. 点击「生成 API 密钥」（Team Key）：
   - 名称：例如 `mac-asc-cli`
   - 权限：**App Manager（App 管理）** 或 **Admin**
3. 记录三项信息，并将 `.p8` 私钥保存到安全目录（**严禁提交到任何 Git 仓库**）：
   - `Key ID`（10 位字母数字）
   - `Issuer ID`（UUID 格式）
   - `AuthKey_<KEY_ID>.p8`（建议放在 `~/.asc/private_keys/AuthKey_<KEY_ID>.p8`，权限 `chmod 600`）

### 步骤 2：登录并持久化到 macOS 钥匙串
```bash
chmod 600 ~/.asc/private_keys/AuthKey_<KEY_ID>.p8

asc auth login \
  --name "personal" \
  --key-id "<KEY_ID>" \
  --issuer-id "<ISSUER_ID>" \
  --private-key "$HOME/.asc/private_keys/AuthKey_<KEY_ID>.p8"
```

### 步骤 3：验证认证与查询 App ID
```bash
asc auth status --verbose
asc apps list
```
记录目标 App 的纯数字 **App ID**（例如 `6740123456`），填入该 App 的 `screenshots-release.json` 中的 `appStore.appId`。

> 也可通过环境变量临时注入（适合 CI/CD）：`ASC_KEY_ID`、`ASC_ISSUER_ID`、`ASC_PRIVATE_KEY_PATH`。

---

## 2. 安全上传铁律（防误删线上截图）

`validate_and_upload.py` 强制执行以下安全护栏：

1. **上传前必须通过本地校验**：先对每个 `device-type × locale` 跑完 `asc screenshots validate` + 本地像素/Alpha 检查，全部通过才允许进入上传阶段。
2. **默认仅执行 `--dry-run` 预演**：不传 `--execute` 时绝不修改线上任何资产，只打印将要上传/跳过/替换的清单。
3. **显式替换确认**：
   - 追加/去重上传：使用 `--skip-existing`（跳过 MD5 相同的远程图，安全无损）。
   - 整组全量替换（发版刷新整套图）：先 `--replace --dry-run` 确认删除清单，再以 `--replace --confirm` 执行。
4. **大批量多语言限流保护**：多语种（≥ 4 个语种）大批量上传时可加 `--no-wait`，避免轮询处理状态消耗 API 小时配额触发 `429`，稍后用 `asc screenshots list --app <APP_ID> --version <VER>` 复核即可。
5. **失败断点恢复**：若单次上传部分失败，`asc` 会把失败清单写入 `.asc/reports/screenshots-upload/failures-*.json`，可按提示使用 `--resume` 无损续传。

### 常用 `asc` 原始命令速查

```bash
# 1. 本地校验（不连网）
asc screenshots validate --path "./out/upload/IPHONE_DUO/zh-Hans" --device-type "IPHONE_DUO"

# 2. 预演上传（不改动线上）
asc screenshots upload \
  --app "6740123456" \
  --version "1.0.2" \
  --locale "zh-Hans" \
  --path "./out/upload/IPHONE_DUO/zh-Hans" \
  --device-type "IPHONE_DUO" \
  --replace --dry-run

# 3. 正式替换上传（支持跨所有 locale 子目录自动扇出：省略 --locale，--path 指向上级目录）
asc screenshots upload \
  --app "6740123456" \
  --version "1.0.2" \
  --path "./out/upload/IPHONE_DUO" \
  --device-type "IPHONE_DUO" \
  --replace --confirm

# 4. 查看线上结果
asc screenshots list --app "6740123456" --version "1.0.2" --locale "zh-Hans"
```

---

## 3. 模式 B：未配置 API Key 时的本地拖拽降级目录

当脚本检测到本机未配置 `asc auth`（或用户指定 `--local-only`）时，不会报错中断，而是自动完成：
1. 全部成图的像素尺寸、无 Alpha 通道、数量上限（≤ 10）与 `asc screenshots validate` 本地校验；
2. 输出结构完全对齐 App Store Connect 槽位的可拖拽目录：

```text
<outputDir>/upload/
├── IPHONE_DUO/
│   ├── zh-Hans/
│   │   ├── 01_outer_library.png   (1398x2034, RGB)
│   │   ├── 02_outer_graph.png     (1398x2034, RGB)
│   │   ├── 03_inner_library.png   (2007x2853, RGB)
│   │   └── 04_inner_graph.png     (2007x2853, RGB)
│   └── en-US/
│       └── ...
├── IPHONE_69/
│   ├── zh-Hans/                   (1320x2868, RGB)
│   └── en-US/
└── IPAD_PRO_3GEN_129/
    ├── zh-Hans/                   (2064x2752, RGB)
    └── en-US/
```

直接打开 App Store Connect 对应版本的「App 预览和截屏」页，按语种切换到对应设备槽位，将文件夹内图片一次性全选拖入即可（命名 `01_...`、`02_...` 自动保序）。
