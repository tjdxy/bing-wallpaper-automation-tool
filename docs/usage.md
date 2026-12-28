# 使用与排障

适用版本：BWAT v0.1（2026-12-27 验收通过）。本文解决三件事：**怎么改、怎么查、坏了怎么办**。
原理与"为什么这么设计"见 [design.md](design.md)；版本历史见 [../CHANGELOG.md](../CHANGELOG.md)。

## 1. 安装与首次运行

1. 新建一个**可写**目录，例如 `D:\Tools\BWAT`。避开 `C:\Program Files`（写入需管理员权限）。
2. 把 `bwat.py` 放进去，双击运行。若 `.py` 被关联到编辑器，在该目录执行：
   ```cmd
   python bwat.py
   ```
3. 首次运行会依次：生成 `config.json` → 注册两个计划任务 → 更换壁纸 → 暂停显示结果，按回车退出。

首跑预期输出（示例）：

```text
2026-12-27 10:07:03 INFO 已生成默认 config.json
2026-12-27 10:07:04 INFO 计划任务已注册/更新（BWAT-Daily / BWAT-Logon）
2026-12-27 10:07:06 INFO 已更换：20261227 [uhd]（3.4 MB，清理 0 张，耗时 2.3s）……（图片说明与版权）

首次运行结束（结果见上方日志），按回车退出…
```

> 首跑即使断网也会先把任务注册好（任务自检先于网络操作）；换图失败不影响安装，联网后由网格自动补上。

**安装成功核对**：壁纸已更换；目录里出现 `config.json` / `state.json` / `images/`；`taskschd.msc` 里能看到 `BWAT-Daily` 与 `BWAT-Logon`。

## 2. 日常运行

装好后无需任何操作。默认调度：

| 项 | 默认行为 |
|---|---|
| 每日网格 | 08:07 起，每 2 小时一次，持续 12 小时（约到 20:07），每次随机错峰 0–10 分钟 |
| 登录触发 | 登录后延迟 2 分钟运行一次（等 WiFi、避开开机风暴） |
| 错过补跑 | 关机/睡眠错过的时间点，恢复后补跑一次即追到最新图 |
| 睡眠 | 不唤醒电脑 |
| 电池 | 电池供电可运行，切到电池不中断 |
| 并发/上限 | 忽略新实例（防重入）；单次执行上限 10 分钟（最坏链路约 3.75 分钟） |
| 任务自愈 | 每次运行快速核对任务；被删、目录移动、调度配置变更 → 自动重注册 |

成本与延迟：无变化时约 1 秒退出，仅一次几 KB 的元数据请求；**最坏换图延迟 = 网格间隔**（默认 2 小时），登录触发与补跑通常会更早。必应刷新时刻不固定，本工具不依赖具体钟点。

下载降档：所选档位失败立即降一档（uhd→1080→1366x768→800x480），每档一次、不等待；全部失败才记为本次失败，旧壁纸保留。

## 3. 配置文件全表

`config.json` 首跑自动生成。9 个键：

| 键 | 默认 | 取值范围 | 说明 |
|---|---|---|---|
| `mkt` | `"zh-CN"` | zh-CN / en-US / en-GB / ja-JP / de-DE / fr-FR | 地区版本，图与文案随市场不同 |
| `resolution` | `"auto"` | auto / uhd / 1080 / 1366x768 / 800x480 | uhd=3840×2160（部分图无此档，自动降级）；auto=主屏物理分辨率 ≥2560×1440 选 uhd，否则 1080（已做 DPI 感知，不受缩放误判） |
| `style` | `"fill"` | fill / fit / stretch / center / span | 填充 / 适应 / 拉伸 / 居中 / 跨区（多屏拼接） |
| `keep` | `7` | 整数 1–60 | 缓存保留张数；当前壁纸永不被删 |
| `start_time` | `"08:07"` | HH:MM（24 小时制） | 每日网格起点；`:07` 偏移避开整点高峰 |
| `interval_hours` | `2` | 整数 1–12 | 网格间隔 |
| `duration_hours` | `12` | 整数 1–24，且 ≥ interval | 网格持续时长 |
| `logon_delay_min` | `2` | 整数 0–30 | 登录触发延迟；0=不延迟 |
| `random_delay_min` | `10` | 整数 0–60 | 随机错峰上限；0=不随机 |

