# 更新日志

本文件记录 BWAT（必应壁纸自动化工具）所有值得关注的变更。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本 2.0.0](https://semver.org/lang/zh-CN/)。

范围与版本策略：每个版本开发前冻结功能清单；新想法先进入 [design.md 候选池](docs/design.md)，经 Issue 讨论与评审后排入版本；已交付内容以本文件为准。候选池是路线图，不是承诺。

## [Unreleased]

暂无已排期变更。候选方向见 [design.md §7.2](docs/design.md)。

## [0.1.0] - 2026-12-27

> 首个公开版本（文档中简称 v0.1）。2026-12-27 七项验收全部通过（清单见 [design.md §8.2](docs/design.md)）；必应 API 与 UHD 可用性于 2026-12-24 实测验证。

### Added

- 必应每日图自动下载并设为桌面壁纸；内容幂等守卫（按 urlbase 判定"最新图已应用"），兼容必应不定时刷新，重复运行秒退、不重复下载。
- 首次双击即完成全部安装：生成配置 → 注册计划任务 → 更换壁纸 → 暂停显示结果；无 CLI、无 GUI、无安装向导。
- 网格轮询调度：默认每日 08:07 起每 2 小时一次、持续 12 小时、随机错峰 ≤10 分钟；登录延迟 2 分钟触发；错过补跑；不唤醒睡眠；电池可运行。
- 任务自愈：每次运行核对任务存在性与调度指纹；任务被删、目录移动、调度配置变更 → 自动重注册。
- fail-fast 与降档链：失败即退出（退出码 1），元数据至多一次 15s 快速重试；下载按 uhd→1080→1366x768→800x480 逐档降级，每档一次不等待；失败保留旧壁纸。
- 清晰度档位（uhd / 1080 / 1366x768 / 800x480）与 auto（主屏物理分辨率判定，DPI 感知）；壁纸样式 fill / fit / stretch / center / span；地区 mkt 六市场。
- config.json：首跑自动生成、损坏自愈、白名单校验、非法项回退默认并告警；行为键下次运行生效，调度键下次运行自动重注册任务。
- 可观测性：滚动日志 bwat.log（1MB×2）+ state.json（原子写，含 last_result / last_error / installed_fingerprint）。
- 缓存与布局：保留最近 keep 张（默认 7），当前壁纸永不被删；文件名 = 日期 + urlbase 哈希（同日换图必然刷新）；绿色单目录（images/ 唯一子目录），零第三方依赖。

### Security

- 计划任务以当前用户 Interactive + Limited 运行，不提权、不存储凭据；不唤醒睡眠。
- 配置白名单校验，不开放 API 主机 / URL 键，未知键规范化移除，杜绝"改配置指向恶意源"。
- state 与图片原子写（`.tmp` / `.part` + `os.replace`），断电 / 强杀 / 并发不留半截文件。
- 强制 HTTPS + 系统 TLS 校验；核心 100% 标准库，供应链审计面最小。
- 提供可选哈希锁 wrapper 用法（certutil 基准只锁 bwat.py，config 不参与），见 [usage.md §8](docs/usage.md)。

### Known Issues

- **`.part` 孤儿文件**：下载写临时文件后、原子改名前被中断会残留 `bing_*.jpg.part`；清理只匹配 `*.jpg`，不会自动删除。可手动删除，不影响功能。候选修复：启动时清扫。
- **改 `resolution` 不重下当前图**：守卫按 urlbase 判定，档位变化不触发；当前图保持旧档位直到新图到来。临时办法：删 state.json 或对应图片强制重下。候选修复：state 记录已应用档位。
- **失败堆栈冗长**：`log.exception` 对常见网络错误也输出完整 traceback；排障先看 `last_error` 一行摘要。候选优化：网络类异常单行摘要，未知异常保留全栈。

> 另见 [usage.md §8](docs/usage.md)：可选哈希锁 wrapper 与任务自愈重注册的交互限制。

[Unreleased]: https://github.com/tjdxy/bing-wallpaper-automation-tool/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/tjdxy/bing-wallpaper-automation-tool/releases/tag/v0.1.0
