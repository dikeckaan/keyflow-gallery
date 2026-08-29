'use strict';
/**
 * Akis bicimi: kodlama ve sema uretimi.
 *
 * NEDEN BURADA DA VAR: uygulama bunlari Java'da yapiyor. Galeri deposu
 * uygulama deposuna bagli olmamali - katkida bulunan biri Android SDK
 * kurmak zorunda kalmasin diye. Ikisi de ayni BICIMI uretiyor; sema kucuk
 * farklarla ciziliyor ve bu sorun degil, cunku sema bir resim, bir sozlesme
 * degil. Kodlama ise birebir ayni olmak zorunda ve testi var.
 */

const ALPHABET =
  'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';

/** base64url, dolgu karakteri YOK - uygulamadaki kodlayiciyla birebir. */
function b64encode(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    let b = bytes[i] << 16;
    let have = 1;
    if (i + 1 < bytes.length) { b |= bytes[i + 1] << 8; have++; }
    if (i + 2 < bytes.length) { b |= bytes[i + 2]; have++; }
    out += ALPHABET[(b >> 18) & 63] + ALPHABET[(b >> 12) & 63];
    if (have > 1) out += ALPHABET[(b >> 6) & 63];
    if (have > 2) out += ALPHABET[b & 63];
  }
  return out;
}

/** Akis JSON'undan uygulamanin ice aktarabilecegi metni uretir. */
function encodeFlow(flow) {
  const json = JSON.stringify(flow);
  return 'keyflow1:' + b64encode(Buffer.from(json, 'utf8'));
}

// --- Sema ---------------------------------------------------------------

const OPENS = new Set(['IF', 'REPEAT', 'TRY', 'FOR_EACH']);
const CLOSES = { END_IF: 'IF', END_REPEAT: 'REPEAT', END_TRY: 'TRY', END_FOR: 'FOR_EACH' };
const SPLITS = { ELSE: 'IF', CATCH: 'TRY' };

/** Uygulamadaki Blocks ile ayni eslestirme. */
function match(steps) {
  const n = steps.length;
  const end = new Array(n).fill(-1);
  const middle = new Array(n).fill(-1);
  const stack = [];
  for (let i = 0; i < n; i++) {
    const t = steps[i].type;
    if (OPENS.has(t)) { stack.push(i); continue; }
    if (SPLITS[t]) {
      const top = stack[stack.length - 1];
      if (top !== undefined && steps[top].type === SPLITS[t] && middle[top] < 0) middle[top] = i;
      continue;
    }
    if (CLOSES[t]) {
      const top = stack[stack.length - 1];
      if (top !== undefined && steps[top].type === CLOSES[t]) end[stack.pop()] = i;
    }
  }
  return { end, middle };
}

function esc(s) {
  const t = String(s == null ? '' : s).replace(/"/g, "'").replace(/[\r\n]+/g, ' ');
  return t.length > 60 ? t.slice(0, 60) + '…' : t;
}

function stepLabel(s) {
  if (s.type === 'IF') {
    const p = s.params || {};
    return [p.left, p.op, p.right].filter(Boolean).join(' ');
  }
  const p = s.params || {};
  for (const k of ['value', 'text', 'url', 'ms', 'times', 'level', 'code']) {
    if (p[k]) return s.type + ': ' + p[k];
  }
  return s.type;
}

/** Akis -> Mermaid. Uygulamadaki FlowDiagram ile ayni sekilleri kullaniyor. */
function toMermaid(flow) {
  const steps = flow.steps || [];
  const { end, middle } = match(steps);
  const lines = ['flowchart TD'];
  const trig = (flow.triggers && flow.triggers[0])
    ? flow.triggers[0].type + (flow.triggers[0].param ? ': ' + flow.triggers[0].param : '')
    : 'Manual';
  lines.push(`  start(["${esc(trig)}"])`);

  let count = 0;
  function node(i, label, shape) {
    count++;
    const id = 's' + i;
    const t = esc(label);
    if (shape === 'd') lines.push(`  ${id}{"${t}"}`);
    else if (shape === 'h') lines.push(`  ${id}{{"${t}"}}`);
    else if (shape === 'r') lines.push(`  ${id}(["${t}"])`);
    else lines.push(`  ${id}["${t}"]`);
    return id;
  }
  function edge(a, b, label) {
    lines.push(label ? `  ${a} -- "${esc(label)}" --> ${b}` : `  ${a} --> ${b}`);
  }

  function emit(from, to, prev, label) {
    let i = from;
    let pending = label;
    while (i < to && i < steps.length) {
      if (count > 120) return prev;
      const s = steps[i];
      const t = s.type;

      if (t === 'STOP') {
        const id = node(i, stepLabel(s), 'r');
        prev.forEach((p) => edge(p, id, pending)); pending = null;
        return [];
      }
      if (t === 'IF') {
        const e = end[i], m = middle[i];
        const id = node(i, stepLabel(s), 'd');
        prev.forEach((p) => edge(p, id, pending)); pending = null;
        if (e < 0) { prev = [id]; pending = 'yes'; i++; continue; }
        const thenEnd = m >= 0 ? m : e;
        let exits = emit(i + 1, thenEnd, [id], 'yes');
        if (m >= 0) exits = exits.concat(emit(m + 1, e, [id], 'no'));
        else { exits = exits.concat([id]); pending = 'no'; }
        prev = exits; i = e + 1; continue;
      }
      if (t === 'REPEAT' || t === 'FOR_EACH') {
        const e = end[i];
        const id = node(i, stepLabel(s), 'h');
        prev.forEach((p) => edge(p, id, pending)); pending = null;
        if (e < 0) { prev = [id]; i++; continue; }
        emit(i + 1, e, [id], null).forEach((b) => edge(b, id, 'repeat'));
        prev = [id]; i = e + 1; continue;
      }
      if (t === 'TRY') {
        const e = end[i], m = middle[i];
        if (e < 0) { i++; continue; }
        const bodyEnd = m >= 0 ? m : e;
        let exits = emit(i + 1, bodyEnd, prev, pending); pending = null;
        if (m >= 0) exits = exits.concat(emit(m + 1, e, prev, 'on error'));
        prev = exits; i = e + 1; continue;
      }
      if (OPENS.has(t) || CLOSES[t] || SPLITS[t] || t === 'BREAK' || t === 'CONTINUE') {
        i++; continue;
      }
      const id = node(i, stepLabel(s), 'b');
      prev.forEach((p) => edge(p, id, pending)); pending = null;
      prev = [id]; i++;
    }
    return prev;
  }

  const ends = emit(0, steps.length, ['start'], null);
  if (ends.length) {
    lines.push('  done(["Done"])');
    ends.forEach((e) => edge(e, 'done', null));
  }
  return lines.join('\n');
}

/** Akista root adimi ya da betik var mi - galeri bunu isaretlemek zorunda. */
function risks(flow) {
  const root = [], script = [];
  for (const s of flow.steps || []) {
    if (String(s.type).startsWith('ROOT_')) root.push(s.type);
    if (s.type === 'SCRIPT') script.push(s.type);
  }
  return { root: root.length > 0, script: script.length > 0 };
}

module.exports = { encodeFlow, toMermaid, risks, b64encode };
