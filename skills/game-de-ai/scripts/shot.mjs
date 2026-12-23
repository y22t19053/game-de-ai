#!/usr/bin/env node
/**
 * preview-shot v2.0 —— 本机浏览器视觉预览截图（零依赖：node 内置 fetch/WebSocket + CDP）
 *
 * 支持单图模式 (`--url ... --out ...`) 与单次启动 Edge 多视口连拍矩阵 (`--url ... --matrix <dir>`)，
 * 注入 WebGL/Canvas2D 上下文探测、Runtime.exceptionThrown 异常采集与移动端 Toy 顶部 36px 安全区检测。
 */
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const TOOL = 'preview-shot';
const WIN = process.platform === 'win32';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const DEFAULTS = {
  width: 1440,
  height: 900,
  scale: 2,
  wait: 0,
  timeout: 30000,
  presets: 'desktop:1440x900@2,mobile:390x844@2,landscape:844x390@2',
};

const USAGE = `${TOOL} v2.0 —— 本机 Edge/Chrome 无头截图（零依赖，CDP）

用法:
  node shot.mjs --url <页面> --out <输出.png> [选项]
  node shot.mjs --url <页面> --matrix <输出目录> [--presets desktop:1440x900@2,mobile:390x844@2,landscape:844x390@2]

选项:
  --url <s>        要渲染的页面：本地 HTML 路径 / file:// / http(s):// / data:
  --out <s>        单图模式输出 PNG 路径
  --matrix <dir>   多视口连拍输出目录（单次冷启动 Edge 连续切换视口）
  --presets <spec> 视口预设列表，格式 name:WxH@scale[,...]
  --width <n>      单图视口宽（CSS px），默认 1440
  --height <n>     单图视口高（CSS px），默认 900
  --scale <n>      deviceScaleFactor，默认 2
  --full           单图整页截图
  --wait <ms>      load 之后额外等待毫秒，默认 0
  --timeout <ms>   导航超时毫秒，默认 30000
  --browser <exe>  指定浏览器可执行文件
  -h, --help       显示本帮助`;

function toInt(raw, name, min) {
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min) throw new Error(`${name} 需要 >= ${min} 的整数，收到 "${raw}"`);
  return n;
}

function toNum(raw, name, min, max) {
  const n = Number(raw);
  if (!Number.isFinite(n) || n < min || n > max) throw new Error(`${name} 需要 ${min}–${max} 之间的数字，收到 "${raw}"`);
  return n;
}

function parsePresets(spec) {
  const list = [];
  for (const part of String(spec || '').split(',').map((s) => s.trim()).filter(Boolean)) {
    const m = /^([A-Za-z0-9_-]+):(\d+)x(\d+)(?:@([0-9.]+))?$/.exec(part);
    if (!m) throw new Error(`视口预设格式非法 "${part}"，应为 name:WxH@scale`);
    const width = toInt(m[2], 'preset width', 1);
    const height = toInt(m[3], 'preset height', 1);
    const scale = m[4] ? toNum(m[4], 'preset scale', 0.1, 8) : 2;
    list.push({ name: m[1], width, height, scale, mobile: width <= 500 });
  }
  if (!list.length) throw new Error('--presets 不能为空');
  return list;
}

