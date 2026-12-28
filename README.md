# 必应壁纸自动化工具（BWAT）

> **Bing Wallpaper Automation Tool** —— 零常驻、无广告、纯标准库的必应每日壁纸工具（Windows）。
> 跑完即退出：常驻内存 0，每天只活跃几秒。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![Windows](https://img.shields.io/badge/Windows-10%2F11-0078D6)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
[![Blog](https://img.shields.io/badge/Blog-996xq.cn-orange)](https://996xq.cn)

## 为什么做这个

官方 Bing Wallpaper 图美免费，但托盘常驻，且带推广行为：作者就遇到过打开浏览器时被自动附带打开一个必应搜索页（社区反馈类似现象多与必应推广扩展有关）；它还会在你点击桌面时自动用默认浏览器打开必应网页——2025-10 版本加入"点击桌面打开必应"开关，2026-10 被媒体报道。

BWAT 的答案是**跑完即退出**：无托盘、无后台进程、无弹窗。由 Windows 任务计划程序按时间点网格拉起，下载、设壁纸、退出，全程秒级。

## 特性

- **每日必应图自动更换**：UHD / 1080p / 1366×768 / 800×480 固定档位 + `auto`（按主屏物理分辨率自动选择）
- **内容幂等守卫**：以"最新图是否已应用"为判据，天然兼容必应不定时刷新；重复运行秒退，不重复下载
- **首次双击即完成一切**：生成配置 → 注册计划任务 → 更换壁纸。无 CLI、无安装向导、无 GUI
- **可靠调度**：网格轮询 + 登录延迟触发 + 错过补跑；fail-fast，无守护进程、无长退避
- **任务自愈**：任务被删、目录被移动、调度配置变更 → 下次运行自动重注册
- **配置文件**：首跑自动生成，损坏自愈，白名单校验
- **可观测**：滚动日志 + `state.json`，成功 / 失败 / 原因一目了然
- **绿色轻量**：单目录、零第三方依赖（100% Python 标准库）；卸载 = 删两条任务 + 删目录

## 环境要求

- Windows 10 / 11
- Python 3.9+（**官网安装版**，含 `pythonw.exe`；开发与验收环境 3.13）
- 无需 `pip install` 任何包

> 注：Microsoft Store 版 Python 的路径别名在计划任务场景有兼容问题，建议使用官网安装版。

## 30 秒上手

1. 新建一个可写目录（如 `D:\Tools\BWAT`），把 [`bwat.py`](bwat.py) 放进去
2. 双击 `bwat.py`（若 `.py` 被关联到编辑器，在该目录执行 `python bwat.py`）
3. 首次运行会生成配置、注册计划任务、更换壁纸，并暂停显示结果——按回车退出

完事，之后全自动。首跑预期输出（示例）：

```text
2026-12-27 10:07:03 INFO 已生成默认 config.json
2026-12-27 10:07:04 INFO 计划任务已注册/更新（BWAT-Daily / BWAT-Logon）
2026-12-27 10:07:06 INFO 已更换：20261227 [uhd]（3.4 MB，清理 0 张，耗时 2.3s）……（图片说明与版权）

首次运行结束（结果见上方日志），按回车退出…
```

之后的日常：默认每天 08:07 起每 2 小时检查一次（持续 12 小时，随机错峰 ≤10 分钟），登录时延迟 2 分钟补跑一次；无变化约 1 秒退出，睡眠中不唤醒电脑。全部可在配置中调整。

## 目录结构

```text
BWAT/
├─ bwat.py          # 唯一程序文件
├─ config.json      # 配置（首跑自动生成）
├─ state.json       # 运行状态（原子写）
├─ bwat.log         # 滚动日志（1MB×2，含 .1/.2）
└─ images/          # 壁纸缓存（默认保留 7 张）
   └─ bing_YYYYMMDD_xxxxxxxx.jpg
```

## 文档

| 想了解 | 去哪 |
|---|---|
| 改参数 / 查状态 / 出问题了 | [docs/usage.md](docs/usage.md) —— 配置全表、生效语义、排障表 |
| 为什么这么设计 | [docs/design.md](docs/design.md) —— 决策记录、边缘情况、威胁模型 |
| 版本历史与已知问题 | [CHANGELOG.md](CHANGELOG.md) |

## 卸载

```cmd
schtasks /Delete /TN BWAT-Daily /F
schtasks /Delete /TN BWAT-Logon /F
```

然后删除工具目录即可，无其他残留。

## 声明与许可

- **非官方工具**，与微软无关。Bing / 必应为微软商标，此处仅用于描述图片来源。
- **图片版权**：壁纸来自必应每日图接口，版权归必应及原作者，**仅限个人桌面使用**；图片**不受本仓库 MIT 许可管辖**，请勿再分发或商用。
- **代码许可**：[MIT](LICENSE) © 2026 淘金的小宇（tjdxy）

---

作者：淘金的小宇 · [GitHub @tjdxy](https://github.com/tjdxy) · [博客 996xq.cn](https://996xq.cn)
