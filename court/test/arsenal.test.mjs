// arsenal.test.mjs — 跨引擎静态体检器 (pitfall_doctor.py)、文案门禁 (copy_scan.py G01–G17)
// 与音轨真值检测器 (audio_truth_qc.py) 的确定性回归测试。每一条都先造违规夹具断言被拦，再验干净夹具放行。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, '../..');
const COPY_SCAN = path.join(REPO_ROOT, 'skills/game-de-ai/scripts/copy_scan.py');
const PITFALL_DOCTOR = path.join(REPO_ROOT, 'tools/pitfall_doctor.py');
const AUDIO_TRUTH_QC = path.join(REPO_ROOT, 'tools/audio_truth_qc.py');

function findPython() {
  for (const bin of ['python3', 'python']) {
    const r = spawnSync(bin, ['-c', 'import sys; assert sys.version_info >= (3, 9)'], {
      encoding: 'utf8',
    });
    if (r.status === 0) return bin;
  }
  throw new Error('需要 Python >= 3.9 运行工具链测试');
}

const PY = findPython();

test('copy_scan G15/G16/G17：拦截伪口语脏话、句号癌、UI 尾句号与元指令废话', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gda-copy-'));
  const badJson = path.join(dir, 'bad.json');
  const outJson = path.join(dir, 'report.json');
  fs.writeFileSync(
    badJson,
    JSON.stringify([
      { id: 'btn1', type: 'button', text: '确认。' },
      { id: 'tut1', type: 'tutorial', text: '请按 WASD 移动角色，点击下方按钮领取买牌钱' },
      { id: 'nar1', type: 'narration', text: '晚七点半。冷雨落下。他推开门。屋里没人。' },
      { id: 'dlg1', type: 'dialogue', text: '老子这把牌他妈的直接吊打全场' },
    ]),
    'utf8',
  );

  const r = spawnSync(PY, [COPY_SCAN, '--json', badJson, '--out', outJson, '--fail-on-p1'], {
    encoding: 'utf8',
  });
  assert.equal(r.status, 1, `期望 --fail-on-p1 返回 1，实际=${r.status}\n${r.stdout}\n${r.stderr}`);
  const rep = JSON.parse(fs.readFileSync(outJson, 'utf8'));
  assert.ok(rep.summary.by_rule.G15 >= 1, '应命中 G15 伪口语脏话');
  assert.ok(rep.summary.by_rule.G16 >= 2, '应命中 G16 UI 尾句号与碎句号癌');
  assert.ok(rep.summary.by_rule.G17 >= 1, '应命中 G17 零元指令');
});

test('copy_scan：具体动作叙事与带占位符的干净文案在 --fail-on-p1 下放行', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gda-copy-ok-'));
  const okJson = path.join(dir, 'ok.json');
  fs.writeFileSync(
    okJson,
    JSON.stringify([
      { id: 'btn_ok', type: 'button', text: '押注开牌' },
      { id: 'choice_ok', type: 'choice', text: '把铜钱推过桌面刻痕' },
      {
        id: 'nar_ok',
        type: 'narration',
        text: '击锤卡在半程，弹巢里还剩最后一发铅弹，{player_name}把枪管压回毡布桌面。',
      },
    ]),
    'utf8',
  );

  const r = spawnSync(PY, [COPY_SCAN, '--json', okJson, '--out', '-', '--fail-on-p1'], {
    encoding: 'utf8',
  });
  assert.equal(r.status, 0, `干净文案不应被拦截:\n${r.stdout}\n${r.stderr}`);
});

test('copy_scan G14：跨平台商店 Markdown 残留他站导流词在 --fail-on-p0 下被拦截', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gda-md-'));
  const md = path.join(dir, 'store.md');
  fs.writeFileSync(md, '# 商店简介\n\n本作首发于 Bilibili Toy，欢迎试玩。\n', 'utf8');

  const r = spawnSync(
    PY,
    [COPY_SCAN, '--markdown', md, '--platform', 'taptap', '--out', '-', '--fail-on-p0'],
    { encoding: 'utf8' },
  );
  assert.equal(r.status, 1);
});

