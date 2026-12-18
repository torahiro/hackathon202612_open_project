// どの画面でも使う小さな関数

export const $ = (id) => document.getElementById(id);
export const MIN = 60000;
export const now = () => Date.now();

export const KIND_NAMES = {
  decide: '決定', todo: 'TODO', block: 'ブロッカー', hand: '引き継ぎ', meet: 'ミーティング', tip: '辞書',
};

// サーバーやユーザーから来た文字列は必ずこれを通してからHTMLに入れる
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export const pad = (n) => String(n).padStart(2, '0');
export const hm = (ts) => { const d = new Date(ts); return pad(d.getHours()) + ':' + pad(d.getMinutes()); };
export const ago = (ts) => {
  const m = Math.max(0, Math.floor((now() - ts) / MIN));
  return m < 60 ? m + '分' : Math.floor(m / 60) + '時間' + (m % 60) + '分';
};

export function debounce(fn, ms = 300) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// 「理由:〜 ・ やめた案:〜」の表示
export function whyAlt(i) {
  if (!i.why && !i.alt) return '';
  const parts = [];
  if (i.why) parts.push('理由:<b>' + esc(i.why) + '</b>');
  if (i.alt) parts.push('やめた案:<b>' + esc(i.alt) + '</b>');
  return parts.join(' ・ ');
}
