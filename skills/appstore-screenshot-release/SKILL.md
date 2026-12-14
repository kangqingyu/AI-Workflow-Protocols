---
name: appstore-screenshot-release
description: >-
  跨 App 通用、每次迭代发版可长期复用的 iOS / iPadOS / iPhone Duo 商店截图批量采集、纯设备套壳多样式渲染、
  官方规格校验与 App Store Connect 双模式上传技能。覆盖 iPhone Duo 外屏（1398×2034）/ 内屏（2007×2853，解锁
  Made for iPhone Duo 徽章）、iPhone 6.9"（1320×2868）、iPad Pro 13"（2064×2752）及多语言批量（默认
  zh-Hans / en-US）；支持纯机身套壳（Koubou 0.21.0 官方机身框 + 多套纯美学背景与配色切换），优先通过 asc CLI +
  API Key 自动上传（默认 --dry-run 防误删），未配 Key 时自动降级输出标准可拖拽上传目录。
  当需要为任意 iOS App 发版更新商店截图、批量制作纯设备套壳图、切换不同机身/背景样式或上传至 App Store Connect 时触发。
---

# App Store 多设备多语言截图与自动上传流水线

本技能面向**每次功能迭代与版本发布**设计，将「模拟器多语言截屏 → 纯设备套壳与多样式背景渲染 → 官方像素/无透明通道硬性校验 → App Store Connect 上传（或本地拖拽降级）」封装为**声明式配置 + 3 个可复用脚本**，任何 iOS/iPadOS App 只需维护一份 `screenshots-release.json` 即可反复执行。

---

## 参考文档与可执行脚本（按需加载）

1. **App 声明式配置模板**：[`examples/screenshots-release.example.json`](examples/screenshots-release.example.json)
   - 每个 App 在项目根目录（或 `.asc/`）放一份配置，定义 `bundleId`、`appStore.appId`、`locales`、`slots`（默认已配齐 `iphone-duo-outer`、`iphone-duo-inner`、`iphone-69`、`ipad-13`）与 `shots`。
2. **Step 1 模拟器多语言截屏脚本**：[`scripts/capture_simulators.py`](scripts/capture_simulators.py)
   - 自动匹配可用模拟器、统一 `9:41` 满电满信号状态栏、按语言启动 App、自动为 iPhone Duo 传递 `--display=1`（外屏）/ `--display=3`（内屏），并自动拦截折叠态下的黑屏内屏误截。
3. **Step 2 纯设备套壳与多样式规范化脚本**：[`scripts/frame_and_normalize.py`](scripts/frame_and_normalize.py)
   - 基于 `asc screenshots frame` + `Koubou 0.21.0` 官方机身框（含内置 Pillow 矢量框兜底），支持机身配色（如 `night-sky` / `star-white` / `deep-blue` / `silver` / `space-gray`）与多套无文案美学背景（`midnight-aura` / `studio-light` / `warm-paper` / `aurora-indigo` / `obsidian` / `pure-white` / `solid:#RRGGBB` / `none`），强制拍平 **RGB（无 Alpha）** 并精确对齐 App Store Connect 官方分辨率，同步生成 `framed/` 与 `upload/<deviceType>/<locale>/` 双目录。
4. **Step 3 规格校验与双模式上传脚本**：[`scripts/validate_and_upload.py`](scripts/validate_and_upload.py)
   - 本地 Pillow 门禁 + `asc screenshots validate` 双重校验；检测到已登录 `asc auth` 且填有 `appId`/`version` 时进入 API 上传（默认安全 `--dry-run`，需显式 `--execute` 才写入线上）；未配 Key 时自动降级输出可一键拖拽的目录清单。
5. **设备槽位、像素与多语言映射速查**：[`references/device-matrix-and-specs.md`](references/device-matrix-and-specs.md)
6. **App Store Connect API Key 配置与安全上传手册**：[`references/asc-auth-and-upload-guide.md`](references/asc-auth-and-upload-guide.md)

---

## 环境前置（新机器一次性检查）

```bash
# 1. App Store Connect CLI（官方 Homebrew）
brew install asc

# 2. Koubou 0.21.0 官方机身框引擎（iPhone Duo 必须 >= 0.21.0，独立 venv 不污染系统 Python）
python3 -m venv ~/.local/share/koubou-venv
~/.local/share/koubou-venv/bin/pip install "koubou==0.21.0"
ln -sfn ~/.local/share/koubou-venv/bin/kou ~/.local/bin/kou

# 3. 下载设备框资源（若系统 Python 为 3.9.6 导致 `kou setup-frames` 报 tarfile filter 错误，直接用下方 curl + tar 解压）
mkdir -p ~/.koubou/frames/0.21.0
curl -fL "https://github.com/bitomule/Koubou/releases/download/v0.21.0/frames-v0.21.0.tar.gz" -o /tmp/frames-v0.21.0.tar.gz
tar -xzf /tmp/frames-v0.21.0.tar.gz -C ~/.koubou/frames/0.21.0 && rm -f /tmp/frames-v0.21.0.tar.gz
```

---

## 标准发版工作流（4 步闭环）

### Step 0：为当前 App 准备配置文件

复制模板到目标 App 仓库（建议路径 `.asc/screenshots-release.json`，加入 `.gitignore` 或仅脱敏 `appId` 后入库）：
- 填写 `appName`、`bundleId`、`workspace`/`scheme`、`appStore.appId`（纯数字）与 `appStore.version`。
- 确认 `locales`（默认 `zh-Hans`、`en-US`）与 `slots`（默认开启 4 大槽位：`iphone-duo-outer`、`iphone-duo-inner`、`iphone-69`、`ipad-13`）。
- 确认 `shots` 清单（例如 `01_library`、`02_graph`、`03_timeslice`、`04_settings`）。

