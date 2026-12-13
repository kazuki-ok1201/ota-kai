// トップの場面の演出（担当：B 小出）
// ページング型：ホイール・スワイプ・キーの1回の操作で、1場面だけ進む。場面をまたいでポムと後ろの形が残る。
// デザインラボのプロトタイプ（07-prototypes/interactions/2026-12-12_claude_scroll-scenes、「強」で承認 2026-12-12）の
// lib/config.js・paging.js・character.js・background.js・opening.js をつなげ、最後にアプリ用の起動を足したもの。
// ライブラリは使わない。動きの値はいちばん上の SCENE_CONFIG にまとめてある。
// 「動きを減らす」設定のときは動かさず、場面を縦に並べる（top.html のフォームはそのまま使える）

// ======== config.js ========
// 動きの調整用パラメータ（ここ1か所にまとめる）
// 「参考」は、参考サイトで実際に確かめた値（分析レポート 3章）。
window.SCENE_CONFIG = {
  // ---- 場面の切り替え（ページング型：1回の操作で1場面進む）----
  paging: {
    // 12/13：下へ滑らせず、その場で入れ替える（今の場面が消えて、次の場面が出る）。前の値は 1200 / 1200 / 0 / 100
    exitDuration: 220,    // 今の場面が消える時間（ms）
    enterDuration: 320,   // 次の場面が出る時間（ms）
    overlap: 120,         // 消える動きと出る動きを重ねる時間（ms）
    travel: 0,            // 場面ごと動く距離（画面の高さに対する%）。0 = 動かさない（その場で入れ替える）
    exitEase: 'sineIn',   // 出ていく動きの緩急。参考：Sine.easeIn（だんだん速く）
    enterEase: 'sineOut', // 入ってくる動きの緩急。参考：Sine.easeOut（だんだん遅く）
    wheelThreshold: 4,    // これより小さいホイール量は無視する（トラックパッドの小さな揺れ対策）
    swipeThreshold: 40,   // スマホで、これ以上（px）指を動かしたら場面を進める
    inertiaGuard: 220,    // 切り替えの後、ホイールが途切れるまで待つ時間（ms）。参考サイトにはない改良（慣性で2場面進むのを防ぐ）
  },

  // ---- 場面の中の部品（見出し・本文・画像の枠・飾り）----
  layers: {
    duration: 500,                        // 部品が動く時間（ms）。前は 1500
    ease: 'cubic-bezier(.28,.11,.32,1)',  // 部品の緩急。参考：cubic-bezier(.28,.11,.32,1)（最初に速く、長く減速）
    travel: 16,                           // 待機中・退場後に、部品が本来の位置からずれている量（px）。前は 250
    stagger: 60,                          // 部品ごとの時間差（ms）。前は 150
    maskTravel: 0,                        // 画像の枠の中で、中身だけがずれる量（px）。前は 250
    textTravel: 0,                        // 文字のずれ（%、文字自身の高さに対する）。前は 40
  },

  // ---- 背景（場面をまたいで残るレイヤー）----
  background: {
    parallax: 0.18,     // 場面が1つ進むごとに、背景の点が動く量（画面の高さに対する比）。0 = 動かない。場面より遅いほど奥に見える
    duration: 600,      // 背景が動く時間（ms）。前は 2400。場面の切り替え全体と同じくらいにすると一体感が出る
    ease: 'power2InOut',
    floatAmp: 10,       // 背景の点がふわふわ上下する幅（px）
    floatPeriod: 3600,  // ふわふわの周期（ms）。参考：3秒＋α の往復
  },

  // ---- 場面をまたいで残るキャラクター（ポム）と、後ろの形 ----
  character: {
    enterDuration: 1200,                        // 最初に下から出てくる時間（ms）。参考：1.2秒
    enterEase: 'cubic-bezier(.28,.11,.32,1)',
    morphDuration: 500,                         // 後ろの形と色が変わる時間（ms）。前は 1500
    morphEase: 'power3InOut',                   // 形の変わり方。参考は Power3.easeIn（最後に一気に変わる）。ここでは途中も見えるよう InOut を既定にした
    poseSwapAt: 0.45,                           // 形の変化のどこで、ポムのポーズを替えるか（0〜1）
    bob: 0,                                     // 場面の切り替え中に、ポムが上下に揺れる幅（px）。0 = 揺れない。前は 18
    scale: 1,                                   // ポムと形の大きさの倍率
  },

  // ---- オープニング（自動再生）----
  opening: {
    enabled: true,
    holdPomu: 900,       // ポムが手を振っている時間（ms）
    toPlate: 900,        // ポムが白いお皿に変わる時間（ms）。参考：1.5秒（長く感じるので短くした）
    shrink: 700,         // お皿が小さくなる時間（ms）。参考：1.5秒
    burstCount: 26,      // はじける点の数
    burstMin: 700,       // 点が飛ぶ時間の最短（ms）
    burstMax: 1600,      // 点が飛ぶ時間の最長（ms）。参考：Expo.easeOut で点ごとにばらつく
    titleDelay: 250,     // はじけてから、見出しが出るまで（ms）
    skippable: true,     // オープニング中に操作したら、すぐ最後まで飛ばす（参考サイトにはない改良）
  },

};

