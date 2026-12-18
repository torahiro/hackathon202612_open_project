const workspace = document.body.dataset.workspaceId;
const answersList = document.querySelector('#icebreaker-answers');
const progress = document.querySelector('#icebreaker-progress');
const syncStatus = document.querySelector('#icebreaker-sync-status');

async function refreshAnswers() {
  const response = await fetch(`/api/state?workspace=${encodeURIComponent(workspace)}`, {
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) throw new Error('回答を更新できませんでした。');

  const state = await response.json();
  const answers = state.icebreaker.answers;
  progress.textContent = `${answers.length}人が回答済み`;
  answersList.replaceChildren();

  if (!answers.length) {
    const empty = document.createElement('li');
    empty.className = 'empty';
    empty.textContent = '最初の回答を待っています。投稿後は自動で更新されます。';
    answersList.append(empty);
    return;
  }

  for (const answer of answers) {
    const item = document.createElement('li');
    const name = document.createElement('strong');
    name.textContent = answer.isSelf ? `${answer.name}（あなた）` : answer.name;
    item.append(name, document.createElement('br'), document.createTextNode(answer.response));
    answersList.append(item);
  }
}

async function sync() {
  try {
    await refreshAnswers();
    syncStatus.textContent = '回答はチーム内で共有されています。';
  } catch {
    syncStatus.textContent = '回答を更新できません。接続を確認してください。';
  }
}

sync();
setInterval(sync, 8000);
