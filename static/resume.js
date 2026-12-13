// （担当：B 小出）デザインラボの試作 07-prototypes/interactions/2026-12-13_claude_full-flow の kit/resume.js
// 続きから答える（担当：B 小出）。回答フォームの注文票の下。Issue #37
// - 同じ名前のエラー（data-resume-focus="button"）：欄まで移り、名前を入れた状態で「続きから答える」へ
// - 名前が見つからなかったとき（data-resume-focus="input"）：欄まで移り、名前を直せるように名前の欄へ
// - あいさつの「前に回答を始めた人はこちら」（greeting.js）から：window.GochiResume.call()
// JavaScript がないときは何もしない（欄は注文票の下に、そのまま見える）
(function () {
  const box = document.getElementById('resume');
  if (!box) return;
  const input = box.querySelector('#resume-name'), button = box.querySelector('button');
  const reduce = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  function call(to) {
    box.classList.remove('is-called');
    void box.offsetWidth; // 光らせる動きを、もう一度始められるように
    box.classList.add('is-called');
    box.scrollIntoView({ block: 'center', behavior: reduce() ? 'auto' : 'smooth' });
    const target = to === 'input' ? input : to === 'button' && input.value.trim() ? button : input;
    target.focus({ preventScroll: true });
    if (target === input && input.value) input.select();
  }
  window.GochiResume = { call };
  if (box.hasAttribute('data-resume-focus')) requestAnimationFrame(() => call(box.dataset.resumeFocus));
})();
