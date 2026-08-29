'use strict';
/**
 * flows/*.json -> index.json + docs/ (GitHub Pages)
 *
 * index.json uygulamanin cektigi dosya. Semalar ve kodlanmis akis metni burada
 * URETILIYOR, depoda tutulmuyor: turetilmis veriyi elle guncel tutmak, er ya
 * da gec kaynakla semanin ayrismasi demek.
 */

const fs = require('fs');
const path = require('path');
const { encodeFlow, toMermaid, risks } = require('./keyflow');

const ROOT = path.join(__dirname, '..');
const FLOWS = path.join(ROOT, 'flows');
const DOCS = path.join(ROOT, 'docs');

function build() {
  const files = fs.readdirSync(FLOWS).filter((f) => f.endsWith('.json')).sort();
  const items = files.map((f) => {
    const doc = JSON.parse(fs.readFileSync(path.join(FLOWS, f), 'utf8'));
    const r = risks(doc.flow);
    return {
      id: f.replace(/\.json$/, ''),
      title: doc.title,
      description: doc.description,
      author: doc.author,
      tags: doc.tags,
      steps: doc.flow.steps.length,
      hasRoot: r.root,
      hasScript: r.script,
      text: encodeFlow(doc.flow),
      mermaid: toMermaid(doc.flow),
      source: doc.source || null,
    };
  });

  // index.json: uygulama cekiyor. Sema (mermaid) sayfada var, indekste yok -
  // 800 akista indeks boyutunu iki katina cikariyordu. Kompakt JSON.
  const slim = items.map(({ mermaid, ...rest }) => rest);
  const index = { version: 2, updated: null, count: slim.length, flows: slim };
  fs.writeFileSync(path.join(DOCS, 'index.json'), JSON.stringify(index));
  fs.writeFileSync(path.join(DOCS, 'gallery.html'), page(items));
  console.log(`${items.length} akis yazildi -> docs/index.json, docs/gallery.html`);
}

function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function page(items) {
  const cards = items.map((it) => `
  <article class="card" id="${esc(it.id)}">
    <h2>${esc(it.title.en)}</h2>
    <p class="desc">${esc(it.description.en)}</p>
    <p class="meta">
      <span>${it.steps} steps</span>
      <span>by <a href="https://github.com/${esc(it.author)}">@${esc(it.author)}</a></span>
      ${it.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}
      ${it.hasRoot ? '<span class="warn">root</span>' : ''}
      ${it.hasScript ? '<span class="warn">script</span>' : ''}
    </p>
    <pre class="mermaid">${esc(it.mermaid)}</pre>
    <details>
      <summary>Install text</summary>
      <textarea readonly rows="3">${esc(it.text)}</textarea>
    </details>
  </article>`).join('\n');

  return `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>KeyFlow Gallery</title>
<style>
:root{--bg:#fff;--card:#f6f8fa;--text:#1f2328;--dim:#59636e;--border:#d1d9e0;--warn:#9a6700}
@media(prefers-color-scheme:dark){:root{--bg:#0d1117;--card:#161b22;--text:#e6edf3;--dim:#9198a1;--border:#30363d;--warn:#d29922}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:2rem 1rem 4rem}
.wrap{max-width:820px;margin:0 auto}
h1{font-size:1.8rem;margin:0 0 .3rem}
.lede{color:var(--dim);margin:0 0 2rem}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:1rem 1.2rem;margin:1.2rem 0}
.card h2{font-size:1.15rem;margin:0 0 .3rem}
.desc{margin:.2rem 0 .6rem}
.meta{color:var(--dim);font-size:.85rem;display:flex;gap:.6rem;flex-wrap:wrap;align-items:center;margin:0 0 .8rem}
.tag{border:1px solid var(--border);border-radius:999px;padding:.05rem .5rem}
.warn{border:1px solid var(--warn);color:var(--warn);border-radius:999px;padding:.05rem .5rem;font-weight:600}
textarea{width:100%;font-family:ui-monospace,monospace;font-size:.75rem;background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:.5rem}
pre.mermaid{background:transparent;overflow-x:auto}
a{color:inherit}
footer{color:var(--dim);font-size:.85rem;margin-top:3rem}
</style>
<div class="wrap">
<h1>KeyFlow Gallery</h1>
<p class="lede">Ready-made flows for <a href="https://play.google.com/store/apps/details?id=com.kaandikec.keyflow">KeyFlow</a>.
Copy an install text, then use <strong>Import flow</strong> in the app.
Imported flows arrive switched off — read the steps before you turn one on.</p>
${cards}
<footer>
Want to add yours? Open a pull request — see
<a href="https://github.com/dikeckaan/keyflow-gallery/blob/main/CONTRIBUTING.md">CONTRIBUTING.md</a>.
</footer>
</div>
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
mermaid.initialize({startOnLoad:true,theme:matchMedia('(prefers-color-scheme: dark)').matches?'dark':'default'});
</script>
`;
}

build();
