// （担当：B 小出）回答フォームとチャットで読む
// ポムの言葉を、ストーリーのように1行ずつ出す（あいさつ・チャットで使う）
// - [data-story] の中の黒板の帯（.tele > span）と .story-next を、上から順に出す
// - ページの切り替えが終わってから始める。1行ごとに、帯が出て、文字が1字ずつ出る
// - data-story-hold：ぜんぶ出るまで、中の [data-story-wait] を隠す（あいさつの「注文票を書く」）
// - data-story-speed="fast"：短い間で出す（チャット。答えるのを待たせない）
// - 画面をタップするか、キーを押すと、残りをすぐ全部出す（待たせない）
// - 読み上げは、文をひとまとまりで読む（1字ずつの部分は読ませない）
// - 「動きを減らす」設定・JavaScript なしでは、はじめから全部出ている
// <head> で読む（defer なし）：ページの切り替えの始まり（pagereveal）を取りこぼさないため
(function () {
  const SPEED = {
    normal: { char: 55, pause: 380, band: 260 }, // 1字の間・行と行の間・帯が出てから文字が出はじめるまで（ms）
    fast: { char: 28, pause: 160, band: 140 },
  };
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduced()) return;

  let revealed = null; // ページの切り替えが終わったら解決する
  const revealDone = new Promise((resolve) => { revealed = resolve; });
  if ('onpagereveal' in window) {
    window.addEventListener('pagereveal', (e) => {
      if (e.viewTransition) e.viewTransition.finished.then(revealed, revealed); else revealed();
    }, { once: true });
    setTimeout(revealed, 4000); // 念のため
  } else {
    document.addEventListener('DOMContentLoaded', revealed);
  }

  const esc = (t) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function tell(box) {
    // 回答フォームで注文票が開いているとき（入力エラーで戻ってきたとき）は出さない
    const steps = box.closest('[data-order-steps]');
    if (steps && steps.classList.contains('is-open')) return;
    const sp = SPEED[box.dataset.storySpeed] || SPEED.normal;
    const lines = [...box.querySelectorAll('.tele > span, .story-next')];
    if (!lines.length) return;
    lines.forEach((el) => {
      const text = el.textContent;
      el.innerHTML = `<span class="visually-hidden">${esc(text)}</span><span aria-hidden="true">${[...text].map((c) => `<span class="story-ch">${esc(c)}</span>`).join('')}</span>`;
      el.classList.add('story-line');
    });
    box.classList.add('is-telling');
    const scope = box.closest('[data-order-steps]') || document; // チャットは画面のどこをタップしてもよい

    let timer = null, done = false, i = 0;
    const finish = () => {
      if (done) return;
      done = true; clearTimeout(timer);
      lines.forEach((l) => { l.classList.add('is-shown'); l.querySelectorAll('.story-ch').forEach((c) => c.classList.add('on')); });
      box.classList.remove('is-telling');
      box.classList.add('is-told');
      scope.removeEventListener('click', onSkip, true);
      document.removeEventListener('keydown', onSkip, true);
    };
    const next = () => {
      if (i >= lines.length) { timer = setTimeout(finish, 120); return; }
      const line = lines[i++];
      line.classList.add('is-shown');
      const chars = [...line.querySelectorAll('.story-ch')];
      let k = 0;
      const step = () => {
        if (k < chars.length) { chars[k++].classList.add('on'); timer = setTimeout(step, sp.char); } else timer = setTimeout(next, sp.pause);
      };
      timer = setTimeout(step, line.closest('.tele') ? sp.band : 120);
    };
    // タップ・キーで、残りを全部出す（ボタンを押したときは、そのまま進む）
    function onSkip(e) {
      if (done) return;
      if (e.type === 'keydown' && ['Shift', 'Control', 'Alt', 'Meta'].includes(e.key)) return;
      finish();
    }
    scope.addEventListener('click', onSkip, true);
    document.addEventListener('keydown', onSkip, true);
    box.storyFinish = finish; // 言葉を差し替える前に、残りを全部出す（notebook.js の say）
    revealDone.then(() => { if (!done) timer = setTimeout(next, 200); });
  }

  function setup() { document.querySelectorAll('[data-story]').forEach(tell); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', setup); else setup();
})();
