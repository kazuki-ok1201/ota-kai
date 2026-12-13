// （担当：B 小出）回答フォームのあいさつ。デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_full-flow の kit/greeting.js
// あいさつ：食卓 → 呼び鈴 → ポム → 注文票（担当：B 小出）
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

  const SPRIG = '<svg id="gt-sprig" viewBox="0 0 100 22" aria-hidden="true"><path d="M5 8Q25 22 47 11M53 11Q75 22 95 8" fill="none" stroke="#718052" stroke-width="1.6"/><g fill="#66815d"><path id="gt-leaf" d="M23 14Q8 19 5 8Q16 5 23 14M35 14Q23 15 22 3Q33 3 35 14M37 14Q27 13 23 21Q33 24 37 14"/><use href="#gt-leaf" transform="translate(100) scale(-1 1)"/></g><g fill="#c25c37"><circle cx="46" cy="9" r="4"/><circle cx="54" cy="9" r="4"/><circle cx="50" cy="15" r="4"/></g></svg>';
  const BELL = '<svg viewBox="0 0 180 130" aria-hidden="true"><defs><linearGradient id="gt-gold"><stop stop-color="#af6423"/><stop offset=".28" stop-color="#ffe49a"/><stop offset=".44" stop-color="#fff1be"/><stop offset=".76" stop-color="#e4a746"/><stop offset="1" stop-color="#a35a20"/></linearGradient></defs>'
    + '<g stroke="#874c25" stroke-width="2.5" fill="url(#gt-gold)"><ellipse cx="90" cy="104" rx="79" ry="18" fill="#79442c"/><ellipse cx="90" cy="98" rx="78" ry="17" fill="#ac6439"/><path d="M84 33V17H96V33"/><rect x="72" y="9" width="36" height="12" rx="6"/><path d="M27 90Q31 31 90 28Q149 31 153 90Q90 110 27 90Z"/><path d="M23 87Q90 105 157 87L161 96Q90 116 19 96Z"/></g><path d="M45 67Q50 51 68 43" fill="none" stroke="#fff4cb" stroke-width="7" stroke-linecap="round"/><path d="M90 81Q70 64 90 58Q110 64 90 81" fill="#ab6229"/></svg>';
  const CUTLERY = '<svg class="ut" viewBox="0 0 40 220" aria-hidden="true"><path fill="#e6c382" stroke="#956433" stroke-width="2" d="M5 5L3 60Q3 72 16 79L11 205Q20 220 29 205L24 79Q37 71 37 60L35 5H31L29 54H24L22 5H18L16 54H11L9 5Z"/></svg>'
    + '<svg class="ut right" viewBox="0 0 40 220" aria-hidden="true"><path fill="#e6c382" stroke="#956433" stroke-width="2" d="M28 5Q6 18 6 105L19 112L14 205Q23 220 32 205Z"/></svg>';

  // 1. 食卓（お皿・カトラリー・小枝・集まり名が順に出る）→ 約3.3秒で視点が上がる
  function first() {
    clearAll();
    intro.className = 'counter';
    intro.removeAttribute('data-part');
    intro.innerHTML = '<div id="gt-sign"><small>―　本日のお席　―</small></div><div id="gt-chef"></div><div id="gt-mist"><i></i><i></i><i></i></div><div id="gt-wood"></div><div id="gt-chime" aria-hidden="true">✦ ♪</div>'
      + `<button type="button" id="gt-bell" disabled>${BELL}<span>ベルを鳴らす</span></button>`
      + `<div id="gt-tabletop"><div id="gt-present">ごちまるがお届けする</div><div id="gt-place"><div id="gt-china"></div>${CUTLERY}<div id="gt-title">${SPRIG}<small>本日のご予約</small></div></div><div id="gt-caption">みんなで囲む、ひとつの食卓</div></div>`
      + '<button type="button" id="gt-skip">呼び鈴へ進む ›</button>'
      + '<a id="gt-resume" href="#resume">前に回答を始めた人はこちら</a>';
    $('#gt-sign').append(text('strong', groupName + ' 様'));
    const title = $('#gt-title');
    title.insertBefore(text('strong', groupName), title.lastElementChild.nextSibling);
    title.append(text('small', '様'));
    $('#gt-chef').append(pomuTpl.content.querySelector('.pomu').cloneNode(true));
    // 自己紹介で胸に添える手（見本と同じ形）
    $('.pomu-face').insertAdjacentHTML('afterend', '<path class="hand" d="M288 240Q275 266 240 259C215 257 218 235 235 233Q258 234 275 222" fill="#fff9ea" stroke="#d8c8af" stroke-width="2.6"/>');
    $('#gt-skip').onclick = counter;
    // 前に回答を始めた人：あいさつを飛ばして注文票を開き、「続きから答える」の欄へ（resume.js）
    $('#gt-resume').onclick = (e) => {
      e.preventDefault();
      openOrder();
      if (window.GochiResume) window.GochiResume.call(); else document.getElementById('resume')?.scrollIntoView();
    };
    if (!reduce) later(counter, 3300);
  }

  // 2. 木のカウンターへ。呼び鈴を押すと金属の音、約0.3秒後にポムが気づく
  function counter() {
    clearAll();
    if (!$('#gt-tabletop')) return; // 2回目は何もしない
    const skip = $('#gt-skip');
    skip.disabled = true;
    motion($('#gt-tabletop'), [{ transform: 'perspective(950px) rotateX(0)' }, { transform: 'perspective(950px) translateY(54%) rotateX(32deg)', opacity: 1, offset: 0.62 }, { transform: 'perspective(950px) translateY(99%) rotateX(60deg)', opacity: 0.1 }], 1150);
    motion($('#gt-wood'), [{ top: '5%' }, { top: '54%' }], 1120);
    motion($('#gt-bell'), [{ transform: 'translate(-50%,145%) scale(.64)', opacity: 0 }, { transform: 'translate(-50%,-32%)', opacity: 1 }], 800, 340);
    later(() => {
      $('#gt-tabletop').remove();
      $('#gt-wood').getAnimations().forEach((a) => a.cancel());
      $('#gt-bell').getAnimations().forEach((a) => a.cancel());
      skip.disabled = false;
      skip.textContent = '音なしで呼ぶ ›';
      const bell = $('#gt-bell');
      bell.disabled = false;
      // キーボードで「呼び鈴へ進む」を押した人は、そのままベルへ（自動で進んだときは、フォーカスを動かさない）
      if (document.activeElement === skip) bell.focus({ preventScroll: true });
      let called = false;
      function call(sound) {
        if (called) return; // ベルの二重操作・連打を止める
        called = true;
        skip.remove(); bell.disabled = true; $('#gt-bell span').style.visibility = 'hidden';
        motion($('#gt-bell rect'), [{ translate: '0 0' }, { translate: '0 8px', offset: 0.32 }, { translate: '0 0' }], 230);
        if (sound) later(bellSound, 70);
        motion($('#gt-bell svg'), [{ rotate: '0deg' }, { rotate: '5deg' }, { rotate: '-4deg' }, { rotate: '2deg' }, { rotate: '0deg' }], 410, 100);
        later(() => {
          intro.classList.add('arrive');
          const mouth = $('.pomu-face path'), smile = mouth.getAttribute('d');
          mouth.setAttribute('d', 'M194 215a6 7 0 1 0 12 0a6 7 0 1 0 -12 0');
          later(() => {
            mouth.setAttribute('d', smile);
            intro.classList.add('talk');
            motion($('.pomu'), [{ transform: 'none' }, { transform: 'translateY(12px) rotate(6deg)' }, { transform: 'none' }], 670);
            motion($('.pomu-face'), [{ translate: '0 0' }, { translate: '0 9px' }, { translate: '0 0' }], 670);
            later(chat, reduce ? 0 : 520);
          }, reduce ? 0 : 1120);
        }, reduce ? 0 : 300);
      }
      skip.onclick = () => call(false);
      bell.onclick = () => call(true);
    }, reduce ? 0 : 1150);
  }

  // 3. 同じミルクの吹き出しで3回話す（1字43ms。1・2回目は全文のあと3秒で次へ。最後は止まる）
  const LINES = ['いらっしゃい。\nぼくはポム。\nこのお店の料理人だよ。', 'みんなの好みを聞いて、\nぴったりのお店を\n考えるよ。', 'まずは注文票を\n書いてね。'];
  function chat() {
    $('#gt-bell').remove();
    intro.insertAdjacentHTML('beforeend', '<button type="button" id="gt-speech"><b>ポム</b><span></span><em aria-hidden="true"></em></button><div id="gt-actions"><button type="button" id="gt-pass">注文票へ進む ›</button></div>');
    let page = 0, n = 0;
    const b = $('#gt-speech'), line = $('#gt-speech span'), hint = $('#gt-speech em');
    function paint() {
      const last = page === 2, done = n >= LINES[page].length;
      line.textContent = LINES[page].slice(0, n);
      hint.innerHTML = [0, 1, 2].map((i) => `<i class="${i === page ? 'on' : ''}"></i>`).join('');
      if (!done) { timer = setTimeout(() => { n++; paint(); }, 43); return; }
      if (!last) { timer = setTimeout(() => { page++; say(); }, 3000); return; }
      present();
    }
    function say() {
      intro.dataset.part = page;
      b.setAttribute('aria-label', 'ポム　' + LINES[page].replace(/\n/g, '') + (page === 2 ? '' : '　つぎへ'));
      n = reduce ? LINES[page].length : 0;
      paint();
    }
    // 表示中に押す：その回の全文。全文のあと：次へ（手で送ったら、自動送りのタイマーは消す）
    b.onclick = () => {
      clearTimeout(timer);
      if (n < LINES[page].length) { n = LINES[page].length; paint(); } else if (page < 2) { page++; say(); }
    };
    $('#gt-pass').onclick = () => openOrder();
    say();
    b.focus({ preventScroll: true });
  }

  // 4. 伝票が手前へ滑ってくる。押すと、今の注文票が広がる
  function present() {
    if ($('#gt-slip')) return;
    const slip = document.createElement('div');
    slip.id = 'gt-slip';
    slip.tabIndex = 0;
    slip.setAttribute('role', 'button');
    slip.setAttribute('aria-label', '注文票を書く');
    slip.innerHTML = '<h2>注文票</h2>';
    slip.append(text('footer', groupName + ' 様'));
    // 見本と同じく、伝票が出たら「注文票へ進む」は伝票に置きかわる（フォーカスがあれば伝票へ移す）
    const pass = $('#gt-pass'), passFocused = document.activeElement === pass;
    $('#gt-actions').replaceChildren(slip);
    if (passFocused) slip.focus({ preventScroll: true });
    slip.onclick = () => openOrder(slip);
    slip.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openOrder(slip); } };
    motion(slip, [{ opacity: 0, transform: 'translate(-22%,-32px) rotateX(68deg) scale(.32)' }, { opacity: 1, transform: 'translate(-11%,-18px) rotateX(38deg) scale(.62)', offset: 0.44 }, { transform: 'none', opacity: 1 }], 960);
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
