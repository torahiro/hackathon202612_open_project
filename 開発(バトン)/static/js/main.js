// 画面の入口:タブの切り替え、締切カウントダウン、定期的な同期

import { api } from './api.js';
import { $, pad } from './utils.js';
import { store, refresh, setRenderer, av } from './store.js';
import { initNow, renderNow } from './views/now.js';
import { initRole, renderRole } from './views/role.js';
import { initMeet, renderMeet, meetTick } from './views/meet.js';
import { initHand, renderHand } from './views/hand.js';
import { initTodo, renderTodo } from './views/todo.js';
import { initDict, renderDict } from './views/dict.js';
import { initTimeline, renderTimeline } from './views/timeline.js';

const VIEWS = {
  now: renderNow, role: renderRole, meet: renderMeet, hand: renderHand,
  todo: renderTodo, dict: renderDict, line: renderTimeline,
};
const SYNC_MS = 8000; // ほかのメンバーの変更を取りにいく間隔
const tabs = [...document.querySelectorAll('#tabs button')];

const currentView = () => Object.keys(VIEWS).find((v) => !$('v-' + v).hidden) || 'now';

function render() {
  const d = store.data;
  if (!d) return;
  $('pname').textContent = d.project.name;
  $('mem').innerHTML = d.members.map((m) => av(m.id)).join('');
  document.body.classList.toggle('ai', d.aiEnabled);
  const reminderBanner = $('team-health-reminder');
  const reminderText = $('team-health-reminder-text');
  if (reminderBanner && reminderText) {
    reminderBanner.hidden = !d.latestReminder;
    if (d.latestReminder) {
      reminderText.textContent = `${d.latestReminder.name}：${d.latestReminder.text}`;
    }
  }

  const blockers = d.items.filter((i) => i.k === 'block' && i.open).length;
  $('bn').textContent = blockers; $('bn').hidden = !blockers;
  const roleAlerts = d.alerts.filter((a) => a.red).length;
  $('rn').textContent = roleAlerts; $('rn').hidden = !roleAlerts;

  VIEWS[currentView()]();
}

function show(view) {
  if (!VIEWS[view]) return;
  tabs.forEach((b) => b.setAttribute('aria-selected', b.dataset.t === view));
  Object.keys(VIEWS).forEach((v) => { $('v-' + v).hidden = v !== view; });
  if (location.hash !== '#' + view) history.replaceState(null, '', '#' + view);
  render();
}

function tick() {
  if (store.data) {
    const left = Math.max(0, store.data.project.deadline - Date.now());
    const h = Math.floor(left / 3600000), m = Math.floor(left / 60000) % 60, s = Math.floor(left / 1000) % 60;
    $('left').textContent = [h, m, s].map(pad).join(':');
  }
  meetTick();
}

// 入力中は画面を描き直さない(書いている文字が消えないように)
function isEditing() {
  const a = document.activeElement;
  return a && ['INPUT', 'TEXTAREA', 'SELECT'].includes(a.tagName);
}

function setupReset() {
  const btn = $('reset');
  if (!btn) return;
  const resetLabel = btn.dataset.resetLabel || 'サンプルデータに戻す';
  let armed = false;
  btn.addEventListener('click', async () => {
    if (!armed) {
      armed = true;
      btn.textContent = 'もう一度押すとこのチームの記録を消去します';
      setTimeout(() => { armed = false; btn.textContent = resetLabel; }, 4000);
      return;
    }
    armed = false;
    btn.textContent = resetLabel;
    await api.post('/api/reset');
    await refresh();
  });
}

async function start() {
  setRenderer(render);
  [initNow, initRole, initMeet, initHand, initTodo, initDict, initTimeline].forEach((f) => f());
  tabs.forEach((b) => b.addEventListener('click', () => show(b.dataset.t)));
  document.addEventListener('baton:goto', (e) => show(e.detail));
  setupReset();

  try {
    await refresh();
  } catch (e) {
    $('pname').textContent = 'サーバーに接続できません。python app.py が動いているか確認してください';
    return;
  }
  const first = location.hash.slice(1);
  show(VIEWS[first] ? first : 'now');

  tick();
  setInterval(tick, 1000);
  setInterval(() => { if (!isEditing()) refresh().catch(() => {}); }, SYNC_MS);
}

start();