// ---- 緩急の関数（ライブラリを使わずに書く）----
(function () {
  // CSS の cubic-bezier と同じ計算
  function cubicBezier(x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
    const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
    const sx = (t) => ((ax * t + bx) * t + cx) * t;
    const sy = (t) => ((ay * t + by) * t + cy) * t;
    const dx = (t) => (3 * ax * t + 2 * bx) * t + cx;
    return function (x) {
      if (x <= 0) return 0;
      if (x >= 1) return 1;
      let t = x;
      for (let i = 0; i < 8; i++) {
        const err = sx(t) - x;
        if (Math.abs(err) < 1e-5) break;
        const d = dx(t);
        if (Math.abs(d) < 1e-6) break;
        t -= err / d;
      }
      // ニュートン法で収まらないときは二分法
      let lo = 0, hi = 1;
      for (let i = 0; i < 20 && Math.abs(sx(t) - x) > 1e-5; i++) {
        if (sx(t) < x) lo = t; else hi = t;
        t = (lo + hi) / 2;
      }
      return sy(t);
    };
  }
  const E = {
    linear: (t) => t,
    sineIn: (t) => 1 - Math.cos((t * Math.PI) / 2),
    sineOut: (t) => Math.sin((t * Math.PI) / 2),
    sineInOut: (t) => -(Math.cos(Math.PI * t) - 1) / 2,
    power2In: (t) => t * t,
    power2Out: (t) => 1 - (1 - t) * (1 - t),
    power2InOut: (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    power3In: (t) => t * t * t,
    power3Out: (t) => 1 - Math.pow(1 - t, 3),
    power3InOut: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
    expoOut: (t) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t)),
    circOut: (t) => Math.sqrt(1 - Math.pow(t - 1, 2)),
  };
  // 'cubic-bezier(a,b,c,d)' の文字列も関数にできるようにする
  function ease(name) {
    if (typeof name === 'function') return name;
    if (E[name]) return E[name];
    const m = /cubic-bezier\(([^)]+)\)/.exec(name || '');
    if (m) {
      const [a, b, c, d] = m[1].split(',').map(Number);
      return cubicBezier(a, b, c, d);
    }
    return E.linear;
  }
  window.EASE = ease;

  // requestAnimationFrame で値を動かす小さな関数（GSAP の to の代わり）
  window.tween = function ({ duration, ease: e = 'linear', delay = 0, onUpdate, onComplete }) {
    const f = ease(e);
    let raf = 0, start = null, stopped = false;
    if (duration <= 0 && delay <= 0) {
      onUpdate && onUpdate(1, 1);
      onComplete && onComplete();
      return { cancel() {} };
    }
    const step = (ts) => {
      if (stopped) return;
      if (start === null) start = ts + delay;
      if (ts < start) { raf = requestAnimationFrame(step); return; } // 待ち時間のあいだは何もしない
      const raw = duration <= 0 ? (ts >= start ? 1 : 0) : Math.min(1, Math.max(0, (ts - start) / duration));
      onUpdate && onUpdate(f(raw), raw);
      if (raw < 1) raf = requestAnimationFrame(step);
      else onComplete && onComplete();
    };
    raf = requestAnimationFrame(step);
    return { cancel() { stopped = true; cancelAnimationFrame(raf); } };
  };

  // 設定のうち、CSS で使う値を :root の変数に書く
  window.applySceneCss = function (cfg) {
    const s = document.documentElement.style;
    s.setProperty('--layer-dur', cfg.layers.duration + 'ms');
    s.setProperty('--layer-ease', cfg.layers.ease);
    s.setProperty('--layer-travel', cfg.layers.travel + 'px');
    s.setProperty('--layer-stagger', cfg.layers.stagger + 'ms');
    s.setProperty('--mask-travel', cfg.layers.maskTravel + 'px');
    s.setProperty('--text-travel', cfg.layers.textTravel + '%');
    s.setProperty('--chara-enter-dur', cfg.character.enterDuration + 'ms');
    s.setProperty('--chara-enter-ease', cfg.character.enterEase);
    s.setProperty('--chara-scale', cfg.character.scale);
    s.setProperty('--float-amp', cfg.background.floatAmp + 'px');
    s.setProperty('--float-period', cfg.background.floatPeriod + 'ms');
  };

  // 「動きを減らす」設定かどうか（?motion=on で、確かめるために無視できる）
  window.prefersReducedMotion = function () {
    const q = new URLSearchParams(location.search).get('motion');
    if (q === 'on') return false;
    if (q === 'reduce') return true;
    return matchMedia('(prefers-reduced-motion: reduce)').matches;
  };
})();

