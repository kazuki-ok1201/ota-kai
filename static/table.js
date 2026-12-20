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
  const POS = [[], [[50, 79]], [[29, 50], [71, 50]], [[29, 34], [71, 34], [50, 72]], [[31, 32], [69, 32], [31, 68], [69, 68]],
    [[34, 23], [66, 23], [20, 53], [80, 53], [50, 77]], [[34, 22], [66, 22], [17, 50], [83, 50], [34, 78], [66, 78]]];
  const vase = (page.querySelector('.vase') || {}).outerHTML || '';
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // 今の画面にある食卓から、はじめの状態を読む（サーバーが描いたもの）
  let members = [...page.querySelectorAll('.seat')].map((s) => ({ name: s.querySelector('.seat-name').textContent, done: s.classList.contains('ok') }));
  const counts = (list) => ({ answered: list.filter((m) => m.done).length, total: list.length });

  // _round_table.html と同じ形で描く
  function tables(list) {
    const n = list.length;
    if (!n) return `<section><div class="board round seats0"><div class="surface"></div>${vase}</div></section>`;
    const count = n > 6 ? Math.ceil(n / 6) : 1;
    let start = 0, html = '';
    for (let k = 0; k < count; k++) {
      const size = Math.floor(n / count) + (k < n % count ? 1 : 0);
      html += '<section>' + (count > 1 ? `<h3>テーブル ${k + 1}</h3>` : '')
        + `<ul class="board round seats${size}" aria-label="${count > 1 ? `テーブル ${k + 1} の` : ''}回答の状況">`
        + POS[size].map(([x, y], i) => {
          const m = list[start + i];
          return `<li class="seat${m.done ? ' ok' : ''}" style="left:${x}%;top:${y}%"><i aria-hidden="true">${m.done ? '✓' : '···'}</i><span class="seat-name">${esc(m.name)}</span><small>${m.done ? '回答済み' : '回答中'}</small></li>`;
        }).join('')
        + `<li class="surface" aria-hidden="true"></li><li class="tb-vase" aria-hidden="true">${vase}</li></ul></section>`;
      start += size;
    }
    return html;
  }

  function words(list) {
    const { answered, total } = counts(list), ready = total > 0 && answered === total;
    // 完了画面も幹事のページと同じことばにする（main と同じ。2026-12-15）
    const talk = ready ? 'みんなの希望が<br>そろったね。' : answered === 0 ? 'みんなの回答を<br>待っているよ。' : `あと${total - answered}人だね。<br>もう少し待とうか。`;
    const info = ready ? '✓ 全員の回答がそろいました' : total === 0 ? 'まだ回答がありません' : '回答中　' + list.filter((m) => !m.done).map((m) => esc(m.name) + 'さん').join('、');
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

  // 幹事：締め切りを送った印（このタブの sessionStorage。会ごと。2026-12-17 本人の決定）
  // 戻る・進む・読み込み直しで、締め切りの途中のページが新しく読まれても、もう一度押せないようにし、終わったかを確かめる。
  // サーバーの締め切りは、お店を探し終えてから結果へ移す（1回 5 秒まで、何回か）。CLOSING_LIMIT を過ぎても締め切られていなければ、
  // 受け付けられなかったとみなして、また押せるように戻す（押せないままにしない。こちらから送り直すことはしない）
  const PENDING = 'gochimaru-closing:' + page.dataset.statusUrl;
  const CLOSING_LIMIT = 90000, CLOSING_CHECK = 2000;
  // 保存を拒否されたときも、同じページでは送信時刻を保持する。
  let pending = 0;
  try { pending = Number(sessionStorage.getItem(PENDING)) || 0; } catch {}
  function setPending(on) {
    pending = on ? Date.now() : 0;
    if (!page.dataset.statusUrl) return;
    try {
      if (on) sessionStorage.setItem(PENDING, String(pending));
      else sessionStorage.removeItem(PENDING);
    } catch { /* ページ内の値を使う */ }
  }

  // 本文の読み込みも期限に含める。中断してもサーバー側は完了し得る。
  async function bounded(url, options, ms, json = false) {
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), ms);
    try {
      const res = await fetch(url, { ...options, signal: controller.signal });
      if (!json) return res;
      if (!res.ok) throw new Error(String(res.status));
      return await res.json();
    } finally {
      clearTimeout(id);
    }
  }
  const status = ms => bounded(page.dataset.statusUrl,
    { cache: 'no-store', headers: HEADERS }, ms, true);

  // ---- 状況を見に行く ----
  const EVERY = 5000;
  let wait = EVERY, timer = null, leaving = false, sending = false;
  const net = $('[data-net]');
  // round：ページを離れるたびに進める。離れる前に始めた問い合わせ・締め切りの返事は、戻ったあとの画面に反映しない（2026-12-16）
  // seq：問い合わせが重なったとき（画面に戻った・タイマー）、最後のものだけを使う（次の予約が二重にならないように）
  let round = 0, seq = 0;
  async function poll() {
    clearTimeout(timer);
    if (leaving || sending || !page.dataset.statusUrl) return; // B_preview（status_url なし）は見に行かない。締め切りの送信中は、送信のほうが結果へ進める
    const mine = round, token = ++seq;
    const stale = () => mine !== round || token !== seq || leaving || sending;
    try {
      const s = await status(10000);
      if (stale()) return;
      net.hidden = true;
      wait = EVERY;
      if (s.closed) return finished();
      if (Array.isArray(s.members)) { update(s.members); remember(); }
      else {
        const now = counts(members);
        // 人数が変わった：読み込み直す（締め切りの確かめ・送信の途中・QR を見せている間は待つ）
        if ((s.answered !== now.answered || s.total !== now.total) && !sending && !(dialog && dialog.open) && !(qr && qr.open)) {
          leaving = true;
          location.reload();
          return;
        }
      }
    } catch (e) {
      if (stale()) return;
      net.textContent = '通信がうまくいかないよ。つながりしだい、また確かめるね。';
      net.hidden = false;
      wait = Math.min(wait * 2, 30000);
    }
    timer = setTimeout(poll, wait);
  }
  // 締め切られた（結果はもうできている）：できあがりを見せてから、結果画面へ
  function finished() {
    leaving = true;
    if (qr && qr.open) qr.close(); // QR を見せている間に締め切られた：窓を閉じてから結果へ
    setPending(false);
    const go = () => location.replace(page.dataset.resultUrl);
    if (window.GochiCooking) window.GochiCooking.ready(go); else go();
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  timer = setTimeout(poll, wait);

  // 戻るボタンで戻ってきたとき（bfcache）（2026-12-16。ChatGPT の確かめ Middish-QA-2.md の4）
  // - 締め切りの途中・結果へ移る途中だった：同じ URL を GET で読み直し、サーバーの今の状態の画面を出す（締め切られていれば結果へ。POST はくり返さない）
  // - そうでなければ：締め切りの確かめの窓を閉じ、すぐに状況を確かめ直す（止まっていた見に行く予約は、離れるときに消した）
  window.addEventListener('pagehide', () => { round++; clearTimeout(timer); });
  window.addEventListener('pageshow', (e) => {
    if (!e.persisted) return;
    if (leaving || sending) { location.replace(location.href); return; }
    if (dialog && dialog.open) dialog.close();
    if (qr && qr.open) qr.close();
    poll();
  });

  // ---- 参加者：「結果を見る」は、締め切り前なら案内だけ ----
  const resultBtn = $('[data-result-btn]');
  resultBtn && resultBtn.addEventListener('click', (e) => {
    if (!page.dataset.statusUrl) return;
    e.preventDefault();
    $('[data-info]').innerHTML = 'まだ締め切り前です。<br>幹事が締め切ると、結果を見られます。';
    poll(); // 締め切られていれば、そのまま移る
  });

  // ---- 幹事：回答用リンクの共有・コピー ----
  // スマホ（指で使う端末）で共有メニューが使えるときは「共有」、使えないときは今までどおりコピー（2026-12-20。Issue #79）
  const copy = $('[data-copy]');
  const canShare = !!navigator.share && matchMedia('(pointer: coarse)').matches;
  if (copy && canShare) copy.textContent = '回答用リンクを共有';
  copy && copy.addEventListener('click', async () => {
    const url = $('#tb-url'), fb = $('[data-feedback]');
    if (canShare) {
      fb.textContent = '';
      try { await navigator.share({ url: url.value }); return; } catch (e) {
        if (e.name === 'AbortError') return; // 共有メニューを閉じただけ
      }
    }
    try {
      await navigator.clipboard.writeText(url.value);
      fb.textContent = 'リンクをコピーしました。';
    } catch (e) {
      url.classList.add('is-shown'); // 完了画面ではリンクの文字を隠しているので、出してから選ぶ（main と同じ。2026-12-15）
      url.focus(); url.select();
      fb.textContent = 'リンクを選びました。コピーして送ってください。';
    }
  });

  // ---- 幹事：回答用リンクの QR（Issue #79） ----
  // 見せている間は、人数が変わっても読み込み直さない（読み取った人が入ったとたんに、窓が閉じてしまうため）。閉じたら、すぐ確かめる
  const qr = $('[data-qr]'), qrOpen = $('[data-qr-open]');
  if (qr && qrOpen && typeof qr.showModal === 'function') {
    qrOpen.hidden = false;
    qrOpen.addEventListener('click', () => { if (!leaving && !sending) qr.showModal(); });
    qr.querySelector('[data-qr-close]').addEventListener('click', () => qr.close());
    qr.addEventListener('close', () => poll());
  }

  // ---- 幹事：締め切りの確かめ → 調理中 → 結果 ----
  const dialog = $('[data-closing]');
  const closeForm = $('[data-close-form]');
  function warn() {
    const waitingNames = members.filter((m) => !m.done).map((m) => m.name + 'さん');
    const { answered } = counts(members);
    $('[data-warning]').textContent = waitingNames.length
      ? `${waitingNames.join('、')}が回答中です。今の回答は${answered}人分です。`
      : '全員が回答しました。';
  }
  if (dialog && closeForm && typeof dialog.showModal === 'function') {
    const confirmBtn = dialog.querySelector('[data-confirm]'), cancelBtn = dialog.querySelector('[data-cancel]');
    const err = dialog.querySelector('[data-close-error]');
    const later = (ms) => new Promise((r) => setTimeout(r, ms));
    closeForm.addEventListener('submit', (e) => {
      e.preventDefault();
      e.stopImmediatePropagation(); // form.js の送信の処理（ボタンを押せなくする・「献立を考えています」）は使わない
      if (sending || leaving) return;
      warn();
      err.hidden = true;
      dialog.showModal();
    });
    cancelBtn.addEventListener('click', () => dialog.close());
    const C = window.GochiCooking;
    // 締め切りの途中：どのボタンも押せない。調理中の重ね（cooking.js）が「処理中」の表示
    function lock() {
      sending = true;
      confirmBtn.disabled = cancelBtn.disabled = true;
      $('[data-close]').disabled = true;
      confirmBtn.setAttribute('aria-busy', 'true');
      err.hidden = true;
    }
    // うまくいかなかった：押せるように戻して、確かめの窓で知らせる（文言は今までのもの）
    let uncertain = false;
    function fail(server) {
      setPending(false);
      uncertain = !server;
      if (C) C.stop();
      sending = false;
      confirmBtn.disabled = cancelBtn.disabled = false;
      confirmBtn.removeAttribute('aria-busy');
      $('[data-close]').disabled = members.every((m) => !m.done);
      err.textContent = server
        ? 'うまく献立が作れなかったよ。回答はそのまま残っています。もう一度ためしてね。'
        : '締め切れたか確認できなかったよ。もう一度押すと、先に状況を確かめるよ。';
      err.hidden = false;
      warn();
      if (!dialog.open) dialog.showModal();
      confirmBtn.focus();
      poll();
    }
    // 締め切りを送ったが、返事を受け取れなかった（通信が切れた・ページを離れて戻った）：送り直さずに、状況（status_url）で確かめる
    async function settle() {
      if (!pending && !sending) return;
      const since = pending;
      const deadline = since + CLOSING_LIMIT;
      if (!since || since > Date.now() || deadline <= Date.now()) {
        fail(false);
        return;
      }
      lock();
      if (C && !document.querySelector('dialog.ck-overlay[open]')) C.start();
      const mine = round;
      while (Date.now() < deadline) {
        await later(Math.min(CLOSING_CHECK, deadline - Date.now()));
        if (mine !== round) return;
        const left = deadline - Date.now();
        if (left <= 0) break;
        let st;
        try { st = await status(Math.min(left, 8000)); }
        catch { if (mine !== round) return; continue; }
        if (mine !== round) return;
        if (st?.closed === true) {
          if (C) await later(Math.max(0, C.minimum - (Date.now() - since)));
          if (mine !== round) return;
          sending = false;
          finished();
          return;
        }
      }
      if (mine === round) fail(false);
    }
    dialog.addEventListener('cancel', (e) => { if (sending) e.preventDefault(); }); // 送っているあいだは Esc で閉じない
    confirmBtn.addEventListener('click', async () => {
      if (sending || leaving || pending) return;
      lock();
      const mine = round;
      // プレビューのフォームは最初から通常送信し、fetch 後の再 POST を避ける。
      if (!page.dataset.statusUrl) { closeForm.submit(); return; }
      if (uncertain) {
        let st;
        try { st = await status(8000); } catch { /* 再送せず案内する */ }
        if (mine !== round) return;
        if (st?.closed === true) { dialog.close(); finished(); return; }
        if (st?.closed !== false) { fail(false); return; }
        uncertain = false;
      }
      setPending(true);
      const since = performance.now();
      dialog.close();
      if (C) C.start();
      try {
        // app.py の close() は、結果まで作ってから結果画面へ移す（リダイレクト）。fetch はその行き先まで読む
        const res = await bounded(closeForm.action, { method: 'POST', headers: { Accept: 'text/html', 'ngrok-skip-browser-warning': '1' } }, 30000);
        if (mine !== round) return; // 離れているあいだに返ってきた：戻ったときに読み直す（上の pageshow）
        if (!res.ok) throw Object.assign(new Error(res.status), { server: true });
        if (!res.redirected) { await settle(); return; }
        leaving = true;
        // 回答した人がいなかった（幹事のページへ戻された）：そのまま読み込み直す
        if (!/\/result$/.test(new URL(res.url).pathname)) { setPending(false); location.replace(res.url); return; }
        // 印は、結果画面へ移るときまで残す（2026-12-19）。できあがりを見せている間に戻る・進むをすると、
        // ブラウザが締め切る前の幹事ページを控えから出すことがある。印があれば、押せないまま状況を確かめて結果へ進む
        const go = () => { setPending(false); location.replace(res.url); };
        if (C) {
          await later(Math.max(0, C.minimum - (performance.now() - since)));
          if (mine !== round) return;
          C.ready(go);
        } else go();
      } catch (e) {
        if (mine !== round) return;
        if (e.server) { fail(true); return; } // サーバーが失敗を返した：締め切られていない
        settle(); // 届いたか分からない：送り直さずに確かめる
      }
    });
    // ページを読んだとき（戻る・進む・読み込み直し）：締め切りの途中なら、押せないまま確かめる
    // 90 秒より前の印（先の時刻も）は、処理はもう終わっている。知らせの窓は出さずに消し、ふつうの幹事ページにする（状況はふだんの問い合わせで確かめる。2026-12-19）
    if (pending && (pending > Date.now() || Date.now() - pending >= CLOSING_LIMIT)) setPending(false);
    settle();
  }
})();
