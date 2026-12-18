// 入力中の文章に似た「過去の解決例」を表示する(ミーティング・引き継ぎで共通)

import { api } from '../api.js';
import { esc, debounce } from '../utils.js';
import { mem } from '../store.js';

export function similarHtml(list) {
  if (!list.length) return '';
  return '<h4>似たことを過去に解決しています</h4>' + list.map((d) =>
    `<p><span class="s">${esc(d.p)}</span><br>→ ${esc(d.s)}(${esc(mem(d.who).name)})</p>`).join('');
}

// input要素とボックスを渡すと、入力に合わせて自動で表示を更新する
export function attachSimilar(input, box, enabled = () => true) {
  const update = debounce(async () => {
    const q = input.value.trim();
    if (!enabled() || q.length < 4) { box.hidden = true; return; }
    try {
      const list = await api.get('/api/similar?q=' + encodeURIComponent(q));
      box.innerHTML = similarHtml(list);
      box.hidden = !list.length;
    } catch { box.hidden = true; }
  }, 300);
  input.addEventListener('input', update);
  return update;
}
