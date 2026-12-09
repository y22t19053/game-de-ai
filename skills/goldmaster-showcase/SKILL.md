---
name: goldmaster-showcase
description: >-
  独立游戏上架封盘终审（双重焊死调试台/作弊热键、UI 去蚂蚁字与防裁切收口、净室导出锁死 SHA-256）
  与零污染全自动 1080p 商店截图集 + 2分钟以上有声实机演示视频（Godot 4 Movie Maker 分段定帧 + 射线平滑 AI 走位 + FFmpeg 严格 yuv420p 合成）工作流。
  适用：上架前除后门与 UI 终审、封盘锁包、自动采集商店实机截图或离线渲染长实机视频。
  不适用：日常原型迭代、未定型的早期核心玩法试错。
---

# 封盘终审与零污染实机物料流水线（Gold-Master & Automated Showcase）

目标只有一条：**不破坏已验证的核心手感、不触碰玩家真实存档、不污染已封盘的正式包，分阶段交付正式发行包 + `1920×1080` 商店截图集 + `2分+` 有声实机 MP4。**

Godot 4 Movie Maker 与 FFmpeg 8.x 的 14 个实战暗坑速查见 [`references/GODOT_MOVIEMAKER_PITFALLS.md`](references/GODOT_MOVIEMAKER_PITFALLS.md)。

---

## 一、 强制两阶段切分（严禁把「改玩法」与「录长视频」混在同一轮）

1. **阶段 A — 封盘终审锁包（产出 `SHA-256`）**：收敛输入键位 ➔ 双重焊死调试台/作弊热键 ➔ UI 去蚂蚁字与防裁切收口 ➔ 跑全量无头回归 + `pitfall_doctor.py --fail-on-high` ➔ 净室导出无调试尾巴的正式 `.zip` 并记录 `SHA-256`。
2. **阶段 B — 零污染商店截图与长实机视频（100% 限死 `tools/`）**：硬锁正式工程目录（`scripts/`、`scenes/`、`data/`、`project.godot` 零修改），所有摆拍与 AI 走位脚本 100% 放在被 `export_presets.cfg` 排除的 `tools/` 内；完工后复核正式 `.zip` 的 `SHA-256` 分毫未动。

---

## 二、 阶段 A：封盘终审四道硬门禁

1. **输入奥卡姆剃刀与判定收口**：
   - 高频操控收敛在移动 + `2~3` 个正交核心动作键；战斗/潜行房内不塞半路按键商店或贴墙暗门（整备统一归拢幕间安全屋）。
   - 危险扇区/致死区必须**每物理帧持续检测区域内静止重叠目标**（不能只靠 `area_entered` 边缘信号，否则站在未激活区域内等机关开启会免疫）。
   - 删掉冗余按键后，同步清扫文案表、改键页、触屏按钮上的 PC 键位字母（如 `[E]`）及纸面按钮上的 `[ESC]` / `[R]` 生硬后缀。
2. **双重焊死调试台与作弊后门**：
   - 全仓清查跳关、秒胜、无敌、加钱、全解锁、自由视角及 `` ` `` / `~` / `F1~F10` 热键（仅保留 `F11` / `Alt+Enter` 全屏与 `Esc` 暂停）。
   - 在发行态（如 Godot `not OS.is_debug_build() or OS.has_feature("template")`）下，从**输入监听层 + UI 实例化层双重硬锁**，并写一条自动化断言验证发行态作弊指令 100% 失效。
3. **UI 去蚂蚁字与全局防裁切（Anti-Clipping）**：
   - **缩略格禁塞蚂蚁字**：多格墙只放 `>=14px` 短名 + 图标 + 进度圆点 `● ○`，完整机制文本（`16~18px`）与确认印章统一落到独立详情卡。
   - **外扩浮层画选中圈**：手绘红笔圈等超出卡片边界的标记，必须在 `clip_contents = false` 的外层画布绘制，防止边缘被容器一刀切齐；禁加常驻上下黑边遮幅（Cinema Letterbox）压挡 HUD。
   - **纯鼠标防死胡同**：暂停页（100% 冻结物理与计时）、结算单、图鉴、制作名单全部具备可点击的确认/返回实物按钮。
4. **净室导出**：
   - 导出包严禁混入 `.console.exe`、`tests/`、`tools/` 或废弃贴图；核对 `[autoload]` 脚本全部在包内可读，锁定发行包 `SHA-256`。

---

## 三、 阶段 B：零污染 `1920×1080` 商店实机截图集

1. **真实 GPU 视口锁定（禁 `--headless`、禁 `gdigrab` 抓全屏）**：
   - 强制无边框窗口化 `1920×1080` + `fullscreen = false`（避开 `2K/4K/125% DPI` 缩放黑边），开启内存态存档隔离（禁写 `user://` 真实存档）。
   - 支持 `--only-XX` 单张重拍（单张 `< 8s`），等 `frame_post_draw` 后直接抓取引擎根视口纹理落盘。
2. **每张必做肉眼穿帮复核**：
   - 进房被动/出生保护是否误关了敌方警戒光锥；
   - 频闪机关是否恰好落在熄灭相位；
   - 胜利演出与死亡结算单/旧横幅是否叠层打架；
   - 角色头顶是否刚好撞上顶棚横梁或前景遮挡物。

---

## 四、 阶段 C：全自动 `2分+` 1080p@30fps 有声实机长视频

1. **5 段定帧切片 + 2 秒冒烟前置**：
   - 拆为 `5` 段（单段 `18~45s`，总长 `135~155s`，满足主流商店 `>=120s` 实机门槛）。
   - 在 Windows 下用 Python `subprocess.run(..., capture_output=True)` 同步阻塞拉起 `godot.exe`（PowerShell 直接调 GUI 子系统 `godot.exe` 会后台脱钩提前返回）：
     ```text
     godot.exe --path . --resolution 1920x1080 --position 0,0 --write-movie seg1.avi --fixed-fps 30 --quit-after 1050 --script res://tools/record_gameplay.gd -- --seg=1
     ```
   - 先跑 `2s` `--smoke` 冒烟，确认零静态类型推断报错（0 帧退出会触发 `MovieWriterMJPEG` 除零 `signal 8`），帧计数只绑 `process_frame`。
2. **拟人平滑走位与无感 UI 悬停**：
   - 走位用多射线扇形探路 + 危险区斥力 + `lerp(..., 0.24)` 指数平滑驱动真实角色移动，跨房按真实距离留足帧预算（`dist / speed * 30`），严禁局内瞬移作弊。
   - UI 悬停通过 `root.push_input(InputEventMouseMotion)` 触发真实焦点动效与拟音，严禁调 `Input.warp_mouse` 抢夺创作者桌面鼠标。
3. **FFmpeg 严格 `yuv420p` 合成与防削波限幅**：
   - Godot MJPEG `.avi` 为 `yuvj420p (pc)` 全色域，必须显式做 `in_range=pc:out_range=tv,format=yuv420p,setrange=tv` + `-color_range tv`。
   - 每段独立做 `0.10s` 首尾 `fade` + `afade` 后再 `concat=n=5:v=1:a=1`（确保音画 `0.000ms` 零漂移），AAC 编码前挂 `alimiter=limit=0.76` 防心理声学过冲削波。
   - `finally:` 块内即刻清理数 GB 临时 `.avi`，对成片跑 `python tools/audio_truth_qc.py showcase.mp4 --bgm-continuous --strict-yuv420p` 并复核发行包 `SHA-256`。
