// ブロッカー・TODO:止まっていることの解決ヒントと、メンバーごとのTODOボード

import { api } from '../api.js';
import { $, esc, ago, now, MIN } from '../utils.js';
import { store, act, items, members, mem, av, memberOptions } from '../store.js';

const openHelp = new Set();   // ヒントを開いているブロッカー
const openRes = new Set();    // 「解決した」フォームを開いているブロッカー
const hintCache = new Map();  // id → /api/hints の結果

export function initTodo() {
  $('bform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const tx = $('btext').value.trim();
    if (!tx) return;
    const b = await act(api.post('/api/items', { k: 'block', tx, who: $('bwho').value }));
    $('btext').value = '';
    openHelp.add(b.id);
    loadHints(b.id);
  });

  $('blist').addEventListener('click', (e) => {
    const t = e.target;
    const help = +t.dataset.help, res = +t.dataset.res, ai = +t.dataset.ai;
    if (help) {
      if (openHelp.has(help)) openHelp.delete(help); else { openHelp.add(help); loadHints(help); }
      renderTodo();
    }
    if (res) { if (openRes.has(res)) openRes.delete(res); else openRes.add(res); renderTodo(); }
    if (ai) askAI(ai, t);
  });

  $('blist').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = +e.target.dataset.rf;
    const sol = e.target.querySelector('input').value.trim();
    if (!sol) return;
    const helper = e.target.querySelector('select').value;
    openRes.delete(id); openHelp.delete(id);
    await act(api.post(`/api/blockers/${id}/resolve`, { sol, helper }));
  });

  $('board').addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset.asg && t.value) act(api.patch(`/api/items/${t.dataset.asg}`, { who: t.value }));
    if (t.dataset.tid) act(api.patch(`/api/items/${t.dataset.tid}`, { ok: t.checked }));
  });
}

async function loadHints(id) {
  try {
    hintCache.set(id, await api.get(`/api/hints/${id}`));
  } catch {
    hintCache.set(id, { similar: [], tech: [], methods: [], error: true });
  }
  renderTodo();
}

async function askAI(id, btn) {
  const box = $('ai-' + id);
  btn.disabled = true;
  box.innerHTML = '<p class="empty">Claudeが考えています…</p>';
  try {
    const r = await api.post(`/api/hints/${id}/ai`);
    hintCache.set(id, { ...(hintCache.get(id) || {}), ai: r });
    box.innerHTML = aiHtml(r);
  } catch (e) {
    box.innerHTML = `<p class="empty">${esc(e.message)}</p>`;
  }
  btn.disabled = false;
}

function aiHtml(r) {
  if (!r) return '';
  const sol = r.solutions || [], cs = r.causes || [];
  return `${r.check ? `<h4>まず確認すること<span class="badge">Claude</span></h4><p style="margin:0">${esc(r.check)}</p>` : ''}
    ${cs.length ? `<h4>考えられる原因</h4><ul style="margin:0;padding-left:20px">${cs.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    ${sol.length ? `<h4>試せそうな技術・手法<span class="badge">Claude</span></h4><ul class="sol">${
      sol.map((s) => `<li><b>${esc(s.tech)}</b><span>${esc(s.how)}</span></li>`).join('')}</ul>` : ''}`;
}

function helpHtml(b) {
  const h = hintCache.get(b.id);
  if (!h) return '<div class="help"><p class="empty">ヒントを読み込み中…</p></div>';
  const solList = (list, fn) => `<ul class="sol">${list.map(fn).join('')}</ul>`;
  return `<div class="help">
    ${h.similar.length ? `<h4>チームの過去の解決例</h4>${solList(h.similar, (d) =>
      `<li><b>${esc(d.p)}</b><span>→ ${esc(d.s)}(${esc(mem(d.who).name)})</span></li>`)}` : ''}
    <h4>使えそうな技術・ツール</h4>${h.tech.length ? solList(h.tech, (t) => `<li><b>${esc(t.tech)}</b><span>${esc(t.how)}</span></li>`)
      : '<p class="empty">キーワードに合う候補が見つかりませんでした。下の手法から試すか、Claudeに聞いてください。</p>'}
    <h4>詰まったときの基本の手法</h4><div class="meth">${h.methods.map((m) => `<span>${esc(m)}</span>`).join('')}</div>
    <div class="row ai" style="margin-top:12px"><button class="sec" data-ai="${b.id}">Claudeにもっと聞く</button></div>
    <div class="aiout" id="ai-${b.id}">${aiHtml(h.ai)}</div>
  </div>`;
}

export function renderTodo() {
  const sel = $('bwho'), keep = sel.value;
  sel.innerHTML = memberOptions();
  if (keep) sel.value = keep;

  const blockers = items().filter((i) => i.k === 'block' && i.open).sort((a, b) => a.ts - b.ts);
  $('blist').innerHTML = blockers.map((b) => `<div class="bl ${now() - b.ts > 30 * MIN ? 'long' : ''}">
    <div class="hd">${av(b.who)}<span class="tx">${esc(b.tx)}</span><span class="el">${ago(b.ts)}停止中</span>
      <button class="sec" data-help="${b.id}" aria-expanded="${openHelp.has(b.id)}">${openHelp.has(b.id) ? 'ヒントを閉じる' : '解決のヒント'}</button>
      <button class="pri" data-res="${b.id}">解決した</button></div>
    ${openRes.has(b.id) ? `<form class="res" data-rf="${b.id}">
      <input placeholder="どう解決した?(辞書に残ります)" aria-label="解決方法" autocomplete="off">
      <select aria-label="解決した人" style="flex:0 1 170px"><option value="">本人が解決</option>${
        members().filter((m) => m.id !== b.who).map((m) => `<option value="${esc(m.id)}">${esc(m.name)}が助けた</option>`).join('')}</select>
      <button class="pri">保存</button></form>` : ''}
    ${openHelp.has(b.id) ? helpHtml(b) : ''}
  </div>`).join('') || '<p class="empty">止まっている人はいません。</p>';

  const todos = items().filter((i) => i.k === 'todo');
  const suggestions = store.data.suggestions;
  $('board').innerHTML = [...members().map((m) => m.id), ''].map((id) => {
    const list = todos.filter((t) => (t.who || '') === id);
    if (!id && !list.length) return '';
    return `<div class="card col"><h3>${id ? av(id) : ''}${esc(id ? mem(id).name : '担当なし')}</h3>${list.map((t) =>
      `<label class="ti ${t.ok ? 'ok' : ''}"><input type="checkbox" data-tid="${t.id}" ${t.ok ? 'checked' : ''}><span>${esc(t.tx)}</span></label>${
        id ? '' : `<select data-asg="${t.id}" aria-label="「${esc(t.tx)}」の担当" style="margin-top:4px"><option value="">担当を決める</option>${
          members().map((m) => `<option value="${esc(m.id)}">${esc(m.name)}${m.id === suggestions[t.id] ? '(役割から推薦)' : ''}</option>`).join('')}</select>`}`,
    ).join('') || '<p class="empty">TODOなし</p>'}</div>`;
  }).join('');

  const rf = document.querySelector('[data-rf] input');
  if (rf) rf.focus();
}