test('pitfall_doctor：拦截 >1000 行巨石源码、WebGL 静默退回 2D、gdigrab、Godot autoload 排除崩溃与 H5 外链', () => {
  const repo = fs.mkdtempSync(path.join(os.tmpdir(), 'gda-pitfall-bad-'));
  fs.mkdirSync(path.join(repo, 'src'), { recursive: true });
  fs.mkdirSync(path.join(repo, 'tools'), { recursive: true });

  // 1) >1000 行巨石 + WebGL catch -> Canvas2D 静默假降级
  const monolithLines = [
    'export function bootStage(canvas) {',
    '  try {',
    '    return new WebGLRenderer({ canvas });',
    '  } catch (err) {',
    "    return canvas.getContext('2d');",
    '  }',
    '}',
  ];
  for (let i = 0; i < 1010; i += 1) {
    monolithLines.push(`export const STEP_${i} = ${i};`);
  }
  fs.writeFileSync(path.join(repo, 'src/game_monolith.js'), monolithLines.join('\n'), 'utf8');

  // 2) gdigrab 违规抓全屏脚本
  fs.writeFileSync(
    path.join(repo, 'tools/record_bad.ps1'),
    'ffmpeg -f gdigrab -framerate 30 -i desktop out.mp4\n',
    'utf8',
  );

  // 3) Godot autoload 被 export_presets.cfg 排除
  fs.writeFileSync(
    path.join(repo, 'project.godot'),
    '[application]\nconfig/name="Demo"\n\n[autoload]\nDevBridge="*res://autoload/dev_bridge.gd"\n',
    'utf8',
  );
  fs.writeFileSync(
    path.join(repo, 'export_presets.cfg'),
    '[preset.0]\nname="Windows Desktop"\nplatform="Windows Desktop"\nexclude_filter="autoload/*,tests/*"\n',
    'utf8',
  );

  // 4) H5 外链 CDN
  fs.writeFileSync(
    path.join(repo, 'index.html'),
    '<!doctype html><html><head><meta name="viewport" content="width=device-width"><script src="https://cdn.example.com/three.min.js"></script></head></html>',
    'utf8',
  );

  const r = spawnSync(PY, [PITFALL_DOCTOR, repo, '--json', '--fail-on-high'], { encoding: 'utf8' });
  assert.equal(r.status, 1, `期望命中 HIGH 返回 1:\n${r.stdout}\n${r.stderr}`);
  const res = JSON.parse(r.stdout);
  const codes = new Set(res.findings.map((f) => f.code));
  assert.ok(codes.has('MONOLITH_OVER_1000_LINES'), '应检出 >1000 行巨石文件');
  assert.ok(codes.has('WEBGL_SILENT_2D_FALLBACK'), '应检出 WebGL 静默退回 Canvas2D');
  assert.ok(codes.has('FORBIDDEN_GDIGRAB_CAPTURE'), '应检出 gdigrab 全屏抓屏');
  assert.ok(codes.has('GODOT_AUTOLOAD_EXCLUDE_CRASH'), '应检出 Godot autoload 导出排除崩溃');
  assert.ok(codes.has('H5_EXTERNAL_CDN_LEAK'), '应检出 H5 外部 CDN 依赖');
});

test('pitfall_doctor：模块化干净工程在 --fail-on-high 下零 HIGH 通过', () => {
  const repo = fs.mkdtempSync(path.join(os.tmpdir(), 'gda-pitfall-ok-'));
  fs.mkdirSync(path.join(repo, 'src'), { recursive: true });
  fs.writeFileSync(path.join(repo, 'src/app.js'), 'export const READY = true;\n', 'utf8');
  fs.writeFileSync(
    path.join(repo, 'index.html'),
    '<!doctype html><html><head><meta name="viewport" content="width=device-width"></head><body><script src="./src/app.js"></script></body></html>',
    'utf8',
  );

  const r = spawnSync(PY, [PITFALL_DOCTOR, repo, '--json', '--fail-on-high'], { encoding: 'utf8' });
  assert.equal(r.status, 0, `干净工程不应报 HIGH:\n${r.stdout}\n${r.stderr}`);
  const res = JSON.parse(r.stdout);
  assert.equal(res.high_count, 0);
});

test('audio_truth_qc：精确识别 2450Hz 纯正弦电子蜂鸣、持续电流底噪与 250ms 定时器脉冲，放行自然动态拟音', () => {
  const pyCode = `
import importlib.util, json, math, random
spec = importlib.util.spec_from_file_location("audio_truth_qc", ${JSON.stringify(AUDIO_TRUTH_QC)})
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

sr = 16000
# 1) 2450Hz 纯正弦电子蜂鸣 (0.3s 爆发 + 静音)
sine = [int(12000 * math.sin(2 * math.pi * 2450.0 * i / sr)) if 2000 <= i < 6800 else 0 for i in range(sr * 2)]
r_sine = mod.analyze_pcm_samples(sine, sr=sr)

# 2) 持续低频电流嗡鸣底噪 (全程恒定 -22 dBFS 窄动态)
hum = [int(2600 * math.sin(2 * math.pi * 120.0 * i / sr)) for i in range(sr * 2)]
r_hum = mod.analyze_pcm_samples(hum, sr=sr)

# 3) 固定 250ms setInterval 定时器脉冲串 (8 次宽带噪声短脉冲)
rng = random.Random(42)
pulse = [0] * (sr * 3)
for k in range(8):
    st = int((0.20 + k * 0.25) * sr)
    for j in range(int(0.03 * sr)):
        pulse[st + j] = rng.randint(-18000, 18000)
r_pulse = mod.analyze_pcm_samples(pulse, sr=sr)

# 4) 自然非等间隔宽带拟音 + 干净空闲静音室底
clean = [0] * (sr * 3)
for t_sec in (0.18, 0.51, 1.15, 1.42, 2.28):
    st = int(t_sec * sr)
    for j in range(int(0.045 * sr)):
        decay = math.exp(-j / (0.015 * sr))
        clean[st + j] = int(rng.randint(-20000, 20000) * decay)
r_clean = mod.analyze_pcm_samples(clean, sr=sr)

print(json.dumps({"sine": r_sine, "hum": r_hum, "pulse": r_pulse, "clean": r_clean}))
`;
  const r = spawnSync(PY, ['-c', pyCode], { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  const out = JSON.parse(r.stdout);
  assert.ok(out.sine.pure_beep_hits >= 1, '应检出 2450Hz 纯正弦电子蜂鸣');
  assert.ok(
    out.hum.warnings.some((w) => w.includes('底噪异常')),
    '应检出持续电流嗡鸣底噪',
  );
  assert.equal(out.pulse.timer_pulse_ms, 250, '应检出 250ms 等间隔定时器机关枪脉冲');
  assert.equal(out.clean.warnings.length, 0, `自然动态拟音应零误报: ${JSON.stringify(out.clean.warnings)}`);
});