**校验规则**：
- 非法键值 → 该项回退默认 + 日志 WARNING，不中断运行。
- 文件损坏 / 非 JSON 对象 → 整体重建默认 + WARNING。
- 未知键 → 忽略并在规范化写回时移除。
- `duration_hours < interval_hours` → duration 回退默认 12。
- **不开放 API 主机 / URL 键**（安全边界，见 design.md 威胁模型）。

## 4. 生效语义（重要）

| 类别 | 键 | 生效方式 |
|---|---|---|
| 行为键 | mkt / resolution / style / keep | 下次运行即生效 |
| 调度键 | start_time / interval_hours / duration_hours / logon_delay_min / random_delay_min | 下次运行自动重注册任务 |

想立即生效：再双击一次（手动触发一次运行）。

> **⚠️ 改 `resolution` 不会重下当前图。** 守卫的判据是"最新图（urlbase）是否已应用"，档位变化不触发重下；当前图会保持旧档位，直到新图到来才按新档位下载。
> 想立即换档位：删除 `state.json`（或 `images/` 里对应图片）→ 下次运行强制重下。
> 对比：改 `mkt` 会改变 urlbase，通常立即触发重下。

## 5. 查看运行状态

**日志** `bwat.log`（1MB×2 滚动，含 `.1` / `.2`，UTF-8）。关键行：

| 日志文案 | 含义 |
|---|---|
| `已更换：<日期> [<档位>]（…）` | 成功换图 |
| `无变化（<日期>），秒退` | 守卫生效，正常空跑 |
| `档位 uhd 失败（…），立即降档` | 降级，非错误 |
| `任务注册失败（不阻塞换图，下次运行重试）` | 注册被拦，见排障表 |
| `运行失败` + 堆栈 | 本次失败，原因见堆栈与 state |

**状态** `state.json` 字段：

| 字段 | 含义 |
|---|---|
| `applied_urlbase` / `applied_enddate` / `applied_file` / `applied_at` | 当前已应用图的标识、日期、路径、时间 |
| `copyright` | 当前图说明与版权（博客截图署名用） |
| `last_result` | `ok` / `no-change` / `error` |
| `last_error` | 失败摘要（`异常类型: 消息`），排障先看这一行 |
| `last_attempt_at` | 最近一次运行时间 |
| `installed_fingerprint` | 任务注册指纹（脚本路径+pythonw 路径+调度键），自愈用 |

**计划任务结果**（`taskschd.msc` → 历史记录，或命令查询）：

```powershell
Get-ScheduledTaskInfo -TaskName BWAT-Daily | Select LastRunTime, LastTaskResult, NextRunTime
```

| 结果 | 含义 |
|---|---|
| `0x0` (0) | 成功 |
| `0x1` (1) | 脚本运行失败 → 看日志 / last_error |
| `0x2` (2) | 找不到脚本 → 常见于目录移动后未重跑 |
| `0x41301` | 正在运行 |
| `0x41303` | 尚未运行过 |

## 6. 排障表

| 症状 | 原因 | 处置 |
|---|---|---|
| 首跑断网，壁纸没换 | 网络未就绪 | 任务已装好；联网后网格/登录触发自动成功，或再双击一次 |
| 日志"任务注册失败" | 杀软拦截 PowerShell / 策略限制 | 换图不受影响；用 `taskschd.msc` 手动建任务，或临时放行后重跑（手动命令见下） |
| 双击打开了编辑器 | `.py` 文件关联问题 | 在目录执行 `python bwat.py`；或右键→打开方式→Python |
| 移动目录后不再换图 | 任务仍指向旧路径（结果 0x2） | 在新目录双击一次 → 指纹变化 → 自动重注册 |
| 想强制重下 / 立即换档位 | 守卫按 urlbase 判定 | 删 `state.json` 或对应图片 → 下次运行重下 |
| 报"未找到 pythonw.exe" | 精简/Store 版 Python | 安装官网完整版 Python（含 pythonw），重跑 |
| 连续多日失败，堆栈指向 JSON/键错误 | 必应接口结构变更 | 旧壁纸保留；看 last_error 确认，提 issue 等修复 |
| 改了配置没反应 | 未到下次运行 / 键值非法被回退 | 双击立即触发；查日志 WARNING 是否回退默认 |
| 日志说"已更换"但桌面没变 | 极罕见的资源管理器刷新问题 | 双击重跑；仍无效则注销重登 |
| `images/` 里有 `.part` 文件 | 下载中断残留 | 可手动删除，不影响运行（见 §9） |

