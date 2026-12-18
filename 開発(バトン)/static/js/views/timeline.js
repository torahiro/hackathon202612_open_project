// タイムライン:すべての記録を時系列で

import { $, esc, hm, KIND_NAMES, whyAlt } from '../utils.js';
import { items, mem } from '../store.js';

let filter = 'all';

export function initTimeline() {
  $('filters').addEventListener('click', (e) => {
    const f = e.target.dataset.f;
    if (!f) return;
    filter = f;
    $('filters').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.f === f));
    renderTimeline();
  });
  $('q').addEventListener('input', renderTimeline);
}

const searchText = (i) => (i.k === 'hand'
  ? [i.done, i.wip, i.stuck, i.next, i.br]
  : [i.tx, i.why, i.alt, i.sol]).join(' ') + mem(i.who).name;

function body(i) {
  const who = esc(mem(i.who).name);
  switch (i.k) {
    case 'hand':
      return `<b>${who} → ${esc(i.to ? mem(i.to).name : '全員')} の引き継ぎ</b><small>次:${esc(i.next || '—')}${i.stuck ? ' / ハマった:' + esc(i.stuck) : ''}</small>`;
    case 'meet':
      return `<b>${esc(i.tx)}</b><small>${esc(i.sum)}</small>`;
    case 'decide':
      return `<span class="tag decide">決定</span> ${esc(i.tx)}${whyAlt(i) ? `<small>${whyAlt(i)}</small>` : ''}`;
    case 'tip':
      return `<span class="tag tip">辞書</span> ${esc(i.tx)}<small>→ ${esc(i.sol)}(${who})</small>`;
    case 'todo':
      return `<span class="tag todo">TODO</span> ${esc(i.tx)}<small>${i.who ? who : '担当なし'} ・${i.ok ? '完了' : '未完了'}</small>`;
    default:
      return `<span class="tag ${i.k}">${KIND_NAMES[i.k]}</span> ${esc(i.tx)}<small>${who} ・${i.open ? '未解決' : '解決:' + esc(i.sol)}</small>`;
  }
}

export function renderTimeline() {
  const q = $('q').value.trim().toLowerCase();
  const list = items()
    .filter((i) => (filter === 'all' || i.k === filter) && (!q || searchText(i).toLowerCase().includes(q)))
    .sort((a, b) => a.ts - b.ts);

  let day = '', out = '';
  for (const i of list) {
    const d = new Date(i.ts), label = (d.getMonth() + 1) + '月' + d.getDate() + '日';
    if (label !== day) {
      if (day) out += '</ul>';
      out += `<div class="day">${label}</div><ul class="tl">`;
      day = label;
    }
    out += `<li><span class="tt">${hm(i.ts)}</span><span class="dot ${i.k}"></span><div class="bd">${body(i)}</div></li>`;
  }
  $('tl').innerHTML = out ? out + '</ul>' : '<p class="empty">該当する記録がありません。</p>';
}
