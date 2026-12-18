// 「係が決まっていない」「担当なしのTODO」などの注意表示(いまの状況・役割タブで共通)

import { api } from '../api.js';
import { esc } from '../utils.js';
import { act, mem } from '../store.js';

export function alertHtml(list) {
  return list.map((a) => `<div class="${a.red ? 'red' : ''}"><span>${esc(a.text)}</span>${
    a.assign ? `<button class="sec" data-as="${a.assign}" data-to="${esc(a.to)}">${esc(mem(a.to).name)}さんに割り当て</button>` : ''}${
    a.go ? `<button class="ghost" data-go="${esc(a.go)}">見る</button>` : ''}</div>`).join('');
}

export function bindAlerts(el) {
  el.addEventListener('click', (e) => {
    const t = e.target;
    if (t.dataset.as) act(api.patch(`/api/items/${t.dataset.as}`, { who: t.dataset.to }));
    if (t.dataset.go) document.dispatchEvent(new CustomEvent('baton:goto', { detail: t.dataset.go }));
  });
}
