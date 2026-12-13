// （担当：B 小出）みんなの食卓：参加者の待機画面（done.html）と幹事のページ（admin.html）で読む
// 見本：デザインラボ 06-screens/06-waiting/approved/ の 2026-12-13_chatgpt_waiting-table と 2026-12-13_chatgpt_admin-link（ChatGPT で制作）
// デザインラボの試作 2026-12-13_claude_full-flow の kit/table.js を、今の app.py の値に合わせたもの
// - status_url を5秒ごとに見る（static/live.js と同じ間隔。ngrok の確認ページを飛ばす印も同じ）
//   今の status は {closed, answered, total}。人数が変わったら、読み込み直して食卓を描き直す
//   A への提案どおり members [{name, done}] も返るようになったら、読み込み直さずに、その場で描き直す
// - 回答が届いた席だけ配膳する（620ms）。全員そろった瞬間に、ポムが喜び（510ms）、花瓶が揺れる（580ms）
//   読み込み直したときは、前に見た食卓（このタブの sessionStorage）と比べて、新しく届いた席だけ動かす
// - 締め切られたら、調理中（cooking.js）の「献立ができたよ。」を見せて、結果画面へ。全員の回答だけでは移らない
// - 通信が失敗したら知らせて、間をあけて確かめ直す
// - 幹事のページ：回答用リンクのコピー、締め切りの確かめ（取り消し・二重送信の防止・送信の失敗）と、調理中の表示
(function () {
  const page = document.querySelector('[data-live]');
  if (!page) return;
  const isAdmin = page.dataset.live === 'admin';
  const reduce = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (s) => page.querySelector(s);
  const HEADERS = { Accept: 'application/json', 'ngrok-skip-browser-warning': '1' };
  // 席の位置。_round_table.html の POSITIONS と同じ（3人からは円の上に等間隔。12/13 夜）
  const POS = [[], [[50, 50]], [[29, 50], [71, 50]], [[50, 21], [75.1, 64.5], [24.9, 64.5]], [[28.8, 28.8], [71.2, 28.8], [71.2, 71.2], [28.8, 71.2]], [[50, 20], [78.5, 40.7], [67.6, 74.3], [32.4, 74.3], [21.5, 40.7]], [[50, 20], [76, 35], [76, 65], [50, 80], [24, 65], [24, 35]], [[50, 17], [75.8, 29.4], [82.2, 57.3], [64.3, 79.7], [35.7, 79.7], [17.8, 57.3], [24.2, 29.4]], [[50, 17], [73.3, 26.7], [83, 50], [73.3, 73.3], [50, 83], [26.7, 73.3], [17, 50], [26.7, 26.7]], [[50, 15], [72.5, 23.2], [84.5, 43.9], [80.3, 67.5], [62, 82.9], [38, 82.9], [19.7, 67.5], [15.5, 43.9], [27.5, 23.2]], [[50, 14], [71.2, 20.9], [84.2, 38.9], [84.2, 61.1], [71.2, 79.1], [50, 86], [28.8, 79.1], [15.8, 61.1], [15.8, 38.9], [28.8, 20.9]], [[50, 13], [70, 18.9], [83.7, 34.6], [86.6, 55.3], [78, 74.2], [60.4, 85.5], [39.6, 85.5], [22, 74.2], [13.4, 55.3], [16.3, 34.6], [30, 18.9]], [[50, 13], [68.5, 18], [82, 31.5], [87, 50], [82, 68.5], [68.5, 82], [50, 87], [31.5, 82], [18, 68.5], [13, 50], [18, 31.5], [31.5, 18]]];
  const vase = '';
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // 今の画面にある食卓から、はじめの状態を読む（サーバーが描いたもの）
  let members = [...page.querySelectorAll('.seat')].map((s) => ({ name: s.querySelector('.seat-name').textContent, done: s.classList.contains('ok') }));
  const counts = (list) => ({ answered: list.filter((m) => m.done).length, total: list.length });

  // _round_table.html と同じ形で描く
  function tables(list) {
    const n = list.length;
    if (!n) return `<section><div class="board round seats0"><div class="surface"></div>${vase}</div></section>`;
    const count = n > 12 ? Math.ceil(n / 12) : 1;
    let start = 0, html = '';
    for (let k = 0; k < count; k++) {
      const size = Math.floor(n / count) + (k < n % count ? 1 : 0);
      html += '<section>' + (count > 1 ? `<h3>テーブル ${k + 1}</h3>` : '')
        + `<ul class="board round seats${size}${size >= 3 ? ' ring' : ''}${size >= 9 ? ' ring-l' : ''}" aria-label="${count > 1 ? `テーブル ${k + 1} の` : ''}回答の状況">`
        + POS[size].map(([x, y], i) => {
          const m = list[start + i];
          return `<li class="seat${m.done ? ' ok' : ''}" style="left:${x}%;top:${y}%"><i aria-hidden="true">${m.done ? '✓' : '···'}</i><span class="seat-name" title="${esc(m.name)}">${esc(m.name)}</span><small>${m.done ? '回答済み' : '回答中'}</small></li>`;
        }).join('')
        + `<li class="surface" aria-hidden="true"></li></ul></section>`;
      start += size;
    }
    return html;
  }

  function words(list) {
    const { answered, total } = counts(list), ready = total > 0 && answered === total;
    let talk, info;
    if (isAdmin) {
      talk = ready ? 'みんなの希望が<br>そろったね。' : answered === 0 ? 'みんなの回答を<br>待っているよ。' : `あと${total - answered}人だね。<br>もう少し待とうか。`;
      info = ready ? '✓ 全員の回答がそろいました' : total === 0 ? 'まだ回答がありません' : '回答中　' + list.filter((m) => !m.done).map((m) => esc(m.name) + 'さん').join('、');
    } else {
      talk = ready ? 'みんなの希望が<br>そろったね。' : answered === 0 ? 'みんなの回答を<br>待っているよ。' : `あと${total - answered}人だね。<br>もう少し待とうか。`;
      info = ready ? '✓ 全員の回答がそろいました' : total === 0 ? 'まだ回答がありません' : '回答中　' + list.filter((m) => !m.done).map((m) => esc(m.name) + 'さん').join('、');
    }
    return { answered, total, ready, talk, info };
  }

  // 席が届いた動き・全員そろった動き
  function animate(doneBefore, wasReady) {
    if (reduce()) return;
    page.querySelectorAll('.seat.ok').forEach((seat) => {
      if (doneBefore.has(seat.querySelector('.seat-name').textContent)) return;
      seat.querySelector('i').animate([{ opacity: 0, transform: 'translateY(-21px) rotate(-14deg) scale(.84)' }, { opacity: 1, transform: 'translateY(2px) rotate(2deg)', offset: 0.65 }, { transform: 'translateY(-2px)', offset: 0.85 }, { transform: 'none' }], { duration: 620, easing: 'ease-out' });
    });
    if (words(members).ready && !wasReady) {
      $('[data-pomu]').firstElementChild.animate([{ transform: 'none' }, { transform: 'translateY(-9px) rotate(-4deg)' }, { transform: 'none' }], { duration: 510, delay: 310 });
      page.querySelectorAll('.vase').forEach((v) => v.animate([{ rotate: '0deg' }, { rotate: '-8deg' }, { rotate: '6deg' }, { rotate: '0deg' }], { duration: 580, delay: 320 }));
    }
  }

  function update(list) {
    const before = members, w = words(list), wasReady = words(before).ready;
    const doneBefore = new Set(before.filter((m) => m.done).map((m) => m.name));
    if (JSON.stringify(before) === JSON.stringify(list)) return;
    members = list;
    $('[data-table]').innerHTML = tables(list);
    $('[data-count]').textContent = `回答 ${w.answered} / ${w.total}人`;
    $('[data-talk]').innerHTML = '<span class="visually-hidden">ポム：</span>' + w.talk;
    if (w.info !== null) $('[data-info]').innerHTML = w.info;
    const plate = $('[data-pomu]');
    plate.querySelector('.cheer')?.remove();
    if (w.ready) plate.insertAdjacentHTML('beforeend', '<span class="cheer" aria-hidden="true">✦<span>✦</span></span>');
    if (isAdmin) {
      $('[data-badge]').textContent = w.ready ? '全員回答済み' : '受付中';
      const btn = $('[data-close]');
      btn.classList.toggle('primary', w.ready);
      btn.classList.toggle('pending', !w.ready);
      if (!sending) btn.disabled = w.answered === 0;
      btn.toggleAttribute('data-keep-disabled', w.answered === 0); // form.js が「戻る」のあとで押せなくしないように
      $('[data-close-note]').hidden = w.answered > 0;
      if (dialog && dialog.open) warn();
    }
    animate(doneBefore, wasReady);
  }

  // 読み込み直したとき：前に見た食卓と比べて、新しく届いた席だけ動かす
  const KEY = 'gochimaru-table:' + page.dataset.statusUrl;
  try {
    if (!page.dataset.statusUrl) throw new Error('B_preview'); // 見に行かない画面では、覚えも比べもしない
    const seen = JSON.parse(sessionStorage.getItem(KEY) || 'null');
    if (seen) animate(new Set(seen.filter((m) => m.done).map((m) => m.name)), words(seen).ready);
  } catch (e) { /* 使えないときは動かさない */ }
  const remember = () => { if (!page.dataset.statusUrl) return; try { sessionStorage.setItem(KEY, JSON.stringify(members)); } catch (e) { /* 使えないときは覚えない */ } };
  remember();

  // ---- 状況を見に行く ----
  const EVERY = 5000;
  let wait = EVERY, timer = null, leaving = false, sending = false;
  const net = $('[data-net]');
  async function poll() {
    clearTimeout(timer);
    if (leaving || !page.dataset.statusUrl) return; // B_preview（status_url なし）は見に行かない
    try {
      const res = await fetch(page.dataset.statusUrl, { cache: 'no-store', headers: HEADERS });
      if (!res.ok) throw new Error(res.status);
      const s = await res.json();
      net.hidden = true;
      wait = EVERY;
      if (s.closed) return finished();
      if (Array.isArray(s.members)) { update(s.members); remember(); }
      else {
        const now = counts(members);
        // 人数が変わった：読み込み直す（締め切りの確かめ・送信の途中は待つ）
        if ((s.answered !== now.answered || s.total !== now.total) && !sending && !(dialog && dialog.open)) {
          leaving = true;
          location.reload();
          return;
        }
      }
    } catch (e) {
      net.textContent = '通信がうまくいかないよ。つながりしだい、また確かめるね。';
      net.hidden = false;
      wait = Math.min(wait * 2, 30000);
    }
    timer = setTimeout(poll, wait);
  }
  // 締め切られた（結果はもうできている）：できあがりを見せてから、結果画面へ
  function finished() {
    leaving = true;
    const go = () => location.replace(page.dataset.resultUrl);
    if (window.GochiCooking) window.GochiCooking.ready(go); else go();
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  timer = setTimeout(poll, wait);

  // ---- 参加者：「結果を見る」は、締め切り前なら案内だけ ----
  const resultBtn = $('[data-result-btn]');
  resultBtn && resultBtn.addEventListener('click', (e) => {
    if (!page.dataset.statusUrl) return;
    e.preventDefault();
    $('[data-info]').innerHTML = 'まだ締め切り前です。<br>幹事が締め切ると、結果を見られます。';
    poll(); // 締め切られていれば、そのまま移る
  });

  // ---- 幹事：回答用リンクのコピー ----
  const copy = $('[data-copy]');
  copy && copy.addEventListener('click', async () => {
    const url = $('#tb-url'), fb = $('[data-feedback]');
    try {
      await navigator.clipboard.writeText(url.value);
      fb.textContent = 'リンクをコピーしました。';
    } catch (e) {
      url.classList.add('is-shown'); url.focus(); url.select();
      fb.textContent = 'リンクを選びました。コピーして送ってください。';
    }
  });

  // ---- 幹事：締め切りの確かめ → 調理中 → 結果 ----
  const dialog = $('[data-closing]');
  const closeForm = $('[data-close-form]');
  function warn() {
    const waitingNames = members.filter((m) => !m.done).map((m) => m.name + 'さん');
    const { answered } = counts(members);
    $('[data-warning]').textContent = waitingNames.length
      ? `${waitingNames.join('、')}が回答中です。`
      : '全員が回答しました。';
  }
  if (dialog && closeForm && typeof dialog.showModal === 'function') {
    const confirmBtn = dialog.querySelector('[data-confirm]'), cancelBtn = dialog.querySelector('[data-cancel]');
    const err = dialog.querySelector('[data-close-error]');
    const later = (ms) => new Promise((r) => setTimeout(r, ms));
    closeForm.addEventListener('submit', (e) => {
      e.preventDefault();
      e.stopImmediatePropagation(); // form.js の送信の処理（ボタンを押せなくする・「献立を考えています」）は使わない
      if (sending) return;
      warn();
      err.hidden = true;
      dialog.showModal();
    });
    cancelBtn.addEventListener('click', () => dialog.close());
    dialog.addEventListener('cancel', (e) => { if (sending) e.preventDefault(); }); // 送っているあいだは Esc で閉じない
    confirmBtn.addEventListener('click', async () => {
      if (sending) return; // 二重送信を防ぐ
      sending = true;
      confirmBtn.disabled = cancelBtn.disabled = true;
      $('[data-close]').disabled = true;
      confirmBtn.setAttribute('aria-busy', 'true');
      err.hidden = true;
      const C = window.GochiCooking, since = performance.now();
      dialog.close();
      if (C) C.start();
      try {
        // app.py の close() は、結果まで作ってから結果画面へ移す（リダイレクト）。fetch はその行き先まで読む
        const res = await fetch(closeForm.action, { method: 'POST', headers: { Accept: 'text/html', 'ngrok-skip-browser-warning': '1' } });
        if (!res.ok) throw Object.assign(new Error(res.status), { server: true });
        leaving = true;
        if (!res.redirected) { closeForm.submit(); return; } // B_preview：送った値を見せる画面
        // 回答した人がいなかった（幹事のページへ戻された）：そのまま読み込み直す
        if (!/\/result$/.test(new URL(res.url).pathname)) { location.replace(res.url); return; }
        if (C) {
          await later(Math.max(0, C.minimum - (performance.now() - since)));
          C.ready(() => location.replace(res.url));
        } else location.replace(res.url);
      } catch (e) {
        if (C) C.stop();
        sending = false;
        confirmBtn.disabled = cancelBtn.disabled = false;
        confirmBtn.removeAttribute('aria-busy');
        $('[data-close]').disabled = members.every((m) => !m.done);
        err.textContent = e.server
          ? 'うまく献立が作れなかったよ。回答はそのまま残っています。もう一度ためしてね。'
          : 'うまく届かなかったよ。もう一度ためしてね。';
        err.hidden = false;
        dialog.showModal();
        confirmBtn.focus();
        poll();
      }
    });
  }
})();
