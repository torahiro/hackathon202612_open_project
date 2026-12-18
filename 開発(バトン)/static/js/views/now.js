// いまの状況:途中参加の人が3分で追いつくための画面

import { $, esc, ago, KIND_NAMES, whyAlt } from '../utils.js';
import { store, items, members, mem, av } from '../store.js';
import { alertHtml, bindAlerts } from './alerts.js';

export function initNow() {
  $('nalert').className = 'alerts';
  bindAlerts($('nalert'));
}

export function renderNow() {
  const all = items();
  const open = all.filter((i) => i.k === 'block' && i.open).sort((a, b) => a.ts - b.ts);
  const todos = all.filter((i) => i.k === 'todo');
  const dec = all.filter((i) => i.k === 'decide').sort((a, b) => b.ts - a.ts);

  $('kpi').innerHTML = `
    <div class="${open.length ? 'alert' : ''}"><b>${open.length}</b>止まっている</div>
    <div><b>${todos.filter((t) => t.ok).length}/${todos.length}</b>TODO完了</div>
    <div><b>${dec.length}</b>決定事項</div>
    <div><b>${store.data.dict.filter((d) => d.s).length}</b>解決ノウハウ</div>`;

  $('nalert').innerHTML = alertHtml(store.data.alerts.slice(0, 4));

  $('nstop').innerHTML = open.map((b) =>
    `<div class="stop">${av(b.who)}<span class="tx">${esc(b.tx)}</span><span class="el">${ago(b.ts)}</span></div>`,
  ).join('') || '<p class="empty">止まっている人はいません。</p>';

  $('nwho').innerHTML = members().map((m) => {
    const hand = all.filter((i) => i.k === 'hand' && i.who === m.id).sort((a, b) => b.ts - a.ts)[0];
    const openTodos = todos.filter((t) => t.who === m.id && !t.ok);
    const stopped = open.find((x) => x.who === m.id);
    const state = m.state === 'help' ? ' <span class="tag block">助けて</span>'
      : m.state === 'worry' ? ' <span class="tag todo">ちょっと不安</span>' : '';
    return `<div class="who">${av(m.id)}<div class="tx">
      <b>${esc(m.name)} <small style="display:inline">${esc(m.role)}</small>${state}${stopped ? ' <span class="tag block">停止中</span>' : ''}</b>
      ${openTodos.length ? esc(openTodos.map((t) => t.tx).join('、')) : 'TODOなし'}
      ${m.goal ? `<small>今日のゴール:${esc(m.goal)}</small>` : ''}
      ${hand && hand.next ? `<small>次にやる:${esc(hand.next)}(${ago(hand.ts)}前の引き継ぎ)</small>` : ''}
    </div></div>`;
  }).join('');

  $('ndec').innerHTML = dec.slice(0, 5).map((d) =>
    `<li>${esc(d.tx)}${whyAlt(d) ? `<div class="why">${whyAlt(d)}</div>` : ''}</li>`,
  ).join('') || '<li class="empty">まだありません</li>';

  const last = all.filter((i) => i.k === 'meet' || i.k === 'hand').sort((a, b) => b.ts - a.ts).slice(0, 3);
  $('nlast').innerHTML = last.map((i) => `<li><span class="tag ${i.k}">${KIND_NAMES[i.k]}</span> ${
    i.k === 'meet' ? esc(i.tx) : esc(mem(i.who).name + ' → ' + (i.to ? mem(i.to).name : '全員'))}
    <div class="why">${i.k === 'meet' ? esc(i.sum) : '途中:' + esc(i.wip || '—')}・${ago(i.ts)}前</div></li>`,
  ).join('') || '<li class="empty">まだありません</li>';
}
