// 取り込み元：ota-kai origin/main の static/top.js（A 大森。12/13）。デザインラボで予約票の探し方を変え（2026-12-15）、入り口 → ベルの画面の動きを足した（2026-12-16）
// トップ：①お店の入り口 ⇄ ②予約票 を、その場で入れ替える。使い方はポップアップ（dialog）
(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const tp = document.querySelector('.tp');
    if (!tp) return;
    tp.classList.add('is-js');
    const how = document.getElementById('how');
    const go = (step) => {
      if (how && how.open) how.close();
      const run = () => { tp.dataset.step = step; window.scrollTo(0, 0); if (step === 'seat') setTimeout(() => document.getElementById('group_name')?.focus({ preventScroll: true }), 350); };
      if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) { run(); return; }
      if (step !== 'seat') { document.startViewTransition(run); return; } // もどるは、ふつうの重ね替え（vt.css の soft）
      // 入り口 → ベルの画面：ラボの最終版のあいさつ（お皿の場面 → カウンター）と同じ動き（2026-12-16 本人。お皿は出さない）
      // 入り口の画面（写し）が手前へ倒れて消え、木のカウンターが上から下りてきて、ベルが奥からせり上がる（約1.3秒）
      const door = tp.querySelector('.tp-door');
      const r = door.getBoundingClientRect();
      const ghost = document.createElement('div');
      ghost.className = 'tp tp-ghost';
      ghost.setAttribute('aria-hidden', 'true');
      ghost.inert = true;
      const copy = door.cloneNode(true);
      copy.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
      ghost.append(copy);
      Object.assign(ghost.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' });
      document.body.append(ghost);
      run();
      const ease = 'cubic-bezier(.32,.05,.21,1)';
      ghost.animate([{ transform: 'perspective(950px) rotateX(0)' }, { transform: 'perspective(950px) translateY(54%) rotateX(32deg)', opacity: 1, offset: 0.62 }, { transform: 'perspective(950px) translateY(99%) rotateX(60deg)', opacity: 0.1 }],
        { duration: 1150, easing: ease, fill: 'both' }).finished.finally(() => ghost.remove());
      tp.querySelector('.tp-counter--seat')?.animate([{ top: '5%' }, { top: '54%' }], { duration: 1120, easing: ease, fill: 'backwards' });
      // ベルは、カウンターがほぼ下りてから、カウンターの奥からせり上がる（予約票の上を通らないように、短い距離で）
      tp.querySelector('.tp-bell')?.animate([{ transform: 'translate(-50%,38%) scale(.7)', opacity: 0 }, { transform: 'translateX(-50%)', opacity: 1 }], { duration: 560, delay: 720, easing: ease, fill: 'backwards' });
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
  let rang = false;
  form.addEventListener('submit', (e) => {
    if (rang || !form.checkValidity()) return;
    e.preventDefault();
    rang = true;
    const bell = document.querySelector('.tp-bell');
    bell.classList.add('is-ringing');
    bell.querySelector('.tp-knob').animate([{ translate: '0 0' }, { translate: '0 8px', offset: .32 }, { translate: '0 0' }], 230);
    bell.querySelector('svg').animate([{ rotate: '0deg' }, { rotate: '5deg' }, { rotate: '-4deg' }, { rotate: '2deg' }, { rotate: '0deg' }], { duration: 410, delay: 100 });
    try {
      const ac = new (window.AudioContext || window.webkitAudioContext)();
      [1318, 1975].forEach((f, i) => { const o = ac.createOscillator(), g = ac.createGain(); o.frequency.value = f; g.gain.setValueAtTime(.18 / (i + 1), ac.currentTime); g.gain.exponentialRampToValueAtTime(.001, ac.currentTime + 1.2); o.connect(g).connect(ac.destination); o.start(); o.stop(ac.currentTime + 1.2); });
    } catch (err) { /* 音が出せないときは、鳴らさずに進む */ }
    try { sessionStorage.setItem('middish-rang', String(Date.now())); } catch (err) { /* 使えないときは、ベルの画面から */ }
    setTimeout(() => form.submit(), 900);
  });
});
