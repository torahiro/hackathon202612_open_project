// 引き継ぎ:作業の交代時に書くカード

import { api } from '../api.js';
import { $, esc, hm, ago } from '../utils.js';
import { act, items, mem, av, memberOptions } from '../store.js';
import { attachSimilar } from './similar.js';

const CHIPS = ['まだ未解決', '公式ドキュメントで解決', '環境変数が必要', 'ライブラリのバージョン注意'];
const FIELDS = ['hdone', 'hwip', 'hstuck', 'hnext', 'hbr'];
let optionsReady = false;

export function initHand() {
  $('hchips').innerHTML = CHIPS.map((t) => `<button type="button">${esc(t)}</button>`).join('');
  $('hchips').addEventListener('click', (e) => {
    if (e.target.tagName !== 'BUTTON') return;
    const a = $('hstuck');
    a.value = (a.value ? a.value.trim() + ' / ' : '') + e.target.textContent;
    a.focus();
  });
  attachSimilar($('hstuck'), $('hsim'));

  $('hform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = (id) => $(id).value.trim();
    const card = { k: 'hand', who: $('hfrom').value, to: $('hto').value,
      done: v('hdone'), wip: v('hwip'), stuck: v('hstuck'), next: v('hnext'), br: v('hbr') };
    if (!card.done && !card.wip && !card.stuck && !card.next) { $('hdone').focus(); return; }
    await act(api.post('/api/items', card));
    FIELDS.forEach((id) => { $(id).value = ''; });
    $('hsim').hidden = true;
  });
  $('hfilter').addEventListener('change', renderHand);
}

export function renderHand() {
  if (!optionsReady) {
    $('hfrom').innerHTML = memberOptions();
    $('hto').innerHTML = memberOptions({ all: true });
    $('hfilter').innerHTML = '<option value="*">すべて</option>' + memberOptions({ all: true }).replace('全員</option>', '全員宛て</option>');
    optionsReady = true;
  }
  const f = $('hfilter').value;
  const list = items()
    .filter((i) => i.k === 'hand' && (f === '*' || i.to === f || (f !== '' && !i.to)))
    .sort((a, b) => b.ts - a.ts);
  const row = (label, x, cls) => x ? `<dt>${label}</dt><dd${cls ? ' class="stuck"' : ''}>${esc(x)}</dd>` : '';
  $('hlist').innerHTML = list.map((h) => `<article class="hc">
    <div class="hd">${av(h.who)}<b>${esc(mem(h.who).name)} → ${esc(h.to ? mem(h.to).name : '全員')}</b>
      <span>${hm(h.ts)}(${ago(h.ts)}前)</span>${h.br ? `<span class="br">${esc(h.br)}</span>` : ''}</div>
    <dl>${row('やったこと', h.done)}${row('途中', h.wip)}${row('ハマった', h.stuck, true)}${row('次にやる', h.next)}</dl>
  </article>`).join('') || '<p class="empty">引き継ぎはまだありません。</p>';
}