// ======== paging.js ========
// ページング型の場面切り替え（参考サイトの動きの再現）
// - ホイール・スワイプ・キーの「1回の操作」で、1場面だけ進む（量は関係ない）
// - 切り替え中は操作を受け付けない（ロック）。参考サイトは、切り替え中だけホイールの受け取りを外している
// - 今の場面が上へ出きってから（exitDuration）、次の場面が下から入る（enterDuration）。overlap で重ねられる
// - 場面の状態は data-state で表す：stanby（下で待つ）/ in（見えている）/ out（上へ出た）。中の部品の動きは CSS がこれを見て付ける
// - 逆向きは、そのまま逆再生のように動く（out → in で上から戻る。in → stanby で下へ帰る）
// 使い方：new ScenePager(document.querySelector('.pager'), SCENE_CONFIG, { onStart, onEnd })
(function () {
  function canScrollInside(el, dy, stop) {
    // 場面の中に、まだスクロールできる箱があるなら、そちらを優先する（長い文章やリストを読めるように）
    while (el && el !== stop && el !== document.body) {
      const s = getComputedStyle(el);
      if (/(auto|scroll)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 1) {
        if (dy > 0 && el.scrollTop + el.clientHeight < el.scrollHeight - 1) return true;
        if (dy < 0 && el.scrollTop > 0) return true;
      }
      el = el.parentElement;
    }
    return false;
  }

  class ScenePager {
    constructor(root, cfg, hooks = {}) {
      this.root = root;
      this.cfg = cfg;
      this.hooks = hooks;
      this.scenes = [...root.querySelectorAll(':scope > .scene')];
      this.index = 0;
      this.locked = false;
      this.reduced = window.prefersReducedMotion();
      this.stats = { accepted: 0, ignoredLocked: 0, ignoredInertia: 0, lastInput: '-' };
      this.lastWheelAt = 0;
      this.wheelAcc = 0;
      this.tweens = [];
      document.documentElement.classList.add('mode-paging');
      if (this.reduced) document.documentElement.classList.add('is-reduced');
      this.scenes.forEach((s, i) => this._place(s, i === 0 ? 'in' : 'stanby', i === 0 ? 0 : this.cfg.paging.travel));
      this._a11y();
      this._bind();
      this._dots();
    }

    // 場面の位置と状態をそのまま置く（アニメーションなし）
    _place(scene, state, y) {
      scene.dataset.state = state;
      scene.style.transform = `translate3d(0, ${y}%, 0)`;
      scene.style.opacity = state === 'in' ? '' : '0'; // 動かさない（travel: 0）ときも、ほかの場面が重なって見えないように
    }

    _a11y() {
      this.scenes.forEach((s, i) => {
        const on = i === this.index;
        s.toggleAttribute('inert', !on);
        s.setAttribute('aria-hidden', on ? 'false' : 'true');
      });
      if (!this.live) {
        this.live = document.createElement('p');
        this.live.className = 'visually-hidden';
        this.live.setAttribute('aria-live', 'polite');
        document.body.appendChild(this.live);
      }
      const t = this.scenes[this.index].dataset.title || '';
      this.live.textContent = `${this.index + 1} / ${this.scenes.length}　${t}`;
      if (this.dotEls) this.dotEls.forEach((d, i) => d.setAttribute('aria-current', i === this.index ? 'step' : 'false'));
      document.documentElement.dataset.scene = this.index;
      document.documentElement.classList.toggle('is-first', this.index === 0);
      document.documentElement.classList.toggle('is-last', this.index === this.scenes.length - 1);
    }

    _dots() {
      const nav = document.createElement('nav');
      nav.className = 'scene-dots';
      nav.setAttribute('aria-label', '場面');
      this.dotEls = this.scenes.map((s, i) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'scene-dot';
        b.innerHTML = `<span class="visually-hidden">${i + 1}. ${s.dataset.title || ''}</span>`;
        b.addEventListener('click', () => { this.stats.lastInput = 'ボタン'; this.go(i); });
        nav.appendChild(b);
        return b;
      });
      document.body.appendChild(nav);
      this._a11y();
    }

    _bind() {
      // ホイール：1回の操作（途切れのないホイールの連続）を1回と数える
      window.addEventListener('wheel', (e) => {
        if (this.hooks.beforeInput && this.hooks.beforeInput() === false) { e.preventDefault(); return; }
        const dy = e.deltaY;
        if (canScrollInside(e.target, dy, this.root)) return; // 中の箱をスクロールさせる
        e.preventDefault();
        const now = performance.now();
        const gap = now - this.lastWheelAt;
        this.lastWheelAt = now;
        if (this.locked) { this.stats.ignoredLocked++; this.wheelAcc = 0; return; }
        // ロックが解けた直後でも、前の操作の慣性が続いているなら無視する
        if (this.justUnlockedAt && gap < this.cfg.paging.inertiaGuard) { this.stats.ignoredInertia++; return; }
        this.justUnlockedAt = 0;
        if (gap > 300) this.wheelAcc = 0;
        this.wheelAcc += dy;
        if (Math.abs(this.wheelAcc) < this.cfg.paging.wheelThreshold) return;
        const dir = this.wheelAcc > 0 ? 1 : -1;
        this.wheelAcc = 0;
        this.stats.lastInput = 'ホイール';
        this.step(dir);
      }, { passive: false });

      // キー：↓・PageDown・スペースで次へ、↑・PageUp・Shift+スペースで前へ、Home・End で最初と最後
      window.addEventListener('keydown', (e) => {
        const tag = (e.target.tagName || '').toLowerCase();
        if (['input', 'textarea', 'select'].includes(tag) || e.target.isContentEditable) return;
        if (this.hooks.beforeInput && this.hooks.beforeInput() === false) return;
        let to = null;
        if (['ArrowDown', 'PageDown'].includes(e.key) || (e.key === ' ' && !e.shiftKey)) to = this.index + 1;
        else if (['ArrowUp', 'PageUp'].includes(e.key) || (e.key === ' ' && e.shiftKey)) to = this.index - 1;
        else if (e.key === 'Home') to = 0;
        else if (e.key === 'End') to = this.scenes.length - 1;
        if (to === null) return;
        if (canScrollInside(document.activeElement, to > this.index ? 1 : -1, this.root)) return;
        e.preventDefault();
        if (this.locked) { this.stats.ignoredLocked++; return; }
        this.stats.lastInput = 'キー';
        this.go(to);
      });

      // スワイプ：指を離したときに、動かした向きで1場面進む
      let y0 = null, t0 = 0, startTarget = null;
      this.root.addEventListener('touchstart', (e) => {
        if (e.touches.length !== 1) { y0 = null; return; }
        y0 = e.touches[0].clientY; t0 = performance.now(); startTarget = e.target;
      }, { passive: true });
      this.root.addEventListener('touchmove', (e) => {
        if (y0 === null) return;
        const dy = y0 - e.touches[0].clientY;
        if (!canScrollInside(startTarget, dy, this.root)) e.preventDefault(); // ページ全体が引っぱられるのを防ぐ
      }, { passive: false });
      this.root.addEventListener('touchend', (e) => {
        if (y0 === null) return;
        const dy = y0 - e.changedTouches[0].clientY;
        const fast = Math.abs(dy) > 20 && performance.now() - t0 < 250; // 短く速くはじいたときも進める
        const target = startTarget;
        y0 = null;
        if (Math.abs(dy) < this.cfg.paging.swipeThreshold && !fast) return;
        if (canScrollInside(target, dy, this.root)) return;
        if (this.hooks.beforeInput && this.hooks.beforeInput() === false) return;
        if (this.locked) { this.stats.ignoredLocked++; return; }
        this.stats.lastInput = 'スワイプ';
        this.step(dy > 0 ? 1 : -1);
      }, { passive: true });
    }

    step(dir) { this.go(this.index + dir); }

    go(to) {
      if (this.locked || to === this.index || to < 0 || to >= this.scenes.length) return;
      const p = this.cfg.paging;
      const from = this.index;
      const dir = to > from ? 1 : -1;
      const cur = this.scenes[from];
      const nxt = this.scenes[to];
      this.locked = true;
      this.stats.accepted++;
      document.documentElement.classList.add('is-moving');

      // 飛ばした場面は、先に行き先側へ置いておく
      this.scenes.forEach((s, i) => {
        if (i === from || i === to) return;
        if (i < to) this._place(s, 'out', -p.travel);
        else this._place(s, 'stanby', p.travel);
      });

      const exitDur = this.reduced ? 0 : p.exitDuration;
      const enterDur = this.reduced ? 0 : p.enterDuration;
      const enterDelay = Math.max(0, exitDur - (this.reduced ? 0 : p.overlap));
      const total = enterDelay + enterDur;
      this.hooks.onStart && this.hooks.onStart({ from, to, dir, total, exitDur, enterDelay, enterDur });

      // 今の場面：中の部品は、状態を変えた瞬間から CSS で動き出す（場面そのものより長く、少し遅れて動く）
      cur.dataset.state = dir > 0 ? 'out' : 'stanby';
      nxt.style.transform = `translate3d(0, ${dir * p.travel}%, 0)`;
      cur.style.willChange = nxt.style.willChange = 'transform';
      this.tweens.push(window.tween({
        duration: exitDur, ease: p.exitEase,
        onUpdate: (v) => { cur.style.transform = `translate3d(0, ${-dir * p.travel * v}%, 0)`; cur.style.opacity = 1 - v; },
      }));
      this.tweens.push(window.tween({
        duration: enterDur, ease: p.enterEase, delay: enterDelay,
        onUpdate: (v, raw) => {
          if (nxt.dataset.state !== 'in') nxt.dataset.state = 'in';
          nxt.style.transform = `translate3d(0, ${dir * p.travel * (1 - v)}%, 0)`;
          nxt.style.opacity = v;
        },
        onComplete: () => {
          cur.style.willChange = nxt.style.willChange = '';
          nxt.style.transform = 'translate3d(0, 0, 0)';
          nxt.style.opacity = '';
          cur.style.opacity = '0';
          this.index = to;
          this.locked = false;
          this.justUnlockedAt = performance.now();
          this.tweens = [];
          document.documentElement.classList.remove('is-moving');
          this._a11y();
          this.hooks.onEnd && this.hooks.onEnd({ from, to, dir });
        },
      }));
      // 切り替えの途中で、見えている場面のボタンが押せないように
      this.scenes.forEach((s) => s.setAttribute('inert', ''));
    }
  }
  window.ScenePager = ScenePager;
})();

