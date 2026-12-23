// GAME DE-AI 法庭原型：审计、成本核算与指标聚合
import fs from 'node:fs';
import path from 'node:path';
import {
  CourtError, EVIDENCE_STATES, isLegacy, evState, caseDir,
  readLog, listCases, loadCase, saveCase, appendLog, sha256,
} from './court.mjs';

// ---------- 审计 ----------
export function verifyAudit(root) {
  const problems = [];
  const warnings = [];
  const log = readLog(root);
  let prev = 'genesis';
  for (const e of log) {
    const { hash, ...body } = e;
    if (body.prev !== prev) problems.push({ code: 'LOG_CHAIN_BROKEN', at: e.seq });
    if (sha256(JSON.stringify(body)) !== hash) problems.push({ code: 'LOG_HASH_MISMATCH', at: e.seq });
    prev = hash;
  }
  for (const c of listCases(root)) {
    const dir = caseDir(root, c.id);
    // 迟到初判：不判错，但必须披露（书状入卷后才入库的密封初判）
    for (const j of c.juryInitial || []) {
      if (j.late) warnings.push({ code: 'JURY_INITIAL_LATE', caseId: c.id, juror: j.juror, reason: j.lateReason });
    }
    // 陪审密封
    for (const j of c.jury) {
      const f = path.join(dir, 'jury', `${j.juror}.json`);
      if (!fs.existsSync(f)) { problems.push({ code: 'JURY_FILE_MISSING', caseId: c.id, juror: j.juror }); continue; }
      const disk = JSON.parse(fs.readFileSync(f, 'utf8'));
      const { sha: diskSha, ...rest } = disk;
      // 密封必须自证：文件里任何字段被改，payload 重算就对不上
      if (diskSha !== j.sha || sha256(JSON.stringify(rest)) !== diskSha) problems.push({ code: 'JURY_SEAL_BROKEN', caseId: c.id, juror: j.juror });
    }
    // 裁决完整性
    if (c.ruling) {
      for (const f of c.ruling.findings) {
        for (const id of f.evidenceIds) if (!c.evidence.some((e) => e.id === id)) problems.push({ code: 'RULING_DANGLING_EVIDENCE', caseId: c.id, evidence: id });
      }
      if (c.ruling.judge === c.author) problems.push({ code: 'JUDGE_IS_AUTHOR', caseId: c.id });
      if (c.type === 'high' && c.redteam.length === 0) problems.push({ code: 'REDTEAM_MISSING', caseId: c.id });
      // 未撤销的少数意见必须存在
      if (c.jury.some((j) => j.minority) && c.ruling.minorityRecorded !== true) problems.push({ code: 'MINORITY_SUPPRESSED', caseId: c.id });
    }
    // P0-1：证据登记独立性与状态机
    for (const e of c.evidence) {
      if (!isLegacy(c) && !EVIDENCE_STATES.includes(evState(e))) problems.push({ code: 'BAD_EVIDENCE_STATE', caseId: c.id, evidence: e.id, state: evState(e) });
      if (e.registeredBy && c.author && e.registeredBy === c.author) problems.push({ code: 'REGISTRAR_IS_AUTHOR', caseId: c.id, evidence: e.id });
      if (e.registeredBy && e.registeredBy === e.submittedBy) problems.push({ code: 'REGISTRAR_IS_SUBMITTER', caseId: c.id, evidence: e.id });
      if (evState(e) === 'admitted' && e.decidedBy === c.author) problems.push({ code: 'AUTHOR_CANNOT_ADMIT', caseId: c.id, evidence: e.id });
      if (['rejected', 'withdrawn'].includes(evState(e)) && !e.decisionReason) problems.push({ code: 'EVIDENCE_DECISION_WITHOUT_REASON', caseId: c.id, evidence: e.id });
    }
    const isAdmitted = (id) => { const e = c.evidence.find((x) => x.id === id); return e && evState(e) === 'admitted'; };
    const badCite = (ids, where) => { for (const id of ids || []) if (!isAdmitted(id)) problems.push({ code: 'CITED_NON_ADMITTED_EVIDENCE', caseId: c.id, where, evidence: id }); };
    for (const b of c.briefs) for (const cl of b.claims || []) badCite(cl.evidenceIds, `brief:${b.side}`);
    for (const d of c.disputes) badCite(d.evidenceIds, `dispute:${d.id}`);
    for (const j of c.jury) { badCite(j.supports, `jury:${j.juror}`); badCite(j.against, `jury:${j.juror}`); }
    // P0-2：初判密封与终票引证
    for (const j of c.jury) {
      if (!isLegacy(c) && !c.juryInitial.some((x) => x.juror === j.juror)) problems.push({ code: 'JURY_INITIAL_MISSING', caseId: c.id, juror: j.juror });
      if (!isLegacy(c) && !(j.supports || []).length) problems.push({ code: 'JURY_WITHOUT_CITATION', caseId: c.id, juror: j.juror });
      if (!isLegacy(c) && !(j.against || []).length && !j.noCounter) problems.push({ code: 'JURY_WITHOUT_COUNTER_REASON', caseId: c.id, juror: j.juror });
      if (!isLegacy(c) && !j.wouldChange) problems.push({ code: 'JURY_WITHOUT_WOULD_CHANGE', caseId: c.id, juror: j.juror });
    }
    for (const j of c.juryInitial || []) {
      const f = path.join(dir, 'jury', `${j.juror}.initial.json`);
      if (!fs.existsSync(f)) { problems.push({ code: 'JURY_INITIAL_FILE_MISSING', caseId: c.id, juror: j.juror }); continue; }
      const disk = JSON.parse(fs.readFileSync(f, 'utf8'));
      const { sha: diskSha, ...rest } = disk;
      if (diskSha !== j.sha || sha256(JSON.stringify(rest)) !== diskSha) problems.push({ code: 'JURY_INITIAL_SEAL_BROKEN', caseId: c.id, juror: j.juror });
    }
    // P0-3：书状结构化
    if (!isLegacy(c)) for (const b of c.briefs) {
      if (!(b.claims || []).length) problems.push({ code: 'BRIEF_WITHOUT_CLAIMS', caseId: c.id, side: b.side });
      for (const cl of b.claims || []) if (!(cl.evidenceIds || []).length) problems.push({ code: 'CLAIM_WITHOUT_EVIDENCE', caseId: c.id, side: b.side });
    }
    // P0-4：验收清单
    for (const t of c.tasks) {
      if (t.status === 'verified' && !isLegacy(c) && (!t.verifyChecks || !t.verifyArtifacts || t.verifyArtifacts.length === 0)) {
        problems.push({ code: 'VERIFY_CHECKLIST_MISSING', caseId: c.id, task: t.id });
      }
    }
    // P0-5：成本字段必须「数值或 null」，且 null 必须登记在 unavailable
    if (!isLegacy(c)) {
      const cost = c.cost || {};
      for (const k of ['tokens', 'apiCostCNY', 'humanMinutes']) {
        const v = cost[k];
        if (v !== null && v !== undefined && !Number.isFinite(Number(v))) problems.push({ code: 'BAD_COST_FIELD', caseId: c.id, field: k });
        if ((v === null || v === undefined) && !(cost.unavailable || []).includes(k)) problems.push({ code: 'COST_UNCLEARED_UNAVAILABLE', caseId: c.id, field: k });
      }
      // 报了 token 数却没有来源（API 账单/插桩记录）→ 视为未测冒充实测
      if (Number.isFinite(Number(cost.tokens)) && Number(cost.tokens) > 0 && !cost.tokensSource) {
        problems.push({ code: 'COST_WITHOUT_SOURCE', caseId: c.id, field: 'tokens' });
      }
      if (cost.tokens !== null && cost.tokens !== undefined && Number(cost.tokens) === 0 && !cost.tokensSource) {
        problems.push({ code: 'COST_ZERO_WITHOUT_SOURCE', caseId: c.id, field: 'tokens' });
      }
    }
    // 任务
    for (const t of c.tasks) {
      if (t.status === 'verified' && t.verifier === t.owner) problems.push({ code: 'SELF_VERIFICATION', caseId: c.id, task: t.id });
      if (t.status === 'verified' && t.evidencePath && !fs.existsSync(t.evidencePath)) problems.push({ code: 'TASK_EVIDENCE_GONE', caseId: c.id, task: t.id });
      if (!['verified', 'cancelled'].includes(t.status) && Date.parse(t.deadline) < Date.now()) {
        problems.push({ code: 'TASK_OVERDUE', caseId: c.id, task: t.id, deadline: t.deadline, status: t.status });
      }
    }
    // 结案条件
    if (c.stage === 'closed' && c.tasks.some((t) => !['verified', 'cancelled'].includes(t.status))) {
      problems.push({ code: 'CLOSED_WITH_OPEN_TASKS', caseId: c.id });
    }
  }
  return { ok: problems.length === 0, problems, warnings, checkedCases: listCases(root).length, logEntries: log.length };
}

