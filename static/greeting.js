// （担当：B 小出）回答フォームのあいさつ。デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_full-flow の kit/greeting.js
// あいさつ：呼び鈴 → ポム → 注文票（担当：B 小出）
// 12/13（A が B の画面を調整）：食卓（お皿）の場面と、ポムの3回のあいさつ・伝票の場面をやめた。
// ベルを1回押すと、ポムが来て、そのまま注文票が開く（ポムのあいさつは注文票の吹き出しに1行で出す。notebook.js の SLIP_SAY）。「音なしで呼ぶ」もやめた
// 見本：06-screens/02-greeting/approved/2026-12-13_chatgpt_greeting-polish/welcome-polish.html と greeting-spec.md
// 見本の動き（時間・順番・身ぶり）をそのまま写した。見本と違うところ：
// - 集まり名は、見本の固定の名前ではなく、ページの見出し（app.py が渡す group_name）から文字として入れる
// - 最後の伝票を押すと、見本の仮の欄ではなく、今の注文票（form.html の #order-form）が同じ場所から広がる
//   （名前・駅・予算の欄、確かめ方、送り先は今のまま。notebook.js の「注文票を書く」の処理をそのまま使う）
// - 見本の「↻ はじめから」（再生の操作）は付けない
// JavaScript が動かないときは何もしない（今のあいさつと注文票が、そのまま見える）
(function () {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const form = document.getElementById('order-form');
  const opener = document.querySelector('[data-open-order]');
  const pomuTpl = document.querySelector('template[data-pomu="greeting"]');
  if (!form || !opener || !pomuTpl) return;
  const groupName = (document.querySelector('main h1') || {}).textContent || '';

  const header = document.querySelector('.site-header');
  const intro = document.createElement('div');
  intro.id = 'gt-intro';
  header.after(intro);
  document.documentElement.classList.add('gt-on');

  const $ = (s) => intro.querySelector(s);
  let timers = [], timer, ac;
  const later = (f, t) => timers.push(setTimeout(f, t));
  const clearAll = () => { timers.forEach(clearTimeout); timers = []; clearTimeout(timer); };
  function motion(el, frames, duration, delay = 0) {
    if (!reduce && el) return el.animate(frames, { duration, delay, easing: 'cubic-bezier(.32,.05,.21,1)', fill: 'both' });
  }
  // 呼び鈴の音：押したときだけ鳴らす（環境音はない）。鳴らせない端末では、音なしで進む
  function bellSound() {
    try {
      ac = ac || new AudioContext(); ac.resume();
      for (const h of [1046, 2092, 3138]) {
        const o = ac.createOscillator(), g = ac.createGain();
        o.frequency.value = h; o.connect(g).connect(ac.destination);
        g.gain.value = 0.05 * 1046 / h; g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + 0.95);
        o.start(); o.stop(ac.currentTime + 1);
      }
    } catch (e) { /* 音が出せなくても進める */ }
  }
  const text = (tag, value, attrs = '') => { const el = document.createElement('div'); el.innerHTML = `<${tag} ${attrs}></${tag}>`; el.firstChild.textContent = value; return el.firstChild; };

  const BELL = '<svg viewBox="0 0 180 130" aria-hidden="true"><defs><linearGradient id="gt-gold"><stop stop-color="#af6423"/><stop offset=".28" stop-color="#ffe49a"/><stop offset=".44" stop-color="#fff1be"/><stop offset=".76" stop-color="#e4a746"/><stop offset="1" stop-color="#a35a20"/></linearGradient></defs>'
    + '<g stroke="#874c25" stroke-width="2.5" fill="url(#gt-gold)"><ellipse cx="90" cy="104" rx="79" ry="18" fill="#79442c"/><ellipse cx="90" cy="98" rx="78" ry="17" fill="#ac6439"/><path d="M84 33V17H96V33"/><rect x="72" y="9" width="36" height="12" rx="6"/><path d="M27 90Q31 31 90 28Q149 31 153 90Q90 110 27 90Z"/><path d="M23 87Q90 105 157 87L161 96Q90 116 19 96Z"/></g><path d="M45 67Q50 51 68 43" fill="none" stroke="#fff4cb" stroke-width="7" stroke-linecap="round"/><path d="M90 81Q70 64 90 58Q110 64 90 81" fill="#ab6229"/></svg>';

  // 1. 呼び鈴のある木のカウンター（「本日のお席　〇〇 様」の札・のぞいているポム・ベル）
  function first() {
    clearAll();
    intro.className = 'counter';
    intro.innerHTML = '<div id="gt-sign"><small>グループ名</small></div><div id="gt-chef"></div><div id="gt-wood"></div><div id="gt-chime" aria-hidden="true">✦ ♪</div>'
      + `<button type="button" id="gt-bell">${BELL}<span>ベルを鳴らす</span></button>`
      + '<a id="gt-resume" href="#resume">前に回答を始めた人はこちら</a>';
    $('#gt-sign').append(text('strong', groupName));
    $('#gt-chef').append(pomuTpl.content.querySelector('.pomu').cloneNode(true));
    // 前に回答を始めた人：あいさつを飛ばして注文票を開き、「続きから答える」の欄へ（resume.js）
    $('#gt-resume').onclick = (e) => {
      e.preventDefault();
      openOrder();
      if (window.GochiResume) window.GochiResume.call(); else document.getElementById('resume')?.scrollIntoView();
    };
    $('#gt-wood').style.top = '54%';
    $('#gt-bell').style.transform = 'translate(-50%,-32%)';
    $('#gt-bell').onclick = call;
    // 幹事：予約票でベルを鳴らしてから来たとき（1分以内）は、ベルを飛ばしてポムが来るところから
    let rang = 0;
    try { rang = Number(sessionStorage.getItem('middish-rang')) || 0; sessionStorage.removeItem('middish-rang'); } catch (err) { /* なし */ }
    if (Date.now() - rang < 60000) { $('#gt-bell').style.visibility = 'hidden'; silent = true; call(); }
  }

  // 2. 呼び鈴を押すと金属の音、約0.3秒後にポムが気づいて出てきて、そのまま注文票が開く
  let called = false, silent = false;
  function call() {
    if (called) return; // ベルの二重操作・連打を止める
    called = true;
    const bell = $('#gt-bell');
    bell.disabled = true; $('#gt-bell span').style.visibility = 'hidden';
    motion($('#gt-bell rect'), [{ translate: '0 0' }, { translate: '0 8px', offset: 0.32 }, { translate: '0 0' }], 230);
    if (!silent) later(bellSound, 70);
    motion($('#gt-bell svg'), [{ rotate: '0deg' }, { rotate: '5deg' }, { rotate: '-4deg' }, { rotate: '2deg' }, { rotate: '0deg' }], 410, 100);
    later(() => {
      intro.classList.add('arrive');
      later(() => openOrder(), reduce ? 0 : 1300);
    }, reduce ? 0 : 300);
  }

  let opened = false;
  function openOrder(slip) {
    if (opened) return;
    opened = true;
    clearAll();
    const from = slip ? slip.getBoundingClientRect() : null;
    intro.remove();
    document.documentElement.classList.remove('gt-on');
    window.scrollTo(0, 0);
    opener.click(); // 今の「注文票を書く」（notebook.js）：注文票を開き、最初の欄へ移る
    const paper = form.closest('.nb-answer') || form;
    if (reduce) return;
    paper.getAnimations().forEach((a) => a.cancel());
    const to = paper.getBoundingClientRect();
    const dy = from ? from.top - to.top : 24;
    // 同じ紙が、伝票の場所から入力欄へ広がる（見本の 480ms）
    paper.animate([{ transform: `translateY(${dy}px) scale(.88)`, clipPath: 'inset(0 0 60%)', opacity: from ? 1 : 0 }, { transform: 'none', clipPath: 'inset(0 0 0%)', opacity: 1 }], { duration: 480, easing: 'cubic-bezier(.32,.05,.21,1)' });
  }

  // 戻るボタンで戻ってきたとき（bfcache）は、あいさつをくり返さない
  window.addEventListener('pageshow', (e) => { if (e.persisted && !opened) openOrder(); });
  first();
})();
