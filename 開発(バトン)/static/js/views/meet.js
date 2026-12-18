// ミーティング:アジェンダとタイマー、決定事項・TODO・ブロッカーの記録

import { api } from '../api.js';
import { $, esc, now, pad, KIND_NAMES, whyAlt } from '../utils.js';
import { store, act, mem, memberOptions } from '../store.js';
import { attachSimilar } from './similar.js';

let run = null;        // { id: 議題のid, at: 開始時刻 }  タイマーはブラウザごと
let kind = 'decide';

const PLACEHOLDER = {
  decide: '例:ログインはGoogle認証だけにする',
  todo: '例:READMEに起動手順を書く',
  block: '例:デプロイ先でDBが消える',
};

const agenda = () => store.data.agenda;

export function initMeet() {
  $('agadd').addEventListener('click', addAgenda);
  $('agt').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addAgenda(); } });
  $('ag').addEventListener('click', (e) => {
    const id = e.target.dataset.del;
    if (id) act(api.del(`/api/agenda/${id}`));
  });

  $('mstart').addEventListener('click', toggleStart);
  $('mnext').addEventListener('click', nextTopic);
  $('mend').addEventListener('click', endMeeting);

  $('kinds').addEventListener('click', (e) => {
    const k = e.target.dataset.k;
    if (!k) return;
    kind = k;
    [...$('kinds').children].forEach((b) => b.setAttribute('aria-pressed', b.dataset.k === k));
    $('dx').hidden = k !== 'decide';
    $('ntext').placeholder = PLACEHOLDER[k];
    if (k !== 'block') $('nsim').hidden = true;
    $('ntext').focus();
  });
  attachSimilar($('ntext'), $('nsim'), () => kind === 'block');

  $('nform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const tx = $('ntext').value.trim();
    if (!tx) return;
    const note = { k: kind, tx, who: $('nwho').value };
    if (kind === 'decide') { note.why = $('nwhy').value; note.alt = $('nalt').value; }
    await act(api.post('/api/notes', note));
    ['ntext', 'nwhy', 'nalt'].forEach((id) => { $(id).value = ''; });
    $('nsim').hidden = true;
    $('ntext').focus();
  });
  $('notes').addEventListener('click', (e) => {
    const id = e.target.dataset.rm;
    if (id) act(api.del(`/api/notes/${id}`));
  });

  $('facil').addEventListener('click', (e) => {
    if (e.target.id === 'rot') act(api.post('/api/duties/rotate'));
  });
}

function addAgenda() {
  const title = $('agt').value.trim();
  if (!title) return;
  act(api.post('/api/agenda', { title, minutes: +$('agm').value })).then(() => { $('agt').value = ''; });
}

function setLabel(lab, cur) { $('tmlab').textContent = lab; $('tmcur').textContent = cur; }

function toggleStart() {
  if (run) {
    run = null;
    $('mstart').textContent = '開始';
    $('mnext').disabled = true;
    setLabel('一時停止中', '再開すると未完了の議題から');
    renderMeet();
    return;
  }
  const next = agenda().find((a) => a.status !== 'done');
  if (!next) { setLabel('', 'すべての議題が完了しています'); return; }
  run = { id: next.id, at: now() };
  $('mstart').textContent = '一時停止';
  $('mnext').disabled = false;
  act(api.post('/api/meeting/start'));
}

async function nextTopic() {
  if (!run) return;
  await act(api.patch(`/api/agenda/${run.id}`, { status: 'done' }));
  const next = agenda().find((a) => a.status !== 'done');
  if (next) { run = { id: next.id, at: now() }; renderMeet(); return; }
  run = null;
  $('mstart').textContent = '開始';
  $('mnext').disabled = true;
  setLabel('議題終了', '「終了して保存」で記録をまとめます');
  renderMeet();
}

async function endMeeting() {
  try {
    await act(api.post('/api/meeting/end'));
    run = null;
    $('mstart').textContent = '開始';
    $('mnext').disabled = true;
    setLabel('保存しました', 'タイムライン・TODO・いまの状況に反映済み');
  } catch (e) {
    setLabel('', e.message);
  }
}

// 1秒ごとに main.js から呼ばれる
export function meetTick() {
  const a = run && agenda().find((x) => x.id === run.id);
  if (!a) { $('tm').textContent = '00:00'; $('timer').classList.remove('over'); return; }
  const rem = a.minutes * 60 - (now() - run.at) / 1000;
  const r = Math.abs(rem);
  $('tm').textContent = (rem < 0 ? '+' : '') + pad(Math.floor(r / 60)) + ':' + pad(Math.floor(r % 60));
  $('timer').classList.toggle('over', rem < 0);
}

export function renderMeet() {
  const { duties } = store.data;
  $('facil').innerHTML = `進行役 <b>${esc(duties.facil ? mem(duties.facil).name : '未定')}</b> ・ 記録係 <b>${
    esc(duties.note ? mem(duties.note).name : '未定')}</b> <button class="ghost" id="rot">次回は交代する</button>`;

  const sel = $('nwho'), keep = sel.value;
  sel.innerHTML = memberOptions({ none: '担当なし' });
  sel.value = keep;

  $('ag').innerHTML = agenda().map((a) => `<li class="${a.status === 'done' ? 'done' : ''} ${run && run.id === a.id ? 'cur' : ''}">
    <span class="bar"></span><span class="t">${esc(a.title)}</span><span class="m">${a.minutes}分</span>
    ${run ? '' : `<button class="ghost" data-del="${a.id}" aria-label="削除">×</button>`}</li>`).join('')
    || '<li class="empty">議題がありません</li>';

  if (run) {
    const list = agenda(), i = list.findIndex((x) => x.id === run.id);
    if (i >= 0) {
      setLabel(`議題 ${i + 1} / ${list.length}`, list[i].title);
      $('mnext').textContent = list.filter((x) => x.status !== 'done').length === 1 ? '最後の議題を終える' : '次の議題';
    }
  }

  $('notes').innerHTML = store.data.notes.map((n) => `<li><span class="tag ${n.k}">${KIND_NAMES[n.k]}</span>
    <div class="bd">${esc(n.tx)}${whyAlt(n) ? `<div class="why">${whyAlt(n)}</div>` : ''}</div>
    ${n.who ? `<span class="w">${esc(mem(n.who).name)}</span>` : ''}
    <button class="ghost" data-rm="${n.id}" aria-label="取り消し">×</button></li>`).join('')
    || '<li class="empty">まだ記録がありません。上のボタンで種類を選んで一行ずつ。決定事項には理由とやめた案も残せます。</li>';

  meetTick();
}