function parseArgs(argv) {
  const opts = { ...DEFAULTS, url: null, out: null, matrix: null, browser: null, full: false };
  for (let i = 0; i < argv.length; i++) {
    const raw = argv[i];
    if (raw === '-h' || raw === '--help') {
      console.log(USAGE);
      process.exit(0);
    }
    if (!raw.startsWith('--')) throw new Error(`无法识别的参数 "${raw}"`);
    const eq = raw.indexOf('=');
    const name = eq === -1 ? raw : raw.slice(0, eq);
    const inline = eq === -1 ? undefined : raw.slice(eq + 1);
    const value = () => {
      if (inline !== undefined) return inline;
      if (i + 1 >= argv.length) throw new Error(`${name} 需要一个值`);
      return argv[++i];
    };
    switch (name) {
      case '--url': opts.url = value(); break;
      case '--out': opts.out = value(); break;
      case '--matrix': opts.matrix = value(); break;
      case '--presets': opts.presets = value(); break;
      case '--width': opts.width = toInt(value(), name, 1); break;
      case '--height': opts.height = toInt(value(), name, 1); break;
      case '--scale': opts.scale = toNum(value(), name, 0.1, 8); break;
      case '--wait': opts.wait = toInt(value(), name, 0); break;
      case '--timeout': opts.timeout = toInt(value(), name, 1000); break;
      case '--browser': opts.browser = value(); break;
      case '--full': opts.full = true; break;
      default: throw new Error(`未知选项 ${name}`);
    }
  }
  if (!opts.url) throw new Error('缺少必填参数 --url');
  if (!opts.out && !opts.matrix) throw new Error('必须提供 --out 或 --matrix');
  return opts;
}

function resolvePageUrl(raw) {
  if (/^(https?|file|data):/i.test(raw)) return raw;
  const abs = path.resolve(raw);
  if (!existsSync(abs)) throw new Error(`--url 既不是 URL 也不是本机存在的文件：${raw}`);
  return pathToFileURL(abs).href;
}

function findBrowser(explicit) {
  const candidates = [];
  if (explicit) {
    const abs = path.resolve(explicit);
    if (!existsSync(abs)) throw new Error(`--browser 指定的浏览器不存在：${abs}`);
    return abs;
  }
  for (const key of ['PREVIEW_SHOT_BROWSER', 'CHROME_PATH', 'EDGE_PATH']) {
    if (process.env[key]) candidates.push(process.env[key]);
  }
  candidates.push(
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  );
  if (process.env.LOCALAPPDATA) {
    candidates.push(path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe'));
    candidates.push(path.join(process.env.LOCALAPPDATA, 'Microsoft', 'Edge', 'Application', 'msedge.exe'));
  }
  const found = [...new Set(candidates.filter(Boolean))].find((p) => existsSync(p));
  if (found) return path.resolve(found);
  throw new Error('找不到 Edge/Chrome，请用 --browser 指定可执行文件路径');
}

class CDP {
  constructor(ws) {
    this.ws = ws;
    this.seq = 0;
    this.pending = new Map();
    this.waiters = new Map();
    this.listeners = new Map();
    ws.addEventListener('message', (ev) => {
      let msg;
      try {
        const text = typeof ev.data === 'string' ? ev.data : Buffer.from(ev.data).toString('utf8');
        msg = JSON.parse(text);
      } catch {
        return;
      }
      if (msg.id && this.pending.has(msg.id)) {
        const p = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) p.reject(new Error(`${p.method}: ${msg.error.message || JSON.stringify(msg.error)}`));
        else p.resolve(msg.result);
      } else if (msg.method) {
        if (this.listeners.has(msg.method)) {
          for (const fn of this.listeners.get(msg.method)) {
            try { fn(msg.params || {}); } catch { /* ignore */ }
          }
        }
        if (this.waiters.has(msg.method)) {
          const list = this.waiters.get(msg.method);
          this.waiters.delete(msg.method);
          for (const w of list) {
            clearTimeout(w.timer);
            w.resolve(msg.params);
          }
        }
      }
    });
  }

  on(method, fn) {
    const list = this.listeners.get(method) || [];
    list.push(fn);
    this.listeners.set(method, list);
  }

  static connect(url, timeoutMs) {
    return new Promise((resolve, reject) => {
      let settled = false;
      const finish = (fn, arg) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        fn(arg);
      };
      const ws = new WebSocket(url);
      const timer = setTimeout(() => {
        try { ws.close(); } catch { /* ignore */ }
        finish(reject, new Error(`CDP WebSocket 连接超时（${timeoutMs}ms）：${url}`));
      }, timeoutMs);
      ws.addEventListener('open', () => finish(resolve, new CDP(ws)));
      ws.addEventListener('error', () => finish(reject, new Error(`CDP WebSocket 连接失败：${url}`)));
    });
  }

  send(method, params = {}, timeoutMs = 60000) {
    const id = ++this.seq;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`CDP ${method} 超时（${timeoutMs}ms）`));
      }, timeoutMs);
      this.pending.set(id, {
        method,
        resolve: (v) => { clearTimeout(timer); resolve(v); },
        reject: (e) => { clearTimeout(timer); reject(e); },
      });
      try {
        this.ws.send(JSON.stringify({ id, method, params }));
      } catch (err) {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(err);
      }
    });
  }

  waitEvent(method, timeoutMs) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`等待事件 ${method} 超时（${timeoutMs}ms）`)), timeoutMs);
      const list = this.waiters.get(method) || [];
      list.push({ resolve: (v) => { clearTimeout(timer); resolve(v); } });
      this.waiters.set(method, list);
    });
  }

  close() {
    try { this.ws.close(); } catch { /* ignore */ }
  }
}

