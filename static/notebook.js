// （担当：B 小出）注文メモ帳のチャットと、回答フォーム（あいさつ → 注文票）
// デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_chat-notebook の kit/notebook.js
// 見本：06-screens/04-chat/proposals/2026-12-13_chatgpt_notebook/design.html
// ここでするのは画面の動きだけ。質問・選択肢・答えの受け取りは、サーバー（dialogue.py）が決める
// - ポムの表情：ニコッとした顔（12/13）。お品書きを差し出す・うなずく・首をかしげるの動きはそのまま
// - お品書き：開く・とじる。とじても選んだ札と文は残す。札を選んでいるあいだ「おまかせする」は押せない
// - 送るとき：そのまま送る（12/13 に、伝票をちぎってポムへ渡す動きはやめた）。2度押しはしない
// - 注文メモ帳：右上から開く。とじる・背景・Esc でとじ、開いたボタンへ戻る。入力・札・スクロールの位置はそのまま
// - 「動きを減らす」設定では、動きを出さずにすぐ送る。JavaScript なしでも、ふつうのフォームで使える
(function () {
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const T = {
    smile: 2300, // 受け取ったときの笑顔（C）を見せる長さ。待たせないよう、操作はいつでもできる
    tilt: 900, // 読み取れなかった・聞き返すときに、首をかしげている長さ
  };
  // 「なんでもいい」でお品書きを開いたときの、ポムの言葉（U7 で決めた言い方）
  const OFFER = ['そっか、じゃあ一緒に考えてみようか。', 'この中で、ちょっと気になるものはある？'];
  const MENU_ERROR = '気になる札を選ぶか、チャットで答えてね。';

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
    // 受け取ったとき：ニコッとした顔のまま。
    // 読み取れなかった・聞き返すとき：紙は受け取らず、首をかしげる
    // 12/13：受け取った紙を抱える顔（take）はやめた。受け取ったときも、ふだんのニコッとした顔
    if (chat.hasAttribute('data-accepted')) pose('listening');
    else if (chat.hasAttribute('data-retry') || chat.dataset.mode === 'ask_back') act('asking', 'tilt', T.tilt);
    else pose('asking');

    // 丸窓を押すと、せりふを全部出す（story.js がページのどこを押しても全部出す。ここは読み上げ・キーボードのため）
    milk.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') e.preventDefault(); });

    // ---- 丸窓の言葉を、一時的に差し替える（お品書きを「なんでもいい」で開いたとき） ----
    const original = lines.innerHTML;
    function say(texts) {
      lines.innerHTML = '<span class="visually-hidden">ポム：</span>' + texts.map((t) => `<span class="tele"><span>${t}</span></span>`).join('');
      lines.classList.remove('is-telling');
    }
    function unsay() { if (lines.innerHTML !== original) lines.innerHTML = original; }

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
      // 12/13：伝票をちぎってポムへ渡す動きはやめた。この送信をそのまま通す（2度押しは form.js が止める）
      sending = true;
    }, true);

    // 受け取ったあと：伝票の中身だけ、さっと出す（伝票そのものは、前のページから続いている）。メモ帳の数が弾む
    if (!reduced()) {
      form.querySelectorAll(':scope > :not(.nb-print):not(.nb-note):not(.nb-grain)').forEach((el) => {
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
      sending = false;
      pose('asking');
    });
  }

  // ---- 回答フォーム：あいさつ →「注文票を書く」→ 注文票（チャットと同じ場面・同じ伝票綴り）----
  // form.js の「0. あいさつ → 注文票」の代わり。名前・駅・予算の欄と、送る値・送り先は変えない
  const SLIP_SAY = ['いらっしゃい。ぼくはポム。', '名前・最寄り駅・予算を書いてね。'];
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
      lines.innerHTML = `<span class="visually-hidden">ポム：</span>${SLIP_SAY.map((t) => `<span class="tele"><span>${t}</span></span>`).join('')}`;
      P.pose('asking');
      if (!reduced()) {
        lines.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: 'ease-out' });
        answer.animate([{ opacity: 0, transform: 'translateY(24px)' }, { opacity: 1, transform: 'none' }], { duration: 360, easing: 'cubic-bezier(.2,.7,.3,1)' });
      }
      const first = form.querySelector('input:not([type=hidden])');
      if (first) first.focus({ preventScroll: true });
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

    // 「次へ」（入力が正しいときだけ submit が起きる）：受付の判子を押して、チャットへ（ページは滑らせず、中身だけ入れ替える）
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
      // 12/13：判子を押したら、そのままチャットへ（紙をちぎってポムへ渡す動きはやめた）
      setTimeout(() => {
        document.documentElement.classList.add('nb-vt-names'); // チャットへ移るとき、ポム・丸窓・伝票をその場に置いたままにする（vt.css）
        released = true;
        form.requestSubmit(sub && sub.form === form ? sub : undefined);
      }, 0);
    }, true);
    // 戻るボタンでこのページに戻ったとき（bfcache）、送る前の注文票に戻す
    window.addEventListener('pageshow', (e) => {
      if (!e.persisted) return;
      stamped = released = false;
      document.documentElement.classList.remove('nb-vt-names');
      box.classList.remove('is-sending');
      form.classList.remove('is-stamped');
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