// ---------- 成本（P0-5） ----------
// 能测的写数值并记来源；不能测的必须留在 unavailable 里，禁止用 0 冒充「没有成本」。
export function recordCost(root, caseId, patch) {
  const c = loadCase(root, caseId);
  const cost = c.cost || { unavailable: [] };
  cost.unavailable = cost.unavailable || [];
  for (const [k, v] of Object.entries(patch || {})) {
    if (v === null || v === undefined) continue;
    if (v === 'unavailable') {
      cost[k] = null;
      if (!cost.unavailable.includes(k)) cost.unavailable.push(k);
      continue;
    }
    if (['tokens', 'apiCostCNY', 'humanMinutes', 'maintenanceMinutes', 'calls', 'humanSteps'].includes(k)) {
      const n = Number(v);
      if (!Number.isFinite(n) || n < 0) throw new CourtError('BAD_COST', `成本字段 ${k} 必须是非负数字，或显式标记 unavailable`);
      cost[k] = n;
      cost.unavailable = cost.unavailable.filter((x) => x !== k);
    } else {
      cost[k] = v;
    }
  }
  c.cost = cost;
  saveCase(root, c);
  appendLog(root, { type: 'cost.record', caseId, payload: sha256(JSON.stringify(patch)) });
  return cost;
}

