// サーバーから受け取った状態を持っておく場所

import { api } from './api.js';
import { $, esc } from './utils.js';

export const store = { data: null };

let renderer = () => {};
export const setRenderer = (fn) => { renderer = fn; };

// 状態を取り直して、いま開いている画面を描き直す
export async function refresh() {
  store.data = await api.get('/api/state');
  renderer();
  const s = $('sync');
  if (s) s.textContent = '最終同期 ' + new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

// 書き込み系の操作をしたあとに呼ぶ。失敗したら画面下に理由を出す
export async function act(promise) {
  try {
    const r = await promise;
    await refresh();
    return r;
  } catch (e) {
    const s = $('sync');
    if (s) s.textContent = '保存できませんでした:' + e.message;
    throw e;
  }
}

export const members = () => store.data.members;
export const items = () => store.data.items;
export const mem = (id) => store.data.members.find((m) => m.id === id) || { name: '全員', color: '#c9d0ee' };

export function av(id) {
  const m = mem(id);
  return `<span class="av" style="background:${esc(m.color)}" title="${esc(m.name)}">${esc(m.name[0])}</span>`;
}

export function memberOptions({ all = false, none = '' } = {}) {
  let html = all ? '<option value="">全員</option>' : '';
  if (none) html += `<option value="">${esc(none)}</option>`;
  return html + members().map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('');
}