// ======== character.js ========
// 場面をまたいで残るキャラクター（ポム）と、その後ろの形（ブロブ）
// 参考サイトでは、キャラクターの影絵が場面ごとに別の形と色へ変わる（MorphSVG）。
// ここではライブラリを使わず、同じ点の数で描いた閉じた曲線どうしを補間して、形と色を変える。
// ポムそのものは形を崩さず（キャラクターの識別要素を守るため）、ポーズ（data-state）を途中で入れ替える。
// 場面の <section> に書くもの：data-pose（ポムの状態）、data-blob（形の名前）、data-blob-color（色）、data-chara="hide"（出さない）
(function () {
  const N = 40; // 形の点の数（どの形も同じ数にする）

  // 形の定義：角度 θ（ラジアン、0 = 右、π/2 = 下）ごとの半径の倍率
  const SHAPES = {
    cloud: (t) => 1 + 0.07 * Math.sin(5 * t + 0.4) + 0.035 * Math.sin(9 * t + 1.1),       // ふわふわ（ポム）
    plate: (t) => 1 + 0.012 * Math.sin(16 * t),                                            // お皿
    ticket: (t) => superellipse(t, 0.82, 1.08, 5),                                         // 注文票（縦長の角丸の四角）
    table: (t) => superellipse(t, 1.28, 0.7, 2.4),                                         // 食卓（横長）
    pin: (t) => 0.92 + 0.42 * Math.pow(Math.max(0, Math.sin(t)), 6),                       // 地図のピン（下がとがる）
    star: (t) => 1 + 0.12 * Math.cos(5 * (t + Math.PI / 2)),                               // ほし（できあがり）
    circle: () => 1,
  };
  function superellipse(t, a, b, n) {
    const c = Math.abs(Math.cos(t)) / a, s = Math.abs(Math.sin(t)) / b;
    return Math.pow(Math.pow(c, n) + Math.pow(s, n), -1 / n) * 0.92;
  }
  function radii(name) {
    const f = SHAPES[name] || SHAPES.cloud;
    return Array.from({ length: N }, (_, i) => f((i / N) * Math.PI * 2));
  }
  // 点の列を、なめらかな閉じた曲線（Catmull-Rom を3次ベジェにしたもの）の d 属性にする
  function pathFrom(r, cx = 100, cy = 100, R = 82) {
    const p = r.map((v, i) => {
      const t = (i / N) * Math.PI * 2;
      return [cx + R * v * Math.cos(t), cy + R * v * Math.sin(t)];
    });
    let d = `M${p[0][0].toFixed(2)},${p[0][1].toFixed(2)}`;
    for (let i = 0; i < N; i++) {
      const p0 = p[(i - 1 + N) % N], p1 = p[i], p2 = p[(i + 1) % N], p3 = p[(i + 2) % N];
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
      const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += `C${c1[0].toFixed(2)},${c1[1].toFixed(2)} ${c2[0].toFixed(2)},${c2[1].toFixed(2)} ${p2[0].toFixed(2)},${p2[1].toFixed(2)}`;
    }
    return d + 'Z';
  }
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const mixColor = (a, b, t) => {
    const A = hex(a), B = hex(b);
    return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`;
  };
  const lerpArr = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);

  function pomuMarkup(state) {
    return `<span class="pomu" data-state="${state}" aria-hidden="true">${(window.POMU_SVG[state] || window.POMU_SVG.idle)}</span>`;
  }

  class SceneCharacter {
    constructor(cfg, scenes) {
      this.cfg = cfg;
      this.scenes = scenes;
      this.reduced = window.prefersReducedMotion();
      this.el = document.createElement('div');
      this.el.className = 'chara';
      this.el.setAttribute('aria-hidden', 'true');
      this.el.innerHTML = `
        <div class="chara__bob">
          <svg class="chara__blob" viewBox="0 0 200 200"><path /></svg>
          <div class="chara__pomu chara__pomu--a"></div>
          <div class="chara__pomu chara__pomu--b"></div>
        </div>`;
      document.body.appendChild(this.el);
      this.path = this.el.querySelector('path');
      this.bobEl = this.el.querySelector('.chara__bob');
      this.slots = [...this.el.querySelectorAll('.chara__pomu')];
      this.active = 0;
      this.pose = null;
      this.defs = scenes.map((s) => ({
        r: radii(s.dataset.blob || 'cloud'),
        color: s.dataset.blobColor || '#FBE9DC',
        pose: s.dataset.pose || 'idle',
        hide: s.dataset.chara === 'hide', // その場で薄く消える
        out: s.dataset.chara === 'out',   // 画面の下へ帰る（参考サイトの最初の場面と同じ）
      }));
      this.curR = this.defs[0].r.slice();
      this.curColor = this.defs[0].color;
      this._draw(this.curR, this.curColor);
      this.setPose(this.defs[0].pose, true);
    }

    _draw(r, color) {
      this.path.setAttribute('d', pathFrom(r));
      this.path.setAttribute('fill', color);
    }

    // 最初に下から出てくる（参考：.morphing が translateY(100vh) から 0 へ 1.2秒）
    enter(instant) {
      if (instant || this.reduced) { this.el.classList.add('is-in', 'no-trans'); return; }
      requestAnimationFrame(() => this.el.classList.add('is-in'));
    }
    leave() { this.el.classList.remove('is-in'); }
    // 最初の場面に合わせて出す
    start() { if (!this.defs[0].out) this.enter(); }

    setPose(state, instant) {
      if (state === this.pose) return;
      this.pose = state;
      const next = this.slots[1 - this.active];
      const prev = this.slots[this.active];
      next.innerHTML = pomuMarkup(state);
      this.active = 1 - this.active;
      if (instant || this.reduced) {
        next.style.opacity = 1; prev.style.opacity = 0; prev.innerHTML = '';
        return;
      }
      // 新しいポーズは、少しつぶれてから戻る（キャラクター仕様の「軽い弾力」）
      next.animate([{ opacity: 0, transform: 'scale(.92, 1.06)' }, { opacity: 1, transform: 'scale(1,1)' }],
        { duration: 420, easing: 'cubic-bezier(.34,1.56,.64,1)', fill: 'forwards' });
      prev.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, easing: 'ease-out', fill: 'forwards' })
        .onfinish = () => { if (this.slots[this.active] !== prev) prev.innerHTML = ''; };
    }

    // ページング型：場面 to へ、時間で変える
    morphTo(to, { total = 2400, dir = 1 } = {}) {
      const c = this.cfg.character;
      const d = this.defs[to];
      this.el.classList.toggle('is-hidden', d.hide);
      if (d.out) this.leave(); else this.enter();
      if (this.morphTween) this.morphTween.cancel();
      if (this.bobTween) this.bobTween.cancel();
      const fromR = this.curR.slice(), fromC = this.curColor;
      let swapped = false;
      if (this.reduced) {
        this.curR = d.r.slice(); this.curColor = d.color; this._draw(this.curR, this.curColor); this.setPose(d.pose, true);
        return;
      }
      this.morphTween = window.tween({
        duration: c.morphDuration, ease: c.morphEase,
        onUpdate: (v, raw) => {
          this.curR = lerpArr(fromR, d.r, v);
          this.curColor = mixColor(toHex(fromC), d.color, v);
          this._draw(this.curR, this.curColor);
          if (!swapped && raw >= c.poseSwapAt) { swapped = true; this.setPose(d.pose); }
        },
        onComplete: () => { this.curColor = d.color; if (!swapped) this.setPose(d.pose); },
      });
      // 場面の切り替えのあいだ、出ていく場面に少し引っぱられて、戻ってくる
      if (c.bob) {
        this.bobTween = window.tween({
          duration: total, ease: 'linear',
          onUpdate: (v) => { this.bobEl.style.transform = `translate3d(0, ${-dir * c.bob * Math.sin(Math.PI * v)}px, 0)`; },
        });
      }
    }
  }
  function toHex(c) {
    if (c[0] === '#') return c;
    const m = c.match(/\d+/g).map(Number);
    return '#' + m.slice(0, 3).map((v) => v.toString(16).padStart(2, '0')).join('');
  }
  SceneCharacter.radii = radii;
  SceneCharacter.pathFrom = pathFrom;
  window.SceneCharacter = SceneCharacter;
})();

// ======== background.js ========
// 背景のレイヤー：場面をまたいで残る点（参考サイトでは PIXI の canvas で描いた点と線）
// ここでは HTML の要素で描く（点が数十個なら canvas でなくても軽い）。
// - 点はそれぞれ奥行き（depth）を持ち、場面が進むと depth に比例して上へずれる（パララックス）
// - 点はいつも、ゆっくり上下にふわふわする（CSS のアニメーション。スクロールとは関係なく自動で動く）
(function () {
  const COLORS = ['#EDB18C', '#8CA58B', '#E7B3A0', '#F5D7A1', '#CF7959', '#BFD3BE'];

  // 同じ見た目を毎回出すための、決まった並びの乱数
  function rand(seed) {
    let s = seed >>> 0;
    return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  }

  class SceneBackground {
    constructor(cfg, count = 22, seed = 7) {
      this.cfg = cfg;
      this.reduced = window.prefersReducedMotion();
      this.el = document.createElement('div');
      this.el.className = 'bg-layer';
      this.el.setAttribute('aria-hidden', 'true');
      const r = rand(seed);
      this.dots = [];
      for (let i = 0; i < count; i++) {
        const d = document.createElement('span');
        const depth = 0.4 + r() * 1.6;                 // 0.4（奥）〜 2.0（手前）
        const size = Math.round(6 + depth * 10 + r() * 8);
        d.className = 'bg-dot';
        d.style.cssText = `left:${(r() * 96).toFixed(1)}%;top:${(r() * 300).toFixed(1)}vh;width:${size}px;height:${size}px;` +
          `background:${COLORS[i % COLORS.length]};opacity:${(0.25 + depth * 0.15).toFixed(2)};` +
          `animation-delay:${(-r() * 4).toFixed(2)}s;animation-duration:calc(var(--float-period) * ${(0.8 + r() * 0.6).toFixed(2)})`;
        d.dataset.depth = depth.toFixed(2);
        this.el.appendChild(d);
        this.dots.push({ el: d, depth });
      }
      document.body.prepend(this.el);
      this.pos = 0;
      this._apply(0);
    }

    _apply(pos) {
      // pos：場面の番号（小数でよい）。点ごとに depth を掛けてずらす
      const vh = window.innerHeight;
      for (const d of this.dots) {
        d.el.style.transform = `translate3d(0, ${(-pos * this.cfg.background.parallax * vh * d.depth).toFixed(1)}px, 0)`;
      }
    }

    // ページング型：時間で動かす
    moveTo(index, duration) {
      const b = this.cfg.background;
      if (this.tw) this.tw.cancel();
      const from = this.pos;
      if (this.reduced) { this.pos = index; this._apply(index); return; }
      this.tw = window.tween({
        duration: duration ?? b.duration, ease: b.ease,
        onUpdate: (v) => { this.pos = from + (index - from) * v; this._apply(this.pos); },
      });
    }

  }
  window.SceneBackground = SceneBackground;
})();

// ======== opening.js ========
// オープニング（自動再生）
// 参考サイト：キャラクターの影絵 → 円に変わる（1.5秒）→ 小さくなる（1.5秒）→ たくさんの点にはじける（点ごとに速さが違う Expo.easeOut）
//            → 点はそのまま、ゆっくり上下にただよう → 見出しが奥から手前へ、時間差で出てくる
// ここでは：手を振るポム → 白いお皿に変わる → 小さくなる → 料理の色の点にはじける → 見出し
// 操作したら、すぐ最後の状態にする（opening.skippable）。「動きを減らす」設定では再生しない
(function () {
  function rand(seed) {
    let s = seed >>> 0;
    return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
  }
  const COLORS = ['#EDB18C', '#8CA58B', '#E7B3A0', '#CF7959', '#F5D7A1', '#245243', '#BFD3BE'];

  window.playOpening = function (cfg, { stage, onDone }) {
    const o = cfg.opening;
    const html = document.documentElement;
    const finish = () => {
      if (done) return;
      done = true;
      anims.forEach((a) => { try { a.finish(); } catch (e) { /* 終わっているもの */ } });
      timers.forEach(clearTimeout);
      wrap.remove();
      html.classList.add('is-opened');
      html.classList.remove('is-opening-play');
      window.removeEventListener('wheel', skip, { capture: true });
      window.removeEventListener('keydown', skip, { capture: true });
      window.removeEventListener('touchstart', skip, { capture: true });
      onDone && onDone();
    };
    let done = false;
    const anims = [], timers = [];
    if (!o.enabled || window.prefersReducedMotion()) {
      html.classList.add('is-opened');
      onDone && onDone();
      return { skip() {} };
    }
    html.classList.add('is-opening-play');

    // 舞台：真ん中にポムと、お皿の円
    const wrap = document.createElement('div');
    wrap.className = 'opening';
    wrap.setAttribute('aria-hidden', 'true');
    wrap.innerHTML = `<div class="opening__plate"></div><div class="opening__pomu"><span class="pomu" data-state="greeting">${window.POMU_SVG.greeting}</span></div>`;
    (stage || document.body).appendChild(wrap);
    const plate = wrap.querySelector('.opening__plate');
    const pomu = wrap.querySelector('.opening__pomu');

    const skip = (e) => {
      if (!o.skippable) { e.preventDefault(); e.stopPropagation(); return; }
      e.preventDefault(); e.stopPropagation();
      finish();
    };
    window.addEventListener('wheel', skip, { capture: true, passive: false });
    window.addEventListener('keydown', skip, { capture: true });
    window.addEventListener('touchstart', skip, { capture: true, passive: false });

    const at = (ms, fn) => timers.push(setTimeout(fn, ms));
    let t = o.holdPomu;
    // 1) ポムがお皿に変わる：ポムは縮みながら薄くなり、後ろのお皿の円が大きくなる
    at(t, () => {
      anims.push(pomu.animate([{ transform: 'scale(1)', opacity: 1 }, { transform: 'scale(.55)', opacity: 0 }],
        { duration: o.toPlate, easing: 'cubic-bezier(.55,0,.75,.2)', fill: 'forwards' }));
      anims.push(plate.animate([{ transform: 'scale(.4)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }],
        { duration: o.toPlate, easing: 'cubic-bezier(.28,.11,.32,1)', fill: 'forwards' }));
    });
    t += o.toPlate;
    // 2) お皿が小さくなる（だんだん速く）
    at(t, () => {
      anims.push(plate.animate([{ transform: 'scale(1)' }, { transform: 'scale(.02)' }],
        { duration: o.shrink, easing: 'cubic-bezier(.55,0,.75,.2)', fill: 'forwards' }));
    });
    t += o.shrink;
    // 3) はじける：点ごとに行き先・速さ・回転がばらばら。着いたら背景の点と同じく、ふわふわする
    at(t, () => {
      const r = rand(11);
      const W = window.innerWidth, H = window.innerHeight;
      for (let i = 0; i < o.burstCount; i++) {
        const d = document.createElement('span');
        const size = 6 + Math.round(r() * 22);
        d.className = 'opening__dot';
        d.style.cssText = `width:${size}px;height:${size}px;background:${COLORS[i % COLORS.length]}`;
        wrap.appendChild(d);
        const x = (r() - 0.5) * W * 0.92, y = (r() - 0.5) * H * 0.85;
        const dur = o.burstMin + r() * (o.burstMax - o.burstMin);
        anims.push(d.animate([
          { transform: 'translate(-50%,-50%) translate(0,0) scale(.2)', opacity: 1 },
          { transform: `translate(-50%,-50%) translate(${x}px,${y}px) scale(1)`, opacity: 0.9 },
        ], { duration: dur, easing: 'cubic-bezier(.16,1,.3,1)', fill: 'forwards' }));
      }
    });
    // 4) 見出し：オープニングの終わりで .is-opened を付けると、CSS が奥から手前へ時間差で出す
    at(t + o.titleDelay, () => html.classList.add('is-opened'));
    at(t + o.titleDelay + o.burstMax, () => {
      // 点は、背景の点に役を渡して消える
      anims.push(wrap.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 600, fill: 'forwards' }));
    });
    at(t + o.titleDelay + o.burstMax + 600, finish);
    return { skip: finish };
  };
})();

// ======== boot（アプリ用） ========
// ---- アプリのトップで動かす（プロトタイプの boot.js を、アプリ用に小さくしたもの）----
// - ページング型（強）だけを使う。スクロール連動型と調整パネルは入れていない
// - 「動きを減らす」設定のとき（と、このファイルが読めないとき）は、場面をふつうに縦に並べる。最後にフォームがある
// - ポムの絵は、top.html の <template data-pomu="状態"> から読む（_pomu.html の SVG をそのまま使う）
(function () {
  function start() {
    const root = document.querySelector('.pager');
    if (!root) return;
    const html = document.documentElement;
    const cfg = window.SCENE_CONFIG;
    const scenes = [...root.querySelectorAll(':scope > .scene')];

    // ポムのポーズの SVG（character.js と opening.js が使う）
    window.POMU_SVG = {};
    document.querySelectorAll('template[data-pomu]').forEach((t) => {
      const svg = t.content.querySelector('svg');
      if (svg) window.POMU_SVG[t.dataset.pomu] = svg.outerHTML;
    });
    window.POMU_SVG.idle = window.POMU_SVG.idle || window.POMU_SVG.greeting;

    // 場面の中の見出しと説明は、motion.js の「ふわっと出る」の対象から外す（場面の動きと二重にならないように）
    root.querySelectorAll('h1, .lead').forEach((el) => { el.dataset.revealed = ''; });

    const mode = window.prefersReducedMotion() ? 'off' : 'paging';
    html.dataset.mode = mode;
    html.classList.add('is-booting');
    requestAnimationFrame(() => requestAnimationFrame(() => html.classList.remove('is-booting')));
    window.applySceneCss(cfg);

    if (mode === 'off') {
      // 動かさない版：ポムは場面ごとに、止まった絵として置く
      html.classList.add('mode-off', 'is-opened');
      scenes.forEach((s) => {
        if (s.dataset.chara === 'hide') return;
        const pose = s.dataset.pose || 'idle';
        const d = document.createElement('div');
        d.className = 'scene__pomu';
        d.innerHTML = `<span class="pomu" data-state="${pose}" aria-hidden="true">${window.POMU_SVG[pose] || ''}</span>`;
        const stage = s.querySelector('.scene__stage');
        stage.insertBefore(d, stage.firstChild);
      });
      return;
    }

    const state = { opening: false };
    const bg = new window.SceneBackground(cfg);
    const chara = new window.SceneCharacter(cfg, scenes);
    chara.el.classList.add('vt-pomu'); // 次の画面へ移るとき、ポムと後ろの形が画面をまたいで残る（vt.css）

    const hint = document.createElement('div');
    hint.className = 'scroller';
    hint.setAttribute('aria-hidden', 'true');
    hint.textContent = 'スクロール';
    document.body.appendChild(hint);

    const pager = new window.ScenePager(root, cfg, {
      beforeInput: () => !state.opening,
      onStart: (e) => {
        chara.morphTo(e.to, { total: e.enterDelay + e.enterDur, dir: e.dir });
        bg.moveTo(e.to, e.enterDelay + e.enterDur);
      },
      onEnd: (e) => {
        // フォームの場面に着いたら、入力欄へ移る（キーボードとスクリーンリーダーの人が迷わないように）。
        // スマホでは、キーボードが急に開かないように、ここでは移さない
        if (e.to === scenes.length - 1 && matchMedia('(hover: hover)').matches) {
          const input = scenes[e.to].querySelector('input');
          if (input) input.focus({ preventScroll: true });
        }
      },
    });

    // 「グループを作る」（#create へのリンク）：フォームの場面へ移る
    document.querySelectorAll('a[href="#create"]').forEach((a) => a.addEventListener('click', (e) => {
      e.preventDefault();
      pager.go(scenes.length - 1);
    }));

    // 「使い方を見る」（#how へのリンク）：1枚目の説明へ移る
    document.querySelectorAll('a[href="#how"]').forEach((a) => a.addEventListener('click', (e) => {
      e.preventDefault();
      pager.go(1);
    }));

    const afterOpening = () => {
      state.opening = false;
      chara.start();
      // URL が …/#create のときは、フォームの場面から始める
      if (location.hash === '#create') pager.go(scenes.length - 1);
    };
    // オープニングは、そのタブで1回だけ見せる（作り直しなどで戻ってきたときは飛ばす）
    let seen = false;
    try { seen = sessionStorage.getItem('gochimaru-opening') === '1'; sessionStorage.setItem('gochimaru-opening', '1'); } catch (err) { /* 使えないときは毎回見せる */ }
    if (seen || location.hash === '#create') cfg.opening.enabled = false;
    state.opening = true;
    window.playOpening(cfg, { onDone: afterOpening });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