async function evaluate(cdp, expression, timeoutMs) {
  const r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }, timeoutMs);
  if (r.exceptionDetails) {
    const detail = r.exceptionDetails.exception?.description || r.exceptionDetails.text || 'unknown';
    throw new Error(`页面脚本执行出错：${detail}`);
  }
  return r.result && r.result.value;
}

async function waitForDevToolsPort(userDataDir, child, meta, deadline) {
  const portFile = path.join(userDataDir, 'DevToolsActivePort');
  const waitStart = Date.now();
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`浏览器启动后立即退出（exit ${child.exitCode}）。${meta.stderr.trim()}`);
    }
    if (existsSync(portFile)) {
      const lines = readFileSync(portFile, 'utf8').split(/\r?\n/);
      const port = Number(lines[0]);
      if (Number.isInteger(port) && port > 0) return port;
    }
    await sleep(50);
  }
  throw new Error(`等待浏览器调试端口超时（${Math.round((Date.now() - waitStart) / 1000)}s）`);
}

async function findPageTarget(port, deadline) {
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(2000) });
      if (res.ok) {
        const list = await res.json();
        const page = list.find((t) => t.type === 'page' && t.webSocketDebuggerUrl);
        if (page) return page;
      }
    } catch { /* retry */ }
    await sleep(50);
  }
  throw new Error(`无法获取浏览器页面目标（调试端口 ${port}）`);
}