---

### Step 1：批量采集模拟器原始截图

#### 交互式全页面采集（推荐，支持人工切页与展开 iPhone Duo 内屏）
```bash
python3 <skill_dir>/scripts/capture_simulators.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --mode interactive \
  --build
```
- 脚本会自动把每个模拟器状态栏统一为 **9:41、满格 Wi-Fi/蜂窝、100% 电量**，并按语种重启 App。
- 采集 `iphone-duo-outer` 自动走 `--display=1`（`1398 × 2034`）；采集 `iphone-duo-inner` 自动走 `--display=3`（`2007 × 2853`），若未展开屏幕导致黑帧会自动拦下提示重试。
- 如只需单页快速自动化采集（如首屏回归），可改用 `--mode auto --shot 01_library`。
- 如已通过 XCUITest / Xcode 手动保存了原始截图，直接放入 `<outputDir>/raw/<locale>/<slot>/<shot_id>.png` 即可跳过 Step 1。

---

### Step 2：纯设备套壳 + 多样式背景渲染与规格规范化

#### 生成当前选定风格（并自动归档至 `upload/` 准备上传）
```bash
python3 <skill_dir>/scripts/frame_and_normalize.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --backdrop midnight-aura
```

#### 一次输出多套样式用于横向挑选（不同背景风格 / 不同机身配色）
```bash
# 同时生成 3 套无文案纯设备套壳样式供预览挑选
python3 <skill_dir>/scripts/frame_and_normalize.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --compare-backdrops midnight-aura,studio-light,warm-paper

# 切换 iPhone Duo 机身配色为星光白（star-white）并重新输出到 upload/
python3 <skill_dir>/scripts/frame_and_normalize.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --backdrop studio-light \
  --frame-color-override iphone-duo-outer=star-white,iphone-duo-inner=star-white
```

**内置纯美学背景预设（无任何文字遮挡，纯突出 App 界面与硬件质感）**：
- `midnight-aura`：深邃夜空微光渐变（深色主题 / 科技 / 效率类首选）
- `studio-light`：Apple 官网极简浅灰白柔光（浅色主题 / 极简工具首选）
- `warm-paper`：暖米纸质柔光渐变（阅读 / 笔记 / 书架类极搭）
- `aurora-indigo`：靛青深空柔光渐变（视觉冲击力强）
- `obsidian`：纯暗曜石 `#0B0D12`
- `pure-white`：纯白 `#FFFFFF`
- `solid:#RRGGBB`：任意自定义品牌纯色
- `none`：不加额外外框留白背景，直接将 Koubou 输出规范化为无 Alpha 官方尺寸

> 本步骤强制保证：输出画布**精确匹配 App Store Connect 官方像素**（横屏自动旋转对应尺寸）、**强制转为 RGB 去除 Alpha 透明通道**，并将 `iphone-duo-outer` 与 `iphone-duo-inner` 按序自动合并到 `upload/IPHONE_DUO/<locale>/`（总张数受 ≤ 10 门禁保护）。

---

### Step 3：本地双重校验 + 双模式上传 App Store Connect

#### 1. 先做全量校验 + 安全预演（默认只读，零线上风险）
```bash
python3 <skill_dir>/scripts/validate_and_upload.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --replace
```
- **若未配置 API Key（或指定 `--local-only`）**：通过全部本地 Pillow 校验 + `asc screenshots validate` 后，优雅降级输出按 `deviceType / locale` 排好序的可拖拽目录清单，直接在 App Store Connect 网页端拖入即可。
- **若已配置 API Key**：执行 `asc screenshots upload ... --replace --dry-run`，打印每个语言、每个设备槽位将新增/保留/删除的精确预览清单。

#### 2. 确认无误后正式上传到 App Store Connect
```bash
python3 <skill_dir>/scripts/validate_and_upload.py \
  --config .asc/screenshots-release.json \
  --repo-root . \
  --execute --replace --confirm
```
- 如仅追加新图、不动线上旧图，将 `--replace --confirm` 改为 `--skip-existing`。
- 如单次批量上传 ≥ 4 个语种，建议追加 `--no-wait` 防止轮询消耗 API 小时配额。
- 上传完毕后，使用 `asc screenshots list --app <APP_ID> --version <VER> --locale zh-Hans` 或 App Store Connect 网页预览工具复核外屏/内屏展示效果（确认 **Made for iPhone Duo** 徽章生效）。

---

## 注意事项与排障速查

1. **禁止将 `.p8` 私钥或含明文凭证的配置文件提交到 Git**；私钥统一存放在 `~/.asc/private_keys/` 并 `chmod 600`，或直接由 `asc auth login` 写入 macOS 钥匙串。
2. **禁止在编译含 CloudKit / App Group 的 App 时加 `CODE_SIGNING_ALLOWED=NO`**，否则模拟器启动初始化 `CKContainer` 会触发 `SIGTRAP` 崩溃（`capture_simulators.py --build` 已内置遵守此规则）。
3. **单集合上限 10 张**：`IPHONE_DUO` 槽位同时承载外屏与内屏截图，建议外屏 3–5 张 + 内屏 3–5 张（合计 ≤ 10 张），既完整展示双屏形态又满足官方上限。
