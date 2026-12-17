// 取り込み元：ota-kai origin/main の static/top.js（A 大森。12/13）。デザインラボで予約票の探し方を変え（2026-12-15）、入り口 → ベルの画面をフェードにし、ベルからも作成できるようにした（2026-12-16）
// トップ：①お店の入り口 ⇄ ②予約票 を、その場で入れ替える。使い方はポップアップ（dialog）
(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const tp = document.querySelector('.tp');
    if (!tp) return;
    tp.classList.add('is-js');
    const how = document.getElementById('how');
    // 入り口 → 予約票（2026-12-16 本人の決定：フェード版。見本 Middish-fade.html）
    // 入り口が 0.44 秒で消え、予約票が 0.36 秒で出る。回転・スライドはしない。入力欄へは自動で移らない（スマホでキーボードが急に出ないように）
    // 動いているあいだは押せない（連打で二重に動かさない）。もどるは、ふつうの重ね替え（vt.css の soft）
    const go = (step) => {
      if (how && how.open) how.close();
      // 見えなくなったボタンにフォーカスが残らないように、行き先の見出しへ移す（入力欄ではないので、キーボードは出ない）
      const land = () => {
        const to = step === 'seat' ? tp.querySelector('.tp-title') : tp.querySelector('.tp-door [data-go="seat"]');
        if (to) { if (!to.matches('a, button')) to.tabIndex = -1; to.focus({ preventScroll: true }); }
      };
      const run = () => { tp.dataset.step = step; window.scrollTo(0, 0); if (!tp.inert) land(); };
      const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (step === 'seat' && !reduced && tp.animate) {
        if (tp.inert) return;
        tp.inert = true;
        const out = tp.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 440, easing: 'ease-in-out', fill: 'forwards' });
        out.finished
          .then(() => { run(); out.cancel(); return tp.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 360, easing: 'ease-out' }).finished; })
          .catch(() => { run(); out.cancel(); })
          .finally(() => { tp.inert = false; land(); });
        return;
      }
      if (!document.startViewTransition || reduced) { run(); return; }
      document.startViewTransition(run);
    };
    document.querySelectorAll('[data-go]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); go(a.dataset.go); }));
    document.querySelectorAll('[data-open-how]').forEach((a) => a.addEventListener('click', (e) => { e.preventDefault(); how.showModal(); }));
    document.querySelectorAll('[data-close-how]').forEach((b) => b.addEventListener('click', () => how.close()));
    how?.addEventListener('click', (e) => { if (e.target === how) how.close(); }); // 外側を押すと閉じる
    if (location.hash === '#seat' || document.querySelector('.tp-seat .error:not([hidden])')) tp.dataset.step = 'seat';
  });
})();

// 3：グループを作成するとベルが鳴る（チャイムの音）。そのあと送る。幹事はベルの画面を飛ばして、ポムが来るところから（greeting.js）
document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('.tp-seat form'); // 予約票は前の B の見た目（.ticket）にしたので、場所で探す（2026-12-15）
  if (!form) return;
  let rang = false, timer = 0;
  const bell = document.querySelector('.tp-bell');
  // ベル本体からも作成できる（2026-12-16 本人の決定）。押すと、作成ボタンと同じ送信（入力の確かめも同じ）
  if (bell) {
    bell.removeAttribute('aria-hidden');
    bell.setAttribute('role', 'button');
    bell.tabIndex = 0;
    bell.setAttribute('aria-label', 'ベルを鳴らしてグループを作成');
    bell.classList.add('is-button');
    bell.addEventListener('click', () => form.requestSubmit());
    bell.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); form.requestSubmit(); } });
  }
  // 戻るボタンで戻ってきたとき（bfcache）：ベルを鳴らす前に戻す（送る予約は、離れるときに消す）
  window.addEventListener('pagehide', () => { clearTimeout(timer); });
  window.addEventListener('pageshow', (e) => {
    if (!e.persisted) return;
    rang = false;
    if (bell) bell.classList.remove('is-ringing');
  });
  form.addEventListener('submit', (e) => {
    if (rang) { e.preventDefault(); return; } // 連打：鳴らすのも送るのも1回だけ
    if (!form.checkValidity()) return;
    e.preventDefault();
    rang = true;
    bell.classList.add('is-ringing');
    // 「動きを減らす」設定では、ベルを揺らさない（音と送信はそのまま）
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      bell.querySelector('.tp-knob').animate([{ translate: '0 0' }, { translate: '0 8px', offset: .32 }, { translate: '0 0' }], 230);
      bell.querySelector('svg').animate([{ rotate: '0deg' }, { rotate: '5deg' }, { rotate: '-4deg' }, { rotate: '2deg' }, { rotate: '0deg' }], { duration: 410, delay: 100 });
    }
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      [1318, 1975].forEach((f, i) => { const o = ac.createOscillator(), g = ac.createGain(); o.frequency.value = f; g.gain.setValueAtTime(.18 / (i + 1), ac.currentTime); g.gain.exponentialRampToValueAtTime(.001, ac.currentTime + 1.2); o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + 1.2); });
    } catch (err) { /* 音が出せないときは、鳴らさずに進む */ }
    try { sessionStorage.setItem('middish-rang', String(Date.now())); } catch (err) { /* 使えないときは、ベルの画面から */ }
    timer = setTimeout(() => form.submit(), 900);
  });
});
