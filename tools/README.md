# tools/ · 跨引擎静态体检与音视频真值门禁

`court/` 管制度与证据链，`skills/` 管作业规范，`tools/` 把跨项目反复踩出的**工程假象与翻车模式**写成零三方 Python 依赖的确定性脚本。

| 脚本 | 依赖 | 拦什么 |
| --- | --- | --- |
| [`pitfall_doctor.py`](pitfall_doctor.py) | Python 3 标准库 | `>650` / `>1000` 行巨石文件、`catch` 静默退回 `Canvas2D` 假舞台、`ffmpeg -f gdigrab` 全屏抓屏、手搓大量 `sin/cos` 骨骼欧拉角、Godot `[autoload]` 被 `export_presets.cfg` 排除秒崩、薄地板隧穿、H5 外链 CDN 与 `>=1MB` 入口 HTML |
| [`audio_truth_qc.py`](audio_truth_qc.py) | Python 3 标准库 + `ffmpeg`/`ffprobe` | `20~35s` 实机一镜到底录屏缺音轨/假静音轨（`<= -65 LUFS`）、`> -0.1 dBTP` 削波、空闲态持续电流嗡鸣底噪、`550~4000Hz` 纯正弦波 `Oscillator` 电子蜂鸣假拟音、`setInterval` 等间隔定时器机关枪脉冲音、MJPEG 转码遗留 `yuvj420p` |
| [`../skills/game-de-ai/scripts/copy_scan.py`](../skills/game-de-ai/scripts/copy_scan.py) | Python 3 标准库 | G01–G17 玩家可见文案门禁：单屏字墙、连接词/客服/宣传腔、伪口语脏话与生猛比喻堆砌（G15）、句号癌与 UI 尾句号（G16）、零元指令废话（G17） |

## 常用命令

```bash
# 1. 开工或合并前做跨引擎静态体检（存在 HIGH 隐患返回 exit 1）
python tools/pitfall_doctor.py /path/to/game-repo --fail-on-high

# 2. 动态项目交付前校验 20~35s 一镜到底有声实机录屏
python tools/audio_truth_qc.py gameplay_proof.mp4 --gameplay-proof --strict-yuv420p

# 3. 商店长实机视频 / 宣传片响度与像素格式母版自检
python tools/audio_truth_qc.py showcase_140s.mp4 --bgm-continuous --strict-yuv420p
```
