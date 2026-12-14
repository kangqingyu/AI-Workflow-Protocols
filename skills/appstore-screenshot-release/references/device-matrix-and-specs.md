# App Store Connect 设备槽位、像素规格与套壳映射表（2026 校验版）

> 以下全部 `displayType`、像素尺寸与套壳设备 ID 均已通过本机 **Xcode 27.2** 与 **`asc 7.18.0` (`asc screenshots sizes --all` / `asc screenshots list-frame-devices`)** 实测校验。

---

## 1. 默认 4 大核心设备槽位（跨 App 通用标配）

| 配置 Slot Key | App Store Connect `--device-type` | 官方接受像素（竖屏 / 横屏） | 推荐本机模拟器 | `simctl` 显示屏参数 | Koubou / `asc frame --device` | 支持机身配色 (`--frame-color`) |
|---|---|---|---|---|---|---|
| `iphone-duo-outer` | `IPHONE_DUO` (`APP_IPHONE_DUO`) | **`1398 × 2034`** / `2034 × 1398` | `iPhone Duo`（折叠态） | `--display=1` | `iphone-duo-outer` / `-landscape` | `night-sky`（默认）, `star-white` |
| `iphone-duo-inner` | `IPHONE_DUO` (`APP_IPHONE_DUO`) | **`2007 × 2853`** / `2853 × 2007` | `iPhone Duo`（展开态） | `--display=3` | `iphone-duo-inner` / `-landscape` | `night-sky`（默认）, `star-white` |
| `iphone-69` | `IPHONE_69` (`APP_IPHONE_69`) | **`1320 × 2868`** / `1290 × 2796` / `1260 × 2736`（及对应横屏） | `iPhone 18 Pro Max`（或 `17 Pro Max`） | 无需指定 | `iphone-17-pro-max` | `silver`（默认）, `cosmic-orange`, `deep-blue` |
| `ipad-13` | `IPAD_PRO_3GEN_129` (`APP_IPAD_PRO_3GEN_129`) | **`2064 × 2752`** / `2048 × 2732`（及对应横屏） | `iPad Pro 13-inch (M5)`（或 M4） | 无需指定 | `ipad-pro-13` | `silver`（默认）, `space-gray` |

> **关键说明（iPhone Duo 同一 `APP_IPHONE_DUO` 槽位规则）**：
> - 在 App Store Connect API 中，iPhone Duo 外屏（`1398 × 2034` / `2034 × 1398`）与内屏（`2007 × 2853` / `2853 × 2007`）均归属 **`APP_IPHONE_DUO`**（`--device-type IPHONE_DUO`），由 Apple 后台依据分辨率自动区分外屏与内屏，单个集合上限 **10 张**。
> - 上传合格的 `IPHONE_DUO` 截图后，App Store 商品页会自动解锁 **"Made for iPhone Duo"** 专属徽章。
> - 如果只需要单个 `IPHONE_DUO` 集合同时包含外屏和内屏，请将二者归并至同一上传目录（例如 `01_outer_...png`、`02_inner_...png`，总张数 ≤ 10）；若分别预览/分批导出，脚本会同时输出按 `slot` 分目录和按 `asc_upload/<device_type>/<locale>/` 合并好的目录。

---

## 2. 常见扩展设备槽位（按需开启）

| Slot Key | `--device-type` | 官方像素（竖屏） | Koubou `--device` |
|---|---|---|---|
| `iphone-61` | `IPHONE_61` | `1206 × 2622` / `1179 × 2556` | `iphone-17-pro` / `iphone-17` |
| `iphone-65` | `IPHONE_65` | `1284 × 2778` / `1242 × 2688` | `iphone-17-pro-max` |
| `ipad-11` | `IPAD_PRO_3GEN_11` | `1668 × 2420` / `1668 × 2388` / `1488 × 2266` | `ipad-pro-11` |

随时可通过以下命令查询最新版 `asc` 支持的全部尺寸与套壳列表：
```bash
asc screenshots sizes --all
asc screenshots list-frame-devices --output json
```

---

## 3. App Store Connect 硬性文件门禁

1. **格式**：仅支持 `.png` 或 `.jpg` / `.jpeg`，且文件实际编码必须与后缀一致。
2. **禁止透明通道（Alpha）**：任何带透明通道的 RGBA PNG 都会被 App Store Connect 拒绝（`asc screenshots validate` 会直接报错）。所有套壳成图在归档前必须拍平为 **RGB（无 Alpha）**。
3. **像素精确匹配**：套壳合成后的画布最终分辨率必须精确等于上表中的某个官方像素尺寸（例如外屏 `1398 × 2034`，内屏 `2007 × 2853`），不能偏大或偏小 1 像素。
4. **数量与去重**：每个 `locale × device-type` 集合 `1 ~ 10` 张，不允许像素内容完全重复的图片。
5. **命名决定排序**：`asc screenshots upload` 与网页端批量拖拽均按文件名字典序排列，统一使用 `01_<screen>.png`、`02_<screen>.png` 两位数字前缀。

---

## 4. 常用多语言 Locale 映射表（App Store Connect 标准码 vs iOS 启动参数）

| App Store Connect Locale | `-AppleLanguages` | `-AppleLocale` | 说明 |
|---|---|---|---|
| `zh-Hans` | `(zh-Hans)` | `zh_Hans_CN` | 简体中文 |
| `en-US` | `(en)` | `en_US` | 美式英语 |
| `zh-Hant` | `(zh-Hant)` | `zh_Hant_TW` | 繁体中文 |
| `ja` | `(ja)` | `ja_JP` | 日语 |
| `ko` | `(ko)` | `ko_KR` | 韩语 |
| `de-DE` | `(de)` | `de_DE` | 德语 |
| `fr-FR` | `(fr)` | `fr_FR` | 法语 |
| `es-ES` | `(es)` | `es_ES` | 西班牙语 |
| `pt-BR` | `(pt-BR)` | `pt_BR` | 巴西葡萄牙语 |

> 若某个 App 内部存在自定义语言持久化键（非系统默认跟随），可在该 App 的 `screenshots-release.json` 的 `locales.<locale>.extraLaunchArgs` 中追加 `["-YourUserDefaultsKey", "value"]`。
