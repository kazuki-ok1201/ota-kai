// （担当：B 小出）回答フォームのあいさつ。デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_full-flow の kit/greeting.js
// あいさつ：呼び鈴 → ポム → 注文票（担当：B 小出）
// 2026-12-15（本人の決定。デザインラボ PROPOSALS.md の P-01・P-05）：
// - ベルの前の食卓の場面（お皿・カトラリー・「〇〇がお届けする」）を消し、ベルの画面から始める
// - 「呼び鈴へ進む」「音なしで呼ぶ」「注文票へ進む」のボタンと、ポムの3回目のせりふを消す
// - 幹事（会を作った直後。URL に ?admin= があるとき）は、ベルを飛ばしてポムが来るところから（音なし）。
//   伝票の上に「みんなに送るリンク」の札を出す（リンクと QR は幹事のページから読む。下の shareLink）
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

  // 幹事か：会を作ると、app.py が幹事の回答フォーム（?admin=<トークン>）へ移す。
  // トークンは organizer.js（先に読む）が、このタブに控えてアドレスから消す（2026-12-19）。ここでは、アドレス → 控えの順に見る
  const adminToken = (() => {
    const fromUrl = new URLSearchParams(location.search).get('admin') || '';
    if (fromUrl) return fromUrl;
    try { return sessionStorage.getItem('middish-admin:' + location.pathname.split('/')[2]) || ''; } catch (e) { return ''; }
  })();
  const organizer = !!adminToken;

  // みんなに送るリンク（幹事だけ）：app.py は回答フォームに回答用リンクを渡さないので、
  // 幹事のページ（/admin/<トークン>）を読み、そこにある回答用リンク（#tb-url。ngrok の公開 URL）を使う。
  // 読めなかったときだけ、この画面のアドレスから作る（localhost で開いていると、メンバーは開けないリンクになる）
  const shareLink = organizer
    ? fetch('/admin/' + encodeURIComponent(adminToken), { credentials: 'same-origin' })
        .then((r) => (r.ok ? r.text() : Promise.reject(r.status)))
        .then((html) => {
          const doc = new DOMParser().parseFromString(html, 'text/html');
          return { link: doc.querySelector('#tb-url').value, qr: doc.querySelector('[data-qr-code] svg') };
        })
        .catch(() => ({ link: location.origin + location.pathname, qr: null }))
    : null;

  // 1. 木のカウンターと呼び鈴。押すと金属の音、約0.3秒後にポムが気づく。幹事はベルを飛ばす
  function first() {
    clearAll();
    intro.className = 'counter';
    intro.removeAttribute('data-part');
    intro.innerHTML = '<div id="gt-sign"><small>―　本日のお席　―</small></div><div id="gt-chef"></div><div id="gt-mist"><i></i><i></i><i></i></div><div id="gt-wood"></div><div id="gt-chime" aria-hidden="true">✦ ♪</div>'
      + `<button type="button" id="gt-bell">${BELL}<span>ベルを鳴らす</span></button>`
      + (organizer ? '' : '<a id="gt-resume" href="#resume">前に回答を始めた人はこちら</a>');
    $('#gt-sign').append(text('strong', groupName + ' 様'));
    $('#gt-chef').append(pomuTpl.content.querySelector('.pomu').cloneNode(true));
    // 自己紹介で胸に添える手（見本と同じ形）
    $('.pomu-face').insertAdjacentHTML('afterend', '<path class="hand" d="M288 240Q275 266 240 259C215 257 218 235 235 233Q258 234 275 222" fill="#fff9ea" stroke="#d8c8af" stroke-width="2.6"/>');
    // 前に回答を始めた人：あいさつを飛ばして注文票を開き、「続きから答える」の欄へ（resume.js）
    const resume = $('#gt-resume');
    if (resume) resume.onclick = (e) => {
      e.preventDefault();
      openOrder();
      if (window.GochiResume) window.GochiResume.call(); else document.getElementById('resume')?.scrollIntoView();
    };
    const bell = $('#gt-bell');
    let called = false;
    function call(sound) {
      if (called) return; // ベルの二重操作・連打を止める
      called = true;
      bell.disabled = true; $('#gt-bell span').style.visibility = 'hidden';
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
    bell.onclick = () => call(true);
    // 幹事：ベルの画面を飛ばして、ポムが来るところから（音なし）
    // 札（本日のお席）は、ポムが話しはじめたときに1回だけ出す（2026-12-16。ページが出てくる途中で、出る → 消える → また出る、とちらついていたため）
    if (organizer) { intro.classList.add('skip'); bell.style.visibility = 'hidden'; call(false); }
  }

  // 2. 同じミルクの吹き出しで2回話す（1字43ms。1回目は全文のあと3秒で次へ。最後は止まる。3回目のせりふは 2026-12-15 に消した）
  const LINES = ['いらっしゃい。\nぼくはポム。\nこのお店の料理人だよ。', 'みんなの好みを聞いて、\nぴったりのお店を\n考えるよ。'];
  const LAST = LINES.length - 1;
  function chat() {
    $('#gt-bell').remove();
    intro.insertAdjacentHTML('beforeend', '<button type="button" id="gt-speech"><b>ポム</b><span></span><em aria-hidden="true"></em></button><div id="gt-actions"></div>');
    let page = 0, n = 0;
    const b = $('#gt-speech'), line = $('#gt-speech span'), hint = $('#gt-speech em');
    function paint() {
      const last = page === LAST, done = n >= LINES[page].length;
      line.textContent = LINES[page].slice(0, n);
      hint.innerHTML = LINES.map((_, i) => i).map((i) => `<i class="${i === page ? 'on' : ''}"></i>`).join('');
      if (!done) { timer = setTimeout(() => { n++; paint(); }, 43); return; }
      if (!last) { timer = setTimeout(() => { page++; say(); }, 3000); return; }
      present();
    }
    function say() {
      intro.dataset.part = page;
      b.setAttribute('aria-label', 'ポム　' + LINES[page].replace(/\n/g, '') + (page === LAST ? '' : '　つぎへ'));
      n = reduce ? LINES[page].length : 0;
      paint();
    }
    // 表示中に押す：その回の全文。全文のあと：次へ（手で送ったら、自動送りのタイマーは消す）
    b.onclick = () => {
      clearTimeout(timer);
      if (n < LINES[page].length) { n = LINES[page].length; paint(); } else if (page < LAST) { page++; say(); }
    };
    say();
    b.focus({ preventScroll: true });
  }

  // 3. 伝票が手前へ滑ってくる。押すと、今の注文票が広がる。幹事には、伝票の上に「みんなに送るリンク」の札
  function present() {
    if ($('#gt-slip')) return;
    const slip = document.createElement('div');
    slip.id = 'gt-slip';
    slip.tabIndex = 0;
    slip.setAttribute('role', 'button');
    slip.setAttribute('aria-label', '注文票を書く');
    slip.innerHTML = '<h2>注文票</h2>';
    slip.append(text('footer', groupName + ' 様'));
    const share = organizer ? shareCard() : null;
    $('#gt-actions').replaceChildren(...(share ? [share, slip] : [slip]));
    slip.onclick = () => openOrder(slip);
    slip.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openOrder(slip); } };
    if (share) motion(share, [{ opacity: 0, transform: 'translateY(-10px)' }, { opacity: 1, transform: 'none' }], 420);
    motion(slip, [{ opacity: 0, transform: 'translate(-22%,-32px) rotateX(68deg) scale(.32)' }, { opacity: 1, transform: 'translate(-11%,-18px) rotateX(38deg) scale(.62)', offset: 0.44 }, { transform: 'none', opacity: 1 }], 960);
  }

  // みんなに送るリンクの札：リンクの文字と、共有（スマホ）かコピーのボタン（動きは幹事のページの table.js と同じ）
  // 左に小さい QR。押すと窓で大きくする（2026-12-20。Issue #79）。QR がないとき（app.py が渡さない）は、リンクとボタンだけ
  function shareCard() {
    const card = document.createElement('div');
    card.id = 'gt-share';
    card.setAttribute('role', 'group');
    card.setAttribute('aria-labelledby', 'gt-share-title');
    card.className = 'has-qr'; // 読み込み中も QR の場所を空けておく（札の高さが動かないように）
    card.innerHTML = '<button type="button" id="gt-qr" aria-label="QRコードを大きく表示" disabled></button><p id="gt-share-title">みんなに送るリンク</p><div class="gt-share-row"><input id="gt-share-url" readonly aria-label="回答用リンク" value="読み込み中…"><button type="button" id="gt-share-copy" disabled>コピー</button></div><p id="gt-share-fb" role="status"></p>';
    const url = card.querySelector('#gt-share-url'), btn = card.querySelector('#gt-share-copy'), fb = card.querySelector('#gt-share-fb');
    const small = card.querySelector('#gt-qr');
    const canShare = !!navigator.share && matchMedia('(pointer: coarse)').matches;
    if (canShare) btn.textContent = '共有';
    const say = (s) => { fb.textContent = s; card.classList.toggle('said', !!s); };
    shareLink.then(({ link, qr }) => {
      url.value = link; btn.disabled = false;
      if (!qr || typeof HTMLDialogElement !== 'function') { small.remove(); card.classList.remove('has-qr'); return; }
      const svg = document.importNode(qr, true);
      svg.setAttribute('aria-hidden', 'true');
      small.append(svg);
      small.disabled = false;
      small.onclick = () => showQr(qr);
    });
    btn.onclick = async () => {
      if (canShare) {
        say('');
        try { await navigator.share({ url: url.value }); return; } catch (e) {
          if (e.name === 'AbortError') return; // 共有メニューを閉じただけ
        }
      }
      try {
        await navigator.clipboard.writeText(url.value);
        say('リンクをコピーしました。');
      } catch (e) {
        url.focus(); url.select();
        say('リンクを選びました。コピーして送ってください。');
      }
    };
    return card;
  }

  // QR を大きく見せる窓（幹事のページの窓と同じ形と言葉）。閉じると、押した小さい QR に戻る
  function showQr(qr) {
    let box = $('#gt-qr-box');
    if (!box) {
      box = document.createElement('dialog');
      box.id = 'gt-qr-box';
      box.setAttribute('aria-labelledby', 'gt-qr-title');
      box.innerHTML = '<h2 id="gt-qr-title">スマホで読み取ってね</h2><div id="gt-qr-code"></div><button type="button" id="gt-qr-close" autofocus>閉じる</button>';
      box.querySelector('h2').after(text('p', groupName + 'の回答フォームが開くよ。'));
      box.querySelector('#gt-qr-code').append(document.importNode(qr, true));
      box.querySelector('#gt-qr-close').onclick = () => box.close();
      intro.append(box);
    }
    box.showModal();
  }

  let opened = false;
  function openOrder(slip) {
    if (opened) return;
    opened = true;
    clearAll();
    const from = slip ? slip.getBoundingClientRect() : null;
    intro.remove();
    // 前の画面から切り替わって入ったとき（幹事）、隠れていた注文票に vt.js の「下からそっと出る」印が残っている。
    // そのまま見せると、透明からやり直して一瞬白くなる（2026-12-17）。紙が広がる動きだけにするため、印を外す
    document.querySelectorAll('main .vt-layer').forEach((el) => { el.classList.remove('vt-layer'); el.style.removeProperty('--vt-i'); });
    document.documentElement.classList.remove('gt-on');
    window.scrollTo(0, 0);
    opener.click(); // 今の「注文票を書く」（notebook.js）：注文票を開く（名前の欄へは自動で移らない。2026-12-17）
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