// ---------- 指标 ----------
export function metrics(root) {
  const cs = listCases(root);
  const per = cs.map((c) => {
    // 旧案（无 schema 或旧 cost 形状）里的 0 不是「测出来是 0」，是「当时没插桩」，一律按 unavailable 处理
    const legacyNoSource = isLegacy(c) && !c.cost?.tokensSource;
    const tokens = legacyNoSource ? null : (Number.isFinite(Number(c.cost?.tokens)) ? Number(c.cost.tokens) : null);
    const humanMinutes = legacyNoSource ? null : (Number.isFinite(Number(c.cost?.humanMinutes)) ? Number(c.cost.humanMinutes) : null);
    const unavailable = [...new Set([
      ...(c.cost?.unavailable || []),
      ...(tokens === null ? ['tokens'] : []),
      ...(humanMinutes === null ? ['humanMinutes'] : []),
    ])];
    return {
      id: c.id, type: c.type, stage: c.stage, verdict: c.ruling?.verdict || null,
      evidence: c.evidence.length, briefs: c.briefs.length, disputes: c.disputes.length,
      cross: c.cross.length, jury: c.jury.length, tasks: c.tasks.length,
      verified: c.tasks.filter((t) => t.status === 'verified').length,
      defects: c.ruling ? c.ruling.findings.filter((f) => f.severity !== 'minor').length : 0,
      tokens, humanMinutes, calls: c.cost?.calls || 0, costUnavailable: unavailable,
    };
  });
  const sum = (k) => per.reduce((a, b) => a + (Number(b[k]) || 0), 0);
  const unavailable = [...new Set(per.flatMap((p) => p.costUnavailable))];
  return {
    cases: per.length,
    byType: cs.reduce((m, c) => ((m[c.type] = (m[c.type] || 0) + 1), m), {}),
    totals: {
      evidence: sum('evidence'), cross: sum('cross'), jury: sum('jury'), tasks: sum('tasks'), verified: sum('verified'), defects: sum('defects'),
      calls: sum('calls'),
      tokens: unavailable.includes('tokens') ? 'unavailable' : sum('tokens'),
      humanMinutes: unavailable.includes('humanMinutes') ? 'unavailable' : sum('humanMinutes'),
      costUnavailable: unavailable,
    },
    per,
  };
}
