// （担当：B 小出）調理中（B案：食材から調理）。幹事のページと参加者の待機画面で読む（templates/_cooking.html）
// 見本：デザインラボ 06-screens/07-cooking/approved/2026-12-13_chatgpt_cooking-B/cooking-B.html（ChatGPT で制作。2026-12-13）
// 動き（食材が鍋へ入る・星が出る）は、見本の式をそのまま写した（デザインラボの試作 2026-12-13_claude_full-flow の kit/cooking.js）
// 見本と違うところ：
// - 別の画面ではなく、今の画面の上に重ねる（今の app.py は、締め切りの POST の中で結果まで作るため）
// - 「結果を受け取る」ボタンの代わりに、結果ができたとき（table.js が知らせる）だけ「献立ができたよ。」を出す
// static/table.js から window.GochiCooking.start()・ready(次にすること)・stop() で使う
(function () {
  const box = document.querySelector('[data-ck-overlay]');
  if (!box) return;
  const page = box.querySelector('[data-cooking]');
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const one = (s) => page.querySelector(s), all = (s) => page.querySelectorAll(s);
  const LINE = one('[data-line]').textContent, TEXT = one('[data-text]').innerHTML;
  let t = 0, finish = Infinity, origin = 0, frame = 0, barTimer = 0;
  const clamp = (x) => Math.min(1, Math.max(0, x)), ease = (x) => 0.5 - 0.5 * Math.cos(Math.PI * clamp(x));
  function pose(e, x, y, z, o) { e.style.opacity = o; e.style.transform = `translate(${x}px,${y}px) scale(${z})`; }

  function draw(now) {
    t = reduced() ? 2400 : now - origin;
    const end = finish === Infinity ? 0 : reduced() ? 1 : ease((t - finish) / 450);
    pose(one('.ck-pomu'), 0, -8 * Math.sin(end * Math.PI), 1, 1);
    for (let j = 0; j < 3; j++) {
      const start = j * 320, w = ease((t - start - 620) / 1020), f = ease((t - start) / 400);
      pose(all('.ck-food')[j], [-115, 115, -98][j] * (1 - w * w), [-64, -15, 69][j] * (1 - w) + 45 * w + (j === 2 ? 4 : 18) * Math.sin(Math.PI * w), f * (1 - w * 0.63), (1 - end) * f * (1 - ease((w - 0.86) / 0.14)));
      pose(all('.ck-star')[j], [-114, 107, 89][j], [-37, -59, 28][j] - 12 * end, end, end);
    }
    const line = end > 0.45 ? '献立ができたよ。' : t < 2250 ? '食材をそろえてるよ。' : '献立を考えています…';
    if (one('[data-line]').textContent !== line) one('[data-line]').textContent = line;
    one('[data-text]').style.visibility = end > 0.45 ? 'hidden' : 'visible';
    if (!reduced() && end < 1 && (t < 2300 || finish !== Infinity)) frame = requestAnimationFrame(draw);
  }

  function show() {
    if (box.open) return;
    if (typeof box.showModal === 'function') box.showModal(); else box.setAttribute('open', '');
    one('[data-line]').focus({ preventScroll: true });
  }
  // 進み具合のバー（#67 のものを戻した。2026-12-19、#72）：結果ができるまでの時間はふつう数秒。
  // 3秒で6割、6秒で9割ほどまで進めて、9割5分で止める。できたら満タン
  const bar = one('[data-bar]');
  function setBar(v) {
    if (!bar) return;
    bar.firstElementChild.style.width = `${Math.round(v * 100)}%`;
    bar.setAttribute('aria-valuenow', String(Math.round(v * 100)));
  }
  function runBar() {
    clearInterval(barTimer);
    const begin = performance.now();
    setBar(0);
    barTimer = setInterval(() => setBar(0.95 * (1 - Math.exp(-(performance.now() - begin) / 2600))), 150);
  }
  function endBar() { clearInterval(barTimer); setBar(1); }

  // 送っているあいだは、Esc で閉じない
  box.addEventListener('cancel', (e) => e.preventDefault());

  // できあがりのあとの移動（結果画面へ）は、ページを離れたら取り消す。戻るボタンで戻ってきたあとに、
  // 止まっていた古い移動が勝手に動かないように（2026-12-16。ChatGPT の確かめ Middish-QA-2.md の4）。戻ったあとは table.js が確かめ直す
  let next = 0;
  const cancelNext = () => { clearTimeout(next); next = 0; };
  window.addEventListener('pagehide', cancelNext);

  window.GochiCooking = {
    // 調理を始める（幹事が締め切りを送ったとき）
    start() {
      cancelNext();
      cancelAnimationFrame(frame);
      finish = Infinity;
      one('[data-line]').textContent = LINE;
      one('[data-text]').innerHTML = TEXT;
      show();
      runBar();
      origin = performance.now();
      draw(origin);
    },
    // 結果ができた：できあがりを見せてから、then（結果画面へ移る）
    ready(then) {
      if (!box.open) { this.start(); origin -= 2400; } // 参加者：始まりを飛ばして、できあがりから
      if (finish !== Infinity) return;
      cancelAnimationFrame(frame);
      finish = performance.now() - origin;
      endBar();
      draw(performance.now());
      next = setTimeout(then, reduced() ? 600 : 1100);
    },
    // うまくいかなかった：重ねたものを閉じる（知らせ方は table.js が決める）
    stop() {
      cancelNext();
      cancelAnimationFrame(frame);
      clearInterval(barTimer);
      if (typeof box.close === 'function' && box.open) box.close(); else box.removeAttribute('open');
    },
    get minimum() { return reduced() ? 0 : 1800; }, // 結果がすぐできても、食材が鍋に入るまでは見せる（ミリ秒）
  };

  // 「戻る」で戻ってきたとき（bfcache）は、重ねたものを閉じておく
  window.addEventListener('pageshow', (e) => { if (e.persisted) window.GochiCooking.stop(); });
})();
