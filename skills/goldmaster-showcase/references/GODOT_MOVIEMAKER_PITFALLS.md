# Godot 4 Movie Maker & 商店物料自动化 14 大实战暗坑与标准解法

本手册记录在 Windows + Godot 4.x + FFmpeg 8.x 环境下全自动采集 `1920×1080` 商店截图与 `2分+` 有声实机视频时踩过的真实根因与确定性解法。

---

## 1. Windows PowerShell 调用 `godot.exe` 瞬间返回导致截图/录屏未落盘
- **根因**：官方 `godot.exe` 为 Windows GUI 子系统可执行文件；在 PowerShell 中直接 `& godot.exe ...` 会异步脱钩返回 `exit 0`，后续脚本会读到旧图或空文件。
- **解法**：一律通过 Python `subprocess.run([godot_exe, ...], capture_output=True, text=True, timeout=420)` 同步阻塞调用并完整捕获 `stdout/stderr`。

## 2. `--write-movie` 报 `CrashHandlerException: signal 8` 崩溃退出
- **根因**：工程开启 GDScript 严格类型检查时，录制脚本对动态节点属性使用 `:=`（如 `var sk := wr.current_stage_key`）会触发 Parse Error；主循环 `0` 帧退出时 Godot 4 `MovieWriterMJPEG` 收尾发生除零异常（`signal 8`）。
- **解法**：
  1. `tools/` 录制脚本读取动态属性一律显式声明静态类型（`var sk: String = str(wr.current_stage_key)`）；
  2. 全量渲染前必跑 `--quit-after 85 -- --seg=1 --smoke` 2 秒冒烟验证。

## 3. CLI 参数位置放错导致 `--quit-after` 失效卡死
- **根因**：`--` 之后的参数归用户脚本（`OS.get_cmdline_user_args()`），引擎不再解析。
- **解法**：`--write-movie`、`--fixed-fps 30`、`--quit-after <帧上限>`、`--resolution 1920x1080` 必须全部放在 `--` **之前**；自定义分段参数 `--seg=1` 放在 `--` **之后**。

## 4. `await physics_frame` + `await process_frame` 串联导致视频时长翻倍或漂移
- **根因**：默认物理帧率 `60Hz`，而 `--fixed-fps 30` 视频帧率 `30Hz`（每渲染 1 帧跑 2 个物理步）。串联等待两个信号会错失帧节拍。
- **解法**：连接 `process_frame.connect(func(): _rendered_frames += 1)`，所有等待与定帧收尾统一只 `await process_frame`，确保 `N` 次等待严格等于 `N / 30.0` 秒。

## 5. 存档全屏配置反咬 `1920×1080` 录制视口
- **根因**：脚本初始化设了 `1920×1080` 窗口，但加载全局会话时若默认设置含 `fullscreen = true`，在 `2K/4K/125% DPI` 屏幕上会被切回原生比例产生黑边或偏移裁切。
- **解法**：先关闭偏好持久化（`persist_prefs = false`），显式设 `fullscreen = false` 与 `muted = false`，再锁定 `WINDOW_MODE_WINDOWED` + `WINDOW_FLAG_BORDERLESS` + `Vector2i(1920, 1080)`。

## 6. FFmpeg 传了 `-pix_fmt yuv420p` 但成品仍是 `yuvj420p`
- **根因**：Godot MJPEG `.avi` 色彩范围为 `pc`（Full Range `0..255`）。FFmpeg 8.x 在未指定色彩范围转换时会保留 `yuvj420p` 标记，部分平台审核器或旧解码器会判格式不符或画面发灰。
- **解法**：滤镜链显式转换色域范围并加输出标记：
  ```text
  scale=1920:1080:in_range=pc:out_range=tv:flags=lanczos,fps=30,format=yuv420p,setrange=tv,setsar=1
  ```
  编码参数同步加上 `-pix_fmt yuv420p -color_range tv`。

## 7. AAC 有损编码峰值过冲导致 `max_volume: -0.0 dB` 削波
- **根因**：PCM 限幅在 `0.88 (-1.1 dB)` 时，经 AAC 心理声学变换重建波形后仍会产生 `1~1.2 dB` 过冲触顶 `0.0 dB`。
- **解法**：在 `concat` 汇总音轨后挂载 `alimiter=limit=0.76:level=disabled`（约 `-2.4 dB` 限幅门限），AAC 成品实测峰值稳定落在 `-1.5 dB` 左右，零 `0 dB` 削波。

## 8. 多段拼接用 `xfade / acrossfade` 引发长片尾段音画不同步
- **根因**：多路 `xfade` 级联对时间戳计算易产生帧舍入累积误差。
- **解法**：每段独立先做 `0.10s` 首尾 `fade` + `afade`（锁死单段内部音画等长），再用 `concat=n=5:v=1:a=1` 硬拼接，既有 `0.20s` 干脆暗场过渡，又保证 `0.000ms` 绝对同步。

## 9. 摆拍时进房被动或机关相位误关警戒光锥
- **根因**：① 预设带了进房短暂盲区被动，前 `2.5s` 内强制隐藏了敌方光锥；② 摆拍替身刚好踩在遮光踏板上；③ 频闪机位亮灯窗口短，等待帧数刚好落在熄灭区间。
- **解法**：特写摆拍帧前显式清零进房盲区计时、移开被误踩踏板、将频闪机位锁定在常亮相位中段。

## 10. 录制战败演出时误入「二次抢救池」而非主战场死亡特写
- **根因**：游戏带有首次空血进抢救关容错机制（`rescue_count == 0`），撞上机关瞬间切去黑底抢救房，录不到主战场定格死亡画面。
- **解法**：专门展示战败演出的分段初始化时显式标记抢救机会已用完（`rescue_count = 1`），即可当场触发主战场战败演出。

## 11. 跨房间过桥走位帧预算不足导致下一房高潮没录上
- **根因**：房间中心距 `21m`、移速 `3.68 m/s` 时，走完过桥进门至少需 `4.8s`（`145` 帧）；只给 `80` 帧会导致角色还在走廊就切下一阶段。
- **解法**：按 `门口 -> 桥中 -> 下房入口` 三段路点引导，按真实距离 `dist / speed * 30 + 45` 给足帧预算，并校验房间切换已完成。

## 12. 拟人平滑 AI 走位防顶墙抽搐公式
- 每帧用 `PhysicsDirectSpaceState3D.intersect_ray` 朝目标方向扇形发射 `9` 条 `1.5m` 探路射线（`0°, ±23°, ±47°, ±72°, ±100°`），综合打分：`畅通率 * 2.35 + 目标朝向点积 * 1.30 + 惯性朝向点积 * 0.42 - 危险区/近敌惩罚`，再对输出矢量做 `steer_vec = steer_vec.lerp(target_vec, 0.24)` 低通平滑。

## 13. UI 模拟悬停严禁调用 `Input.warp_mouse` 抢夺桌面物理鼠标
- **解法**：构造 `InputEventMouseMotion`（`position = btn.get_global_rect().get_center()`）调用 `root.push_input(mm)` 配合 `btn.grab_focus()`，完整触发悬停高亮与音效且不干扰前台物理鼠标。

## 14. 自动化拍摄严禁污染玩家真实存档与正式发行包
- 录制脚本全程置于 `tools/`（由 `export_presets.cfg` 排除在 `.pck` 外），启动即开内存态存档隔离，收尾必核 `git status --short` 与正式发行 `.zip` 的 `SHA-256`。