**手动注册任务（兜底）**：杀软拦截时优先用 `taskschd.msc` 图形界面创建（参数：每日 08:07 起每 2h 重复 12h、随机延迟 10min；登录延迟 2min；错过补跑、10min 上限、忽略新实例、电池可运行、不唤醒；当前用户、不提权）。PowerShell 可用时也可执行：

```powershell
$pw = "C:\你的Python路径\pythonw.exe"       # 改成实际路径
$sc = "D:\Tools\BWAT\bwat.py"              # 改成实际路径
$action = New-ScheduledTaskAction -Execute $pw -Argument ('"{0}"' -f $sc)
$daily = New-ScheduledTaskTrigger -Daily -At "08:07"
$daily.Repetition = (New-ScheduledTaskTrigger -Once -At "08:07" -RepetitionInterval (New-TimeSpan -Hours 2) -RepetitionDuration (New-TimeSpan -Hours 12)).Repetition
$daily.RandomDelay = "PT10M"
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = "PT2M"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "BWAT-Daily" -Action $action -Trigger $daily -Settings $settings -Principal $principal -Force
Register-ScheduledTask -TaskName "BWAT-Logon" -Action $action -Trigger $logon -Settings $settings -Principal $principal -Force
```

> 手动注册只是应急；脚本下次运行会按 config 接管并对齐任务设置。

## 7. 卸载与迁移

**卸载**：

```cmd
schtasks /Delete /TN BWAT-Daily /F
schtasks /Delete /TN BWAT-Logon /F
```

再删除工具目录即可，无其他残留。

**迁移**：整个目录拷到新位置 → 在新位置双击一次 → 任务自动指向新路径 → 旧目录可删。若保留两份，任务只指向最后运行的那份。

## 8. 可选：哈希锁 wrapper

防脚本被篡改（威胁模型见 design.md）。config 不参与哈希，改参数不用重算基准。

1. 生成基准：`certutil -hashfile bwat.py SHA256`，记下哈希（大写无空格）。
2. 在工具目录放 `wrapper.bat`：

```bat
@echo off
set "EXPECTED_HASH=把首次算出的SHA256填这里"
set "SCRIPT=%~dp0bwat.py"
for /f "skip=1 tokens=* delims=" %%a in ('certutil -hashfile "%SCRIPT%" SHA256 ^| findstr /v "hash SHA256 CertUtil"') do set "CURRENT_HASH=%%a"
set "CURRENT_HASH=%CURRENT_HASH: =%"
if /i "%CURRENT_HASH%"=="%EXPECTED_HASH%" (
    "C:\你的Python路径\pythonw.exe" "%SCRIPT%"
) else (
    echo [%date% %time%] 警报：bwat.py 哈希不一致，已阻止执行 >> "%~dp0tamper_alert.log"
)
```

3. 在 `taskschd.msc` 里把两个任务的"操作"改为指向 `wrapper.bat`。
4. 每次修改 `bwat.py` 后重新生成基准哈希。

> **v0.1 注意**：任务自愈重注册时会把操作恢复为直接运行脚本，需重新手动指向 wrapper。此为当前版本限制，后续版本可考虑原生支持。

## 9. 已知行为与限制（v0.1）

| 项 | 说明 | 处置 / 候选修复 |
|---|---|---|
| 改 resolution 不重下当前图 | 守卫按 urlbase 判定，档位变化不触发 | 删 state/图片强制重下；候选：state 记录已应用档位 |
| `.part` 孤儿文件 | 下载写临时文件后、原子改名前被中断所致；清理只匹配 `*.jpg`，不会自动删 | 手动删除即可，占用极小；候选：启动时清扫 `*.part` |
| 失败堆栈冗长 | `log.exception` 对常见网络错误也输出完整 traceback | 属正常，便于定位；排障先看 `last_error` 一行；候选：网络异常单行摘要 |
