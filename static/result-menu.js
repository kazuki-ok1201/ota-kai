// （担当：B 小出）結果画面で読む。デザインラボの試作 2026-12-13_claude_full-flow の kit/result-menu.js（2026-12-15 に写した）
// 結果画面（確定デザイン「お品書き型 A」2026-12-13）の操作。見本 result-menu-A.html の render・お品書きの窓を、
// サーバーが描いた本物の値（ジャンルごとの店・皿の写真）に合わせて書き直したもの
(() => {
  const page = document.querySelector('.rs-page');
  if (!page) return;

  // 写真が読み込めないときは、共通の皿にする（ほかの店の写真は使わない）
  function blank(img) {
    const s = document.createElement('span');
    s.className = img.className + ' rs-blank';
    s.setAttribute('aria-hidden', 'true');
    img.replaceWith(s);
  }
  const watchPhotos = (root) => root.querySelectorAll('img[data-photo]').forEach((img) => {
    if (img.complete && img.naturalWidth === 0 && img.getAttribute('src')) blank(img);
    else img.addEventListener('error', () => blank(img), { once: true });
  });
  watchPhotos(page);

  const pick = page.querySelector('.rs-pick');
  if (!pick) return; // 候補がない・締め切り前
  const genres = [...pick.querySelectorAll('.rs-genre')];
  const lists = [...page.querySelectorAll('.rs-shops')];
  let large = false; // 表示の方法（ジャンルを変えても保つ）

  // ジャンルを選ぶ：選んだ皿だけを大きく、下の見出しと候補を入れかえる
  function choose(i) {
    pick.dataset.index = i;
    genres.forEach((b, j) => b.setAttribute('aria-pressed', String(i === j)));
    lists.forEach((a, j) => { if (i === j) a.removeAttribute('data-hidden'); else a.setAttribute('data-hidden', ''); });
  }
  genres.forEach((b, i) => b.addEventListener('click', () => choose(i)));

  // 写真を大きく ⇄ 一覧に戻す（すべてのジャンルで同じ表示にする）
  function view() {
    lists.forEach((a) => {
      a.querySelector('.rs-stores').classList.toggle('is-large', large);
      const v = a.querySelector('.rs-view');
      v.textContent = large ? '一覧に戻す' : '写真を大きく';
      v.setAttribute('aria-pressed', String(large));
    });
  }
  lists.forEach((a) => a.querySelector('.rs-view').addEventListener('click', (e) => {
    large = !large;
    view();
    e.currentTarget.focus({ preventScroll: true });
  }));

  // 店の行を押す → 「本日のお品書き」を手前に開く。「一覧に戻る」か Esc でとじ、押した行へフォーカスを戻す
  const dialog = document.getElementById('rs-detail');
  const detail = dialog.querySelector('.rs-detail');
  let opener = null;
  let scrollY = 0;
  page.addEventListener('click', (e) => {
    const row = e.target.closest('.rs-row');
    if (!row) return;
    const tpl = document.getElementById(row.dataset.detail);
    if (!tpl) return;
    opener = row;
    scrollY = window.scrollY;
    detail.replaceChildren(tpl.content.cloneNode(true));
    watchPhotos(detail);
    dialog.showModal();
    dialog.scrollTop = 0;
  });
  dialog.querySelector('.rs-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    if (opener) opener.focus({ preventScroll: true });
    if (Math.abs(window.scrollY - scrollY) > 1) window.scrollTo(0, scrollY); // スクロールの位置も、開く前のまま
    opener = null;
  });
})();
