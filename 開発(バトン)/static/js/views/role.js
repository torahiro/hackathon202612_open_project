// 役割:担当範囲・今日のゴール・調子・当日の係・仕事量のバランス

import { api } from '../api.js';
import { $, esc } from '../utils.js';
import { store, act, members, av } from '../store.js';
import { alertHtml, bindAlerts } from './alerts.js';

const STATES = [['ok', '順調'], ['worry', 'ちょっと不安'], ['help', '助けて']];

export function initRole() {
  bindAlerts($('ralert'));

  // 入力欄はフォーカスが外れたときに保存する
  $('rcards').addEventListener('change', (e) => {
    const t = e.target;
    if (!t.dataset.f) return;
    act(api.patch(`/api/members/${t.dataset.m}`, { [t.dataset.f]: t.value }));
  });
  $('rcards').addEventListener('click', (e) => {
    const t = e.target;
    if (t.dataset.s) act(api.patch(`/api/members/${t.dataset.m}`, { state: t.dataset.s }));
  });
  $('duty').addEventListener('change', (e) => {
    const key = e.target.dataset.duty;
    if (key) act(api.put(`/api/duties/${key}`, { member: e.target.value }));
  });
}

export function renderRole() {
  const { duties, dutyDefs, loads, alerts } = store.data;
  $('ralert').innerHTML = alertHtml(alerts);

  $('rcards').innerHTML = members().map((m) => {
    const l = loads[m.id];
    const myDuties = dutyDefs.filter(([k]) => duties[k] === m.id).map((d) => d[1]);
    const field = (k, label) => `<label for="r${k}-${m.id}">${label}</label>
      <input id="r${k}-${m.id}" data-f="${k}" data-m="${esc(m.id)}" value="${esc(m[k])}">`;
    return `<div class="rc" style="--c:${esc(m.color)}">
      <div class="hd">${av(m.id)}<div><b>${esc(m.name)}</b><small>${esc(m.role || '役割未設定')}</small></div></div>
      ${field('role', '役割')}${field('scope', '担当範囲')}${field('goal', '今日のゴール')}
      <div class="st" role="group" aria-label="${esc(m.name)}のいまの調子">${STATES.map(([s, n]) =>
        `<button data-s="${s}" data-m="${esc(m.id)}" aria-pressed="${m.state === s}">${n}</button>`).join('')}</div>
      <div class="load">未完了 ${l.o} ・ 完了 ${l.d} ・ 助けた ${l.h}${myDuties.length ? '<br>係:' + esc(myDuties.join('、')) : ''}</div>
    </div>`;
  }).join('');

  $('duty').innerHTML = dutyDefs.map(([k, name, desc]) => `<div class="${duties[k] ? '' : 'miss'}">
    <label for="du-${k}">${esc(name)}</label><small>${esc(desc)}</small>
    <select id="du-${k}" data-duty="${k}"><option value="">未定</option>${members().map((m) =>
      `<option value="${esc(m.id)}" ${duties[k] === m.id ? 'selected' : ''}>${esc(m.name)}</option>`).join('')}</select>
  </div>`).join('');

  const rows = members().map((m) => ({ m, ...loads[m.id] }));
  const max = Math.max(1, ...rows.map((x) => x.o + x.d + x.h));
  $('bal').innerHTML = rows.map((x) => `<div class="r"><span>${esc(x.m.name)}</span>
    <div class="tr"><i class="o" style="width:${x.o / max * 100}%"></i><i class="d" style="width:${x.d / max * 100}%"></i><i class="h" style="width:${x.h / max * 100}%"></i></div>
    <span>${x.o} / ${x.d} / ${x.h}</span></div>`).join('');
}