function pngSize(buf) {
  const sig = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  for (let i = 0; i < sig.length; i++) {
    if (buf[i] !== sig[i]) throw new Error('截图结果不是有效 PNG');
  }
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

function killTree(child) {
  if (!child || child.exitCode !== null) return;
  try {
    if (WIN) spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    else child.kill('SIGTERM');
  } catch {
    try { child.kill(); } catch { /* ignore */ }
  }
}

const PROBE_PRELOAD_JS = `(() => {
  window.__mgCanvasContexts = [];
  const orig = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(type, attrs) {
    const ctx = orig.call(this, type, attrs);
    try {
      window.__mgCanvasContexts.push({ type: String(type), ok: Boolean(ctx) });
    } catch (_) {}
    return ctx;
  };
})();`;

const WAIT_READY_JS = `(async () => {
  if (document.fonts && document.fonts.ready) {
    await Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 5000))]);
  }
  const imgs = Array.from(document.images || []);
  await Promise.race([
    Promise.all(imgs.map(img =>
      img.complete ? Promise.resolve() : new Promise(r => {
        img.addEventListener('load', r, { once: true });
        img.addEventListener('error', r, { once: true });
      })
    )),
    new Promise(r => setTimeout(r, 5000)),
  ]);
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return true;
})()`;

const INSPECT_DOM_JS = `((isMobile) => {
  const fatal = document.querySelector('#fatal-overlay.show');
  const fatalShown = Boolean(fatal && getComputedStyle(fatal).display !== 'none');
  const hits = [];
  if (isMobile) {
    const els = document.querySelectorAll('button, a, input, select, [role="button"], .tally-btn');
    for (const el of els) {
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0 && rect.top < 36) {
        hits.push({
          tag: el.tagName.toLowerCase(),
          id: el.id || null,
          text: (el.textContent || '').trim().slice(0, 32),
          top: Math.round(rect.top * 10) / 10,
        });
      }
    }
  }
  return {
    fatalOverlayShown: fatalShown,
    canvasContexts: window.__mgCanvasContexts || [],
    toyTopSafeAreaHits: hits,
  };
})`;

async function launchAndNavigate(opts, initWidth, initHeight, initScale, initMobile) {
  const url = resolvePageUrl(opts.url);
  const browser = findBrowser(opts.browser);
  const userDataDir = path.join(tmpdir(), `${TOOL}-${process.pid}-${Date.now()}`);
  mkdirSync(userDataDir, { recursive: true });

  const args = [
    '--headless=new',
    '--remote-debugging-port=0',
    `--user-data-dir=${userDataDir}`,
    `--window-size=${initWidth},${initHeight}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-extensions',
    '--disable-background-networking',
    '--disable-sync',
    '--disable-default-apps',
    '--hide-scrollbars',
    '--mute-audio',
    '--allow-file-access-from-files',
    '--disable-features=Translate,MediaRouter,OptimizationHints',
    'about:blank',
  ];
  const meta = { stderr: '' };
  const child = spawn(browser, args, { stdio: ['ignore', 'ignore', 'pipe'], windowsHide: true });
  child.on('error', (err) => { meta.stderr += `\nspawn error: ${err.message}`; });
  child.stderr?.setEncoding('utf8');
  child.stderr?.on('data', (d) => { meta.stderr = (meta.stderr + d).slice(-8000); });

  const port = await waitForDevToolsPort(userDataDir, child, meta, Date.now() + Math.min(opts.timeout, 20000));
  const target = await findPageTarget(port, Date.now() + 10000);
  const cdp = await CDP.connect(target.webSocketDebuggerUrl, 10000);

  const pageErrors = [];
  cdp.on('Runtime.exceptionThrown', (params) => {
    const det = params.exceptionDetails || {};
    const msg = det.exception?.description || det.text || 'Runtime exception';
    pageErrors.push(msg);
  });

  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: PROBE_PRELOAD_JS });
  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: initWidth,
    height: initHeight,
    deviceScaleFactor: initScale,
    mobile: initMobile,
    screenWidth: initWidth,
    screenHeight: initHeight,
  });

  const loadPromise = cdp.waitEvent('Page.loadEventFired', opts.timeout).then(() => true, () => false);
  const nav = await cdp.send('Page.navigate', { url }, opts.timeout);
  if (nav && nav.errorText) throw new Error(`页面加载失败：${nav.errorText}（${url}）`);
  const loaded = await loadPromise;
  if (!loaded) {
    const state = await evaluate(cdp, 'document.readyState', opts.timeout).catch(() => 'unknown');
    if (state !== 'complete' && state !== 'interactive') {
      throw new Error(`页面在 ${opts.timeout}ms 内未加载完成（readyState=${state}）：${url}`);
    }
  }
  await evaluate(cdp, WAIT_READY_JS, opts.timeout);
  if (opts.wait > 0) await sleep(opts.wait);

  return { url, browser, userDataDir, child, cdp, pageErrors };
}

async function cleanupBrowser(session) {
  session.cdp?.close();
  if (session.child) {
    killTree(session.child);
    for (let i = 0; i < 20 && session.child.exitCode === null; i++) await sleep(50);
  }
  try {
    rmSync(session.userDataDir, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
  } catch { /* ignore */ }
}

async function shootSingle(opts) {
  const outPath = path.resolve(opts.out);
  mkdirSync(path.dirname(outPath), { recursive: true });
  const startedAt = Date.now();
  const session = await launchAndNavigate(opts, opts.width, opts.height, opts.scale, false);
  try {
    let clip;
    let contentSize = null;
    if (opts.full) {
      contentSize = await evaluate(
        session.cdp,
        `(() => {
          const de = document.documentElement, b = document.body;
          return {
            width: Math.max(de.scrollWidth, b ? b.scrollWidth : 0, de.clientWidth, ${opts.width}),
            height: Math.max(de.scrollHeight, b ? b.scrollHeight : 0, de.clientHeight, ${opts.height}),
          };
        })()`,
        opts.timeout,
      );
      clip = { x: 0, y: 0, width: Math.ceil(contentSize.width), height: Math.ceil(contentSize.height), scale: 1 };
    }
    const captureParams = { format: 'png', fromSurface: true, captureBeyondViewport: Boolean(opts.full) };
    if (clip) captureParams.clip = clip;
    const shot = await session.cdp.send('Page.captureScreenshot', captureParams, Math.max(60000, opts.timeout * 2));
    const buf = Buffer.from(shot.data, 'base64');
    const dims = pngSize(buf);
    writeFileSync(outPath, buf);
    const report = {
      ok: true,
      out: outPath,
      url: session.url,
      browser: session.browser,
      viewport: { width: opts.width, height: opts.height },
      scale: opts.scale,
      full: Boolean(opts.full),
      png: dims,
      content: contentSize,
      bytes: buf.length,
      elapsedMs: Date.now() - startedAt,
    };
    console.log(JSON.stringify(report));
    return report;
  } finally {
    await cleanupBrowser(session);
  }
}

async function shootMatrix(opts) {
  const outDir = path.resolve(opts.matrix);
  mkdirSync(outDir, { recursive: true });
  const presets = parsePresets(opts.presets);
  const startedAt = Date.now();
  const first = presets[0];
  const session = await launchAndNavigate(opts, first.width, first.height, first.scale, first.mobile);
  try {
    const shots = [];
    let fatalOverlayShown = false;
    let canvasContexts = [];
    for (let idx = 0; idx < presets.length; idx++) {
      const p = presets[idx];
      if (idx > 0) {
        await session.cdp.send('Emulation.setDeviceMetricsOverride', {
          width: p.width,
          height: p.height,
          deviceScaleFactor: p.scale,
          mobile: p.mobile,
          screenWidth: p.width,
          screenHeight: p.height,
        });
        await evaluate(
          session.cdp,
          'new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))',
          opts.timeout,
        );
        if (opts.wait > 0) await sleep(Math.min(250, opts.wait));
      }
      const domInfo = await evaluate(session.cdp, `(${INSPECT_DOM_JS})(${Boolean(p.mobile)})`, opts.timeout);
      if (domInfo.fatalOverlayShown) fatalOverlayShown = true;
      canvasContexts = domInfo.canvasContexts || [];
      const shot = await session.cdp.send(
        'Page.captureScreenshot',
        { format: 'png', fromSurface: true, captureBeyondViewport: false },
        Math.max(60000, opts.timeout * 2),
      );
      const buf = Buffer.from(shot.data, 'base64');
      const dims = pngSize(buf);
      const outPath = path.join(outDir, `${p.name}.png`);
      writeFileSync(outPath, buf);
      shots.push({
        name: p.name,
        out: outPath,
        viewport: { width: p.width, height: p.height },
        scale: p.scale,
        mobile: p.mobile,
        png: dims,
        bytes: buf.length,
        toyTopSafeAreaHits: domInfo.toyTopSafeAreaHits || [],
      });
    }
    const webglActive = canvasContexts.some((c) => c.ok && /webgl/i.test(c.type));
    const ok = session.pageErrors.length === 0 && !fatalOverlayShown;
    const report = {
      ok,
      mode: 'matrix',
      url: session.url,
      outDir,
      browser: session.browser,
      pageErrors: session.pageErrors,
      canvasContexts,
      webglActive,
      fatalOverlayShown,
      shots,
      elapsedMs: Date.now() - startedAt,
    };
    console.log(JSON.stringify(report));
    if (!ok) process.exitCode = 1;
    return report;
  } finally {
    await cleanupBrowser(session);
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.matrix) await shootMatrix(opts);
  else await shootSingle(opts);
}

main().catch((err) => {
  console.error(`${TOOL}: ERROR: ${err && err.message ? err.message : String(err)}`);
  process.exit(1);
});
