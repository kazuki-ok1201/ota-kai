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
      if (document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) document.startViewTransition(run); else run();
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
  const form = document.querySelector('.tp-ticket');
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
