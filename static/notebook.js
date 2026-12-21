// （担当：B 小出）注文メモ帳のチャットと、回答フォーム（あいさつ → 注文票）
// デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_chat-notebook の kit/notebook.js
// 見本：06-screens/04-chat/proposals/2026-12-13_chatgpt_notebook/design.html
// ここでするのは画面の動きだけ。質問・選択肢・答えの受け取りは、サーバー（dialogue.py）が決める
// - ポムの表情：ふだんは B（聞く・お品書きを差し出す・うなずく・手を伸ばす・首をかしげる）。答えを受け取ったときだけ C（目を細めてメモを抱える）
// - お品書き：開く・とじる。とじても選んだ札と文は残す。札を選んでいるあいだ「おまかせする」は押せない
// - 送るとき（伝票綴り・提案 A）：上の1枚の、見出しと答えの行をミシン目からちぎって、手を伸ばしたポムへ渡し、それから送る。
//   ちぎった下には次の伝票（番号が1つ進む）が見える。2度押しはしない
// - 注文メモ帳：右上から開く。とじる・背景・Esc でとじ、開いたボタンへ戻る。入力・札・スクロールの位置はそのまま
// - 「動きを減らす」設定では、動きを出さずにすぐ送る。JavaScript なしでも、ふつうのフォームで使える
(function () {
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const T = {
    smile: 2300, // 受け取ったときの笑顔（C）を見せる長さ。待たせないよう、操作はいつでもできる
    tear: 180, // ミシン目からちぎるまで
    fly: 400, // ポムの手へ渡るまで（合わせて 0.58 秒）
    tilt: 900, // 読み取れなかった・聞き返すときに、首をかしげている長さ
  };
  // 「なんでもいい」でお品書きを開いたときの、ポムの言葉（U7 で決めた言い方）
  const OFFER = ['そっか、じゃあ一緒に考えてみようか。', 'この中で、ちょっと気になるものはある？'];
  const MENU_ERROR = '気になる札を選ぶか、ことばを添えてね。';

  // ---- ポム（チャットと注文票で共通）----
  // <template data-pomu="状態"> の SVG を使う。表情は見本の art と同じ形で足す（B は基本、C は受け取ったときだけ）
  function makePomu(plate) {
    const svgs = {};
    document.querySelectorAll('template[data-pomu]').forEach((t) => {
      const s = t.content.querySelector('svg');
      if (s) svgs[t.dataset.pomu] = s.outerHTML;
    });
    let poseTimer = null;
    // 見本の art と同じ形で、表情を足す（B は基本、C は受け取ったときだけ）
    function pose(state, act) {
      const el = plate.querySelector('.pomu');
      if (!el || !svgs[state]) return;
      el.dataset.state = state;
      el.innerHTML = svgs[state];
      el.querySelector('svg').setAttribute('viewBox', '65 22 270 342'); // ポムを大きく（足元の影は皿が受け持つ）
      if (act) el.dataset.act = act; else delete el.dataset.act;
      const face = el.querySelector('.pomu-face');
      const add = (p, s) => p.insertAdjacentHTML('beforeend', s);
      if (act === 'agree') face.querySelectorAll('.pomu-eye-lid ellipse').forEach((e) => e.setAttribute('ry', 6));
      if (act === 'take') {
        face.querySelectorAll('.pomu-eye-lid').forEach((e) => e.remove());
        add(face, '<path d="M154 199 Q165 182 176 199 M224 199 Q235 182 246 199" fill="none" stroke="#554439" stroke-width="6" stroke-linecap="round"/>');
        const mouth = face.querySelector('.pomu-mouth-open, path');
        if (mouth) mouth.remove();
        add(face, '<path d="M187 211 Q200 215 213 211 Q210 234 200 232 Q190 232 187 211" fill="#915644"/>');
        add(el.querySelector('.pomu-body-group'), '<g class="nb-hold"><g transform="rotate(-5 200 271)"><rect x="145" y="240" width="110" height="72" rx="4" fill="#fffdf5" stroke="#cbb395" stroke-width="3"/><path d="M154 252H246 M154 267H246 M154 282H246 M154 297H246" stroke="#e3d4be" stroke-width="2"/><g fill="none" stroke="#b7412a" stroke-width="3"><circle cx="223" cy="286" r="16"/><path d="M215 286l6 6 10-13"/></g></g><g fill="#fff9ea" stroke="#d8c8af" stroke-width="3" stroke-linecap="round"><path d="M113 236 Q94 245 111 271 Q128 290 154 281 C179 272 164 247 146 253 L127 257"/><path d="M287 236 Q306 245 289 271 Q272 290 246 281 C221 272 236 247 254 253 L273 257"/></g></g>');
      }
    }
    // しばらくしたら、ふだんの「聞く」顔へ戻す
    function act(state, a, back) {
      clearTimeout(poseTimer);
      pose(state, a);
      if (back) poseTimer = setTimeout(() => pose('asking'), back);
    }
    return { pose, act, stop: () => clearTimeout(poseTimer), get el() { return plate.querySelector('.pomu'); } };
  }

  // ---- ちぎって渡す（チャットと注文票で共通）----
  // 伝票の上の2行（見出しと、答え・宛名）を、ミシン目からちぎってポムの手へ渡す。伝票全体は薄くも小さくもしない
  // inner：ちぎる紙の中身（HTML）。done：渡し終えたら呼ぶ
  // 送る前の待ち時間（ちぎる・渡す）は、ページを離れたら取り消す。戻るボタンで戻ってきたあとに、
  // 止まっていた待ち時間の続きで勝手に送り直さないように（2026-12-16。ChatGPT の確かめ Middish-QA.md の1）
  const pending = new Set();
  function later(fn, ms) {
    const id = setTimeout(() => { pending.delete(id); fn(); }, ms);
    pending.add(id);
  }
  window.addEventListener('pagehide', () => { pending.forEach(clearTimeout); pending.clear(); });
  function tearOff(form, plate, inner, done) {
    const r = form.getBoundingClientRect();
    const tear = document.createElement('div');
    tear.className = 'ticket nb-tear';
    tear.setAttribute('aria-hidden', 'true');
    tear.innerHTML = inner;
    Object.assign(tear.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: '80px' });
    document.body.appendChild(tear);
    // 行き先：ポムが抱えるメモの位置と大きさ（SVG の viewBox 65 22 270 342 の中の 200,276、幅 110）
    const p = plate.getBoundingClientRect();
    const tx = p.left + p.width * (200 - 65) / 270, ty = p.top + p.height * (276 - 22) / 342;
    const k = (p.width * 110 / 270) / r.width;
    const dx = tx - (r.left + r.width / 2), dy = ty - (r.top + 40);
    const f = T.tear / (T.tear + T.fly);
    tear.animate([
      { transform: 'none' },
      { transform: 'translate(-3px,-9px) rotate(-3deg)', offset: f, easing: 'cubic-bezier(.3,.6,.4,1)' },
      { transform: `translate(${dx}px,${dy}px) rotate(-5deg) scale(${k})` },
    ], { duration: T.tear + T.fly, easing: 'cubic-bezier(.45,0,.3,1)', fill: 'forwards' });
    // 紙は、ページが替わるまでポムの手の中に残す（次のページで、同じ紙を抱えている）
    later(done, T.tear + T.fly);
    return tear;
  }
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function setup() {
    const chat = document.querySelector('[data-chat-scene]');
    if (!chat) return;
    const form = chat.querySelector('form.nb-order');
    const plate = chat.querySelector('.nb-plate');
    const milk = chat.querySelector('.nb-milk');
    const lines = milk.querySelector('.nb-lines');

    const P = makePomu(plate);
    const pose = P.pose, act = P.act;
    // 注文票から来たとき（15秒以内に渡した印がある）：受け取った紙を抱えて迎える。印は1回で消す
    try {
      const at = Number(sessionStorage.getItem(HANDED));
      sessionStorage.removeItem(HANDED);
      if (at && Date.now() - at < 15000) { chat.setAttribute('data-arrived', ''); chat.setAttribute('data-accepted', ''); }
    } catch (err) { /* 使えないときは、ふつうの顔で迎える */ }
    // 受け取ったとき：ちぎった紙を、はじめから手に抱えている（前のページの続き）。
    // 読み取れなかった・聞き返すとき：紙は受け取らず、首をかしげる
    if (chat.hasAttribute('data-accepted')) act('listening', 'take', T.smile);
    else if (chat.hasAttribute('data-retry') || chat.dataset.mode === 'ask_back') act('asking', 'tilt', T.tilt);
    else pose('asking');

    // 丸窓を押すと、せりふを全部出す（story.js がページのどこを押しても全部出す。ここは読み上げ・キーボードのため）
    milk.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') e.preventDefault(); });

    // ---- 丸窓の言葉を、一時的に差し替える（お品書きを「なんでもいい」で開いたとき） ----
    let original = null; // 差し替える直前の言葉（打ち込みを済ませて、全部出た形で取っておく）
    function say(texts) {
      if (lines.storyFinish) lines.storyFinish();
      if (original === null) original = lines.innerHTML;
      lines.innerHTML = '<span class="visually-hidden">ポム：</span>' + texts.map((t) => `<span class="tele"><span>${t}</span></span>`).join('');
      lines.classList.remove('is-telling');
    }
    function unsay() { if (original !== null && lines.innerHTML !== original) lines.innerHTML = original; }

    if (!form) return;
    const area = form.querySelector('textarea[data-chat-text]');
    const field = area && area.closest('.nb-field');
    const fieldHome = field && field.parentNode;
    const fieldNext = field && field.nextSibling;
    const menu = form.querySelector('details.nb-menu');
    const tags = [...form.querySelectorAll('.menu-tag input[type=checkbox]')];
    const hint = document.getElementById('chat-error');

    // ---- 文の欄：枠を超えたら折り返し、24px ずつ伸びる（最大7行）。Enter で送る。変換中の Enter は送らない ----
    if (area) {
      const LINE = 24, MAX = LINE * 7;
      const fit = () => {
        if (area.value.includes('\n')) area.value = area.value.replace(/\r?\n/g, ' ');
        area.style.height = 'auto';
        const border = area.offsetHeight - area.clientHeight;
        const h = Math.max(LINE * 2, Math.ceil((area.scrollHeight + border) / LINE) * LINE);
        area.style.height = Math.min(h, MAX) + 'px';
        area.classList.toggle('is-full', h > MAX);
      };
      area.addEventListener('input', () => {
        fit();
        if (hint) hint.hidden = true;
        hideMenuError();
        const el = plate.querySelector('.pomu');
        // 書いているあいだ、耳をすます（受け取りの笑顔の途中でも、書きはじめたらこちらを先にする）
        if (el && el.dataset.act !== 'hear') act('asking', 'hear');
      });
      area.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter' || e.isComposing || e.keyCode === 229) return;
        e.preventDefault();
        if (chat.dataset.mode === 'pick_one') { if (hint) hint.hidden = false; return; } // 札を選んでから送る
        const by = menu && menu.open ? form.querySelector('.nb-decide') : form.querySelector('.nb-send');
        form.requestSubmit(by || undefined);
      });
      area.addEventListener('blur', () => { const el = plate.querySelector('.pomu'); if (el && el.dataset.act === 'hear') pose('asking'); });
      fit();
      window.__nbFit = fit;
    }

    // ---- お品書き ----
    const extra = form.querySelector('.nb-extra');
    const close = form.querySelector('.nb-close');
    const omit = form.querySelector('.nb-omit');
    const count = form.querySelector('.nb-count');
    const menuError = form.querySelector('.nb-menu__error');
    function hideMenuError() { if (menuError) menuError.hidden = true; }
    function putField(inMenu) {
      if (!field) return;
      if (inMenu) {
        extra.after(field);
        extra.hidden = true;
        extra.setAttribute('aria-expanded', 'true');
      } else {
        fieldHome.insertBefore(field, fieldNext);
        if (extra) { extra.hidden = false; extra.setAttribute('aria-expanded', 'false'); }
      }
    }
    function picked() { return tags.filter((t) => t.checked).length; }
    function refresh() {
      const n = picked();
      if (count) count.textContent = n ? `${n}つ選択中` : 'いくつでも';
      if (omit) omit.disabled = n > 0; // 札を選んでいるあいだは「おまかせ」「特にない」と一緒に送らない（U3）
      if (menu) menu.classList.toggle('has-picks', n > 0);
    }
    if (menu) {
      if (close) close.hidden = false;
      menu.addEventListener('toggle', () => {
        form.classList.toggle('is-menu', menu.open);
        if (menu.open) {
          putField(area && area.value.trim() !== '');
          if (hint) hint.hidden = true;
          if (!chat.dataset.offered) act('asking', 'welcome', 900);
          const h = menu.querySelector('.nb-menu__title');
          if (h && document.activeElement && document.activeElement.closest('.nb-menu') === null) h.focus();
        } else {
          putField(false);
          hideMenuError();
          if (chat.dataset.offered) { delete chat.dataset.offered; unsay(); }
        }
      });
      extra && extra.addEventListener('click', () => { putField(true); area.focus(); });
      close && close.addEventListener('click', () => {
        menu.open = false;
        const s = menu.querySelector('summary');
        if (s) s.focus();
      });
      form.addEventListener('change', (e) => {
        if (!tags.includes(e.target)) return;
        refresh();
        hideMenuError();
        if (e.target.checked) act('asking', 'agree', 500);
      });
      refresh();
    }
    // 「なんでもいい」：はじめは送らずに、お品書きを差し出す（U7）。お品書きの中の「おまかせする」は、そのまま送る
    const any = form.querySelector('[data-offer-menu]');
    if (any && menu) {
      any.addEventListener('click', (e) => {
        if (area && area.value.trim()) return; // 文があれば、そのまま「なんでもいい＋文」で送る
        e.preventDefault();
        chat.dataset.offered = '1';
        say(OFFER);
        menu.open = true;
        act('asking', 'welcome', 900);
      });
    }

    // ---- 送る ----
    let sending = false, released = false; // released：動きのあとの本当の送信（1回だけ通す）
    function wordsOf(sub) {
      const w = [];
      if (sub && sub.name === 'button') w.push(sub.value);
      tags.filter((t) => t.checked).forEach((t) => w.push(t.value));
      if (area && area.value.trim()) w.push(area.value.trim());
      return w;
    }
    form.addEventListener('submit', (e) => {
      if (released) { released = false; return; } // form.js へ渡す（2度押しは form.js が止める）
      if (sending) { e.preventDefault(); e.stopImmediatePropagation(); return; }
      const sub = e.submitter;
      const words = wordsOf(sub);
      // お品書きの「決定」で、何も選んでいないとき
      if (!words.length && menu && menu.open) {
        e.preventDefault(); e.stopImmediatePropagation();
        if (menuError) { menuError.textContent = MENU_ERROR; menuError.hidden = false; }
        return;
      }
      if (!words.length) return; // 空のまま：form.js が欄の下にエラーを出す
      // 動きを減らす設定：動きを出さず、この送信をそのまま通す（submit の中で送り直すと、ブラウザは無視する）
      if (reduced()) { sending = true; pose('asking', 'reach'); return; }
      e.preventDefault();
      e.stopImmediatePropagation();
      sending = true;
      chat.classList.add('is-sending');
      form.inert = true; // 動いているあいだは押せない（2度押しを防ぐ）
      P.stop();
      pose('asking', 'reach'); // 受け取る手を伸ばす（受け取れたかは、まだ分からないので B のまま）
      const go = () => {
        form.inert = false;
        released = true;
        form.requestSubmit(sub && sub.form === form ? sub : undefined); // ここからは form.js が2度押しを止める
      };
      flight(words.join('、'), go);
    }, true);

    // 上の1枚の「見出しと答え」の2行を、ミシン目からちぎってポムの手へ渡す（伝票全体は薄くも小さくもしない）
    const num = form.querySelector('.nb-num');
    const numText = num ? num.textContent : '';
    function flight(text, done) {
      tearOff(form, plate, `<div class="nb-print"><p class="order-title">${esc(form.querySelector('.order-title').textContent)}</p><span class="nb-num">${esc(numText)}</span></div><p class="nb-tear__ans">${esc(text)}</p>`, done);
      // ちぎった下は、次の伝票：番号が1つ進む
      if (num) num.textContent = 'No. ' + String((parseInt(numText.replace(/\D/g, ''), 10) || 0) + 1).padStart(2, '0');
    }

    // 受け取ったあと：伝票の中身だけ、さっと出す（伝票そのものと「注文票」のリボンは、前のページから続いているので動かさない）。メモ帳の数が弾む
    if (!reduced()) {
      form.querySelectorAll(':scope > :not(.md-ribbon):not(.nb-print):not(.nb-note):not(.nb-grain)').forEach((el) => {
        el.animate([{ opacity: 0, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }], { duration: 200, easing: 'ease-out' });
      });
      if (chat.hasAttribute('data-accepted') && !chat.hasAttribute('data-arrived')) {
        const tally = document.querySelector('.nb-tally');
        if (tally) tally.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.22)' }, { transform: 'scale(1)' }], { duration: 320, delay: 200 });
      }
    }

    // 戻るボタンでこのページに戻ったとき（bfcache）、送る前の状態に戻す
    window.addEventListener('pageshow', (e) => {
      if (!e.persisted) return;
      sending = released = false;
      P.stop();
      form.inert = false;
      chat.classList.remove('is-sending');
      document.querySelectorAll('.nb-tear').forEach((s) => s.remove());
      if (num) num.textContent = numText;
      pose('asking');
    });
  }

  // ---- 回答フォーム：あいさつ →「注文票を書く」→ 注文票（チャットと同じ場面・同じ伝票綴り）----
  // form.js の「0. あいさつ → 注文票」の代わり。名前・駅・予算の欄と、送る値・送り先は変えない
  const SLIP_SAY = '名前・最寄り駅・予算を書いてね。';
  const HANDED = 'gochimaru-handed'; // 注文票をポムへ渡した時刻（チャットで、受け取った紙を抱えて迎えるため）
  function setupForm() {
    const box = document.querySelector('.nb-form[data-order-steps]');
    if (!box) return;
    const plate = box.querySelector('.nb-plate');
    const P = makePomu(plate);
    const lines = box.querySelector('.nb-lines');
    const answer = box.querySelector('.nb-answer');
    const form = box.querySelector('form');
    P.pose(box.classList.contains('is-open') ? 'asking' : 'greeting');

    // 「注文票を書く」：丸窓の言葉が替わり、伝票が下から短く入る（0.36 秒）。ポムはチャットと同じ「聞く」顔
    const open = box.querySelector('[data-open-order]');
    open && open.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopImmediatePropagation(); // form.js の同じ処理は動かさない
      box.classList.add('is-open');
      lines.innerHTML = `<span class="visually-hidden">ポム：</span><span class="tele"><span>${SLIP_SAY}</span></span>`;
      P.pose('asking');
      if (!reduced()) {
        lines.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: 'ease-out' });
        answer.animate([{ opacity: 0, transform: 'translateY(24px)' }, { opacity: 1, transform: 'none' }], { duration: 360, easing: 'cubic-bezier(.2,.7,.3,1)' });
      }
      // 名前の欄には自動で移らない（2026-12-17 本人の決定・C案）。スマホで勝手にキーボードが開かないように、欄を押してから書きはじめる。
      // キーボードで操作している人のために、押したボタン（開くと消える）のかわりに注文票そのものへ移る。次の Tab で名前の欄に入る
      form.tabIndex = -1;
      form.focus({ preventScroll: true });
    }, true);

    // 書き終えた欄に ✓ の判子。書いているあいだ、ポムは耳をすます
    const rows = [...form.querySelectorAll('.ticket-row')];
    const refresh = () => rows.forEach((row) => {
      const inputs = [...row.querySelectorAll('input')];
      const filled = inputs.length && (inputs[0].type === 'radio' ? inputs.some((i) => i.checked) : inputs.every((i) => i.value.trim() && i.checkValidity()));
      row.classList.toggle('is-filled', !!filled);
    });
    form.addEventListener('input', (e) => {
      refresh();
      if (e.target.type !== 'radio' && P.el && P.el.dataset.act !== 'hear') P.act('asking', 'hear');
    });
    form.addEventListener('change', refresh);
    form.addEventListener('focusout', () => { if (P.el && P.el.dataset.act === 'hear') P.pose('asking'); });
    refresh();

    // 「次へ」（入力が正しいときだけ submit が起きる）：受付の判子 → 手を伸ばすポムへ、見出しと宛名の2行をちぎって渡す
    // → ちぎった下から、チャットの伝票（本日のご注文 No. 01・ご注文をどうぞ）がのぞく → チャットへ（ページは滑らせず、中身だけ入れ替える）
    const print = form.querySelector('.nb-print'), to = form.querySelector('.nb-to');
    const printHTML = print.innerHTML, toHTML = to.outerHTML;
    // ちぎる紙の判子は、注文票の判子の要素を写す（src を書き直さない。app.py の inline_static が、絵を style で見せるため）
    const stamp = form.querySelector('.ticket-stamp');
    const stampHTML = stamp ? Object.assign(stamp.cloneNode(), { className: 'ticket-stamp nb-tear__stamp' }).outerHTML : '';
    let stamped = false, released = false;
    form.addEventListener('submit', (e) => {
      if (released) { released = false; return; } // form.js へ渡す（2度押しは form.js が止める）
      if (stamped) { e.preventDefault(); e.stopImmediatePropagation(); return; }
      stamped = true;
      form.classList.add('is-stamped');
      if (reduced()) return; // 動きを減らす設定：判子は止まった絵で出し、そのまま送る
      e.preventDefault();
      e.stopImmediatePropagation();
      box.classList.add('is-sending');
      const sub = e.submitter;
      later(() => P.act('asking', 'reach'), 200);
      later(() => {
        tearOff(form, plate, `<div class="nb-print"><p class="order-title">注文票</p></div>${toHTML}${stampHTML}`, () => {
          document.documentElement.classList.add('nb-vt-names'); // チャットへ移るとき、ポム・丸窓・伝票をその場に置いたままにする（vt.css）
          try { sessionStorage.setItem(HANDED, String(Date.now())); } catch (err) { /* 使えないときは、ふつうの顔で迎える */ }
          released = true;
          form.requestSubmit(sub && sub.form === form ? sub : undefined);
        });
        // ちぎった下は、チャットの1枚目の伝票
        form.classList.remove('is-stamped');
        print.innerHTML = '<h2 class="order-title">本日のご注文</h2><span class="nb-num">No. 01</span>';
        // 宛名は、そのときの要素を探し直す（戻るボタンで戻って2回目に渡すとき、前の要素はもうページにない）
        const toNow = form.querySelector('.nb-to');
        if (toNow) toNow.outerHTML = '<p class="nb-note nb-to"><span>ご注文をどうぞ</span></p>';
      }, 380);
    }, true);
    // 戻るボタンでこのページに戻ったとき（bfcache）、送る前の注文票に戻す
    window.addEventListener('pageshow', (e) => {
      if (!e.persisted) return;
      stamped = released = false;
      P.stop();
      document.documentElement.classList.remove('nb-vt-names');
      box.classList.remove('is-sending');
      form.classList.remove('is-stamped');
      document.querySelectorAll('.nb-tear').forEach((t) => t.remove());
      print.innerHTML = printHTML;
      const now = form.querySelector('.nb-to');
      if (now) now.outerHTML = toHTML;
      P.pose('asking');
    });
  }

  // ---- 注文メモ帳 ----
  function setupBook() {
    const book = document.getElementById('memo-book');
    const open = document.querySelector('.nb-book-open');
    if (!book || !open || typeof book.showModal !== 'function') return;
    let opener = null;
    open.addEventListener('click', (e) => {
      e.preventDefault();
      opener = open;
      const y = window.scrollY;
      book.showModal();
      window.scrollTo(0, y);
      book.querySelector('.nb-book__close').focus();
    });
    book.querySelector('.nb-book__close').addEventListener('click', () => book.close());
    // 背景（紙の外）を押したら、とじる
    book.addEventListener('click', (e) => {
      if (e.target !== book) return;
      const r = book.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) book.close();
    });
    book.addEventListener('close', () => { if (opener) opener.focus({ preventScroll: true }); opener = null; });
  }

  function start() { setup(); setupForm(); setupBook(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
