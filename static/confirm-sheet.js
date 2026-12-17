// （担当：B 小出）確認画面で読む。デザインラボの試作 2026-12-13_claude_full-flow の kit/confirm-sheet.js（2026-12-15 に写した）
// 好みの確認（確定デザイン 2026-12-13）の動き。見本 index.html の count・draw・feedback・送信の場面を、
// 本物の値（サーバーが描いた行・data-init・data-estimated）とふつうのフォーム送信に合わせて書き直したもの。
// JavaScript がなくても、ラジオボタンとふつうの送信（POST → 完了画面）で使える
(() => {
  const page = document.querySelector('.cs-page');
  const form = page && page.querySelector('.cs-form');
  if (!form) return;

  const SAY = { '-2': '今日はやめておこうか。', '-1': 'ちょっと気分じゃないかも。', '0': 'どっちでもいいよ。', '1': 'けっこう好きかも。', '2': 'それ、食べたいな。' };
  const listed = form.querySelector('.cs-listed');
  const more = form.querySelector('.cs-more');
  const others = form.querySelector('.cs-others');
  const changed = form.querySelector('.cs-changed');
  const plate = page.querySelector('.nb-plate');
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 見本の move()：同じ要素の前の動きを止めてから動かす。動きを減らす設定では動かさない
  function move(node, frames, duration, delay = 0) {
    if (!node || calm() || !node.animate) return;
    node.getAnimations().filter((a) => a.id === 'gesture').forEach((a) => a.cancel());
    const a = node.animate(frames, { duration, delay, fill: 'backwards', easing: 'ease-out' });
    a.id = 'gesture';
  }

  // ---- 1行ずつ：今の値・はじめの値・推定か ----
  const rows = [...form.querySelectorAll('.cs-row')].map((box) => {
    const faces = {};
    // 顔の絵は、src と style の両方を覚える（app.py の inline_static は、絵を透明な src と style の背景で見せるため。2026-12-15）
    box.querySelectorAll('.cs-pick input').forEach((i) => { const img = i.parentNode.querySelector('img'); faces[i.value] = { src: img.getAttribute('src'), style: img.getAttribute('style') || '' }; });
    return { box, init: box.dataset.init, estimated: box.dataset.estimated === '1', faces,
      get value() { const c = box.querySelector('.cs-pick input:checked'); return c ? c.value : box.dataset.init; } };
  });
  const edited = (r) => r.value !== r.init;

  function count() {
    const c = rows.filter(edited).length;
    changed.textContent = c ? c + '件を変更' : '全' + rows.length + 'ジャンル';
    if (more) more.querySelector('summary').textContent = 'そのほかのジャンル（' + others.children.length + '件）';
  }

  // 見本の draw()：推定のものは、はじめの値に戻すと推定の表示に戻る
  function draw(r) {
    const e = edited(r);
    r.box.classList.toggle('guess', r.estimated && !e);
    r.box.querySelector('.cs-badge').textContent = e ? '✓ 変更済み' : r.estimated ? '推定' : '回答から';
    { const img = r.box.querySelector('.cs-voice img'), f = r.faces[r.value]; img.src = f.src; if (f.style) img.setAttribute('style', f.style); else img.removeAttribute('style'); }
    r.box.querySelector('.cs-voice p').textContent = SAY[r.value];
    count();
  }

  // 見本の feedback()：お皿 410ms・吹き出しの顔 380ms・選んだ顔 340ms・ひとこと 220ms・上のポム 420ms
  function feedback(box) {
    move(box.querySelector('.cs-voice .cs-cut'), [{ transform: 'none' }, { transform: 'rotate(-7deg) translateY(-3px)' }, { transform: 'none' }], 380);
    move(box.querySelector('.cs-dish'), [{ transform: 'rotate(-5deg)' }, { transform: 'translateY(-6px) rotate(1deg)', offset: .38 }, { transform: 'translateY(1px) rotate(-6deg)', offset: .78 }, { transform: 'rotate(-5deg)' }], 410);
    move(box.querySelector('input:checked + span .cs-cut'), [{ transform: 'none' }, { transform: 'translateY(4px) rotate(4deg)', offset: .4 }, { transform: 'none' }], 340);
    move(box.querySelector('.cs-voice p'), [{ opacity: .4, transform: 'translateY(3px)' }, { opacity: 1, transform: 'none' }], 220);
    move(plate && plate.querySelector('.pomu'), [{ transform: 'none' }, { transform: 'translateY(5px) rotate(3deg)' }, { transform: 'none' }], 420);
  }

  rows.forEach((r) => {
    r.box.querySelector('.cs-pick').addEventListener('change', () => { draw(r); feedback(r.box); });
  });

  // 普通の札を変えても、その場では動かさない。たたんだときに、好みの付いた札を上へ移す（見本と同じ）
  if (more) {
    more.addEventListener('toggle', () => {
      if (!more.open) rows.forEach((r) => { if (r.box.parentNode === others && r.value !== '0') listed.append(r.box); });
      count();
    });
  }

  // ---- 送信の場面 ----
  const dlg = document.getElementById('cs-receipt');
  const send = form.querySelector('.cs-send');
  const notice = form.querySelector('.cs-notice');
  const msg = dlg.querySelector('.cs-msg');
  const ticket = dlg.querySelector('.cs-ticket');
  const receiver = dlg.querySelector('.cs-receiver');
  const stamp = dlg.querySelector('.cs-seal img');
  const next = dlg.querySelector('.cs-next');
  const retry = dlg.querySelector('.cs-retry');
  const SEND_LABEL = send.textContent;

  // 受け取るポム（聞く顔）。_poses.html の絵を使う
  const tpl = document.querySelector('template[data-pomu="listening"]');
  const holder = receiver.querySelector('.pomu');
  if (tpl && holder) {
    const svg = tpl.content.querySelector('svg').cloneNode(true);
    svg.setAttribute('viewBox', '65 22 270 342');
    // 見本と同じ：両手で注文票を持つ（腕は CSS で隠し、この手と紙を帽子の手前に足す）
    const hold = '<g class="hold"><g transform="rotate(-5 200 271)"><rect x="145" y="240" width="110" height="72" rx="4" fill="#fffdf5" stroke="#cbb395" stroke-width="3"/><path d="M154 252H246 M154 267H246 M154 282H246 M154 297H246" stroke="#e3d4be" stroke-width="2"/></g><g fill="#fff9ea" stroke="#d8c8af" stroke-width="3" stroke-linecap="round"><path d="M113 236 Q94 245 111 271 Q128 290 154 281 C179 272 164 247 146 253 L127 257"/><path d="M287 236 Q306 245 289 271 Q272 290 246 281 C221 272 236 247 254 253 L273 257"/></g></g>';
    const hat = svg.querySelector('.pomu-hat');
    if (hat) hat.insertAdjacentHTML('beforebegin', hold);
    else { const body = svg.querySelector('.pomu-body-group'); if (body) body.insertAdjacentHTML('beforeend', hold); }
    holder.append(svg);
  }

  let state = 'idle'; // idle → sending → done（成功。もう送らない）／ failed → idle
  // 送っている間と、成功したあとは、Esc でとじない（とじると、二重に送れてしまうため）
  dlg.addEventListener('cancel', (e) => { if (state !== 'failed') e.preventDefault(); });
  dlg.addEventListener('close', () => {
    if (state === 'failed') {
      state = 'idle';
      // アプリの form.js は、送信のたびに二度押しの印（data-submitted）を付けてボタンを押せなくする。失敗したときは外す
      delete form.dataset.submitted;
      form.querySelectorAll('button').forEach((b) => { b.disabled = false; });
      send.removeAttribute('aria-disabled');
      send.textContent = SEND_LABEL;
      notice.textContent = '送信できませんでした。選んだ内容はそのままです。もう一度送ってください。';
      send.focus({ preventScroll: true });
    }
  });
  retry.addEventListener('click', () => dlg.close());

  // 戻るボタンでこの画面に戻ったとき（bfcache）：受け付けの窓を閉じて、送る前に戻す（2026-12-16。ChatGPT の確かめ Middish-QA-2.md の3）
  // 窓が開いたままだと、完了画面へ進むほかに何もできなくなるため。選んだ値はそのまま。
  // 受け付けたあとなら、そう書いておく。もう一度送ると、回答の直しになる（完了画面の「自分の回答を直す」と同じ画面・同じ送り先）
  let round = 0; // ページを離れる前に始めた送信の返事は、戻ったあとの画面に反映しない
  window.addEventListener('pageshow', (e) => {
    if (!e.persisted) return;
    round++;
    const accepted = state === 'done';
    state = 'idle';
    if (dlg.open) dlg.close();
    dlg.classList.remove('accepted');
    delete form.dataset.submitted;
    form.querySelectorAll('button').forEach((b) => { b.disabled = false; });
    send.removeAttribute('aria-disabled');
    send.textContent = SEND_LABEL;
    notice.textContent = accepted ? 'この回答は受け付けました。変えるときは、選び直してもう一度送ってください。' : '';
  });

  const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (state !== 'idle') return; // 連打・Enter の二度押しを止める
    state = 'sending';
    send.setAttribute('aria-disabled', 'true');
    send.textContent = '送っています';
    notice.textContent = '';
    dlg.classList.remove('accepted');
    next.hidden = true;
    retry.hidden = true;
    dlg.querySelector('.cs-summary').textContent = '全' + rows.length + 'ジャンル　・　変更 ' + rows.filter(edited).length + '件';
    msg.textContent = '注文票を受け取っているよ。';
    dlg.showModal();
    move(ticket, [{ opacity: 0, transform: 'translateY(50px) rotate(4deg)' }, { opacity: 1, transform: 'none' }], 400);
    move(receiver, [{ transform: 'none' }, { transform: 'translateY(6px) rotate(2deg)' }, { transform: 'none' }], 440, 210);

    // 本当に送る（送り先はフォームと同じ）。成功＝サーバーが完了画面へ進めたとき
    const mine = round;
    const request = fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin' })
      .then((res) => {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        // 受け付けた＝保存して完了画面（…/done）へ進めたとき。幹事は完了画面から幹事のページ（/admin/…）へ進む（app.py の confirm・done）
        // 締め切られたあとなどは、保存せずに別の画面（結果）へ進めるので、受け付けたとは出さず、その画面へそのまま進む（JS なしで送ったときと同じ）
        const to = new URL(res.url).pathname;
        const donePath = new URL(form.action, location.href).pathname.replace(/\/confirm$/, '/done');
        if (to === donePath || to.startsWith('/admin/')) return res.url;
        if (mine === round) location.assign(res.url);
        return new Promise(() => {}); // 判子は押さない（このページは離れる）
      });
    const minimum = wait(calm() ? 0 : 620); // 注文票が渡りきるまでは、判子を押さない
    Promise.all([request, minimum]).then(([url]) => {
      if (mine !== round) return;
      state = 'done';
      next.href = url;
      next.hidden = false;
      dlg.classList.add('accepted');
      msg.textContent = 'ありがとう。受け取ったよ。';
      send.textContent = '送信しました';
      move(stamp, [{ opacity: 0, transform: 'scale(1.65) rotate(-20deg)' }, { opacity: 1, transform: 'scale(.92) rotate(-9deg)', offset: .7 }, { opacity: 1, transform: 'rotate(-9deg)' }], 310);
      move(ticket, [{ transform: 'none' }, { transform: 'translateY(3px)' }, { transform: 'none' }], 180, 160);
      next.focus({ preventScroll: true });
    }, () => minimum.then(() => {
      if (mine !== round) return;
      state = 'failed';
      msg.textContent = 'うまく届かなかったよ。\nもう一度送ってね。';
      retry.hidden = false;
      retry.focus({ preventScroll: true });
    }));
  });

  rows.forEach((r) => { if (edited(r)) draw(r); }); // 戻る操作で、ブラウザが選択を覚えていたとき
  count();
})();
