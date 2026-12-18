// ハマりどころ辞書:解決方法がたまっていくチームのノウハウ集

import { api } from '../api.js';
import { $, esc, hm, debounce } from '../utils.js';
import { store, act, mem, av, memberOptions } from '../store.js';

let results = null; // 検索中の結果(検索していなければ null)

export function initDict() {
  $('dq').addEventListener('input', debounce(async () => {
    const q = $('dq').value.trim();
    results = q ? await api.get('/api/dict?q=' + encodeURIComponent(q)) : null;
    renderDict();
  }, 250));

  $('dform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const tx = $('dp').value.trim(), sol = $('ds').value.trim();
    if (!tx || !sol) return;
    await act(api.post('/api/items', { k: 'tip', tx, sol, who: $('dw').value }));
    $('dp').value = ''; $('ds').value = '';
  });
}

export function renderDict() {
  const sel = $('dw');
  if (!sel.options.length) sel.innerHTML = memberOptions();
  const list = results || store.data.dict;
  $('dlist').innerHTML = list.map((d) => `<div class="de">
    <div class="p">${esc(d.p)}</div>
    ${d.s ? `<div class="a">${esc(d.s)}</div>` : '<div class="a" style="border-color:var(--red);color:var(--mut)">解決方法はまだ書かれていません</div>'}
    <div class="m">${av(d.who)}${esc(mem(d.who).name)} ・ ${hm(d.ts)} ・ ${esc(d.src)}から</div>
  </div>`).join('') || '<p class="empty">見つかりませんでした。</p>';
}
