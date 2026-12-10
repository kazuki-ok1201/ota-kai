// ページ移動の演出の調整（担当：B 小出）
// 同じURLへの移動（チャットで1回送るたび、入力エラーで同じ画面に戻るとき）は、
// 画面全体が動くとうるさいので、style.css の「ページ移動の演出」を取り消す。
// pageswap は、移動の直前に元のページで起きる（対応していないブラウザでは何も起きない）
window.addEventListener("pageswap", (e) => {
  if (!e.viewTransition) return;
  const entry = e.activation && e.activation.entry;
  if (!entry || !entry.url) return;
  if (new URL(entry.url).pathname === location.pathname) {
    e.viewTransition.skipTransition();
  }
});

// スクロールで「ふわっと出る」動き（担当：B 小出）
// - 見出し・カード・注意書きなどが、画面に入ったときに下から浮き上がるように現れる
// - チャットは、最後の吹き出し（新しい返事）だけを動かす
// - 入力欄を含むものは動かさない（入力待ちが分かりにくくならないように）
// 隠す・出すの見た目は style.css の「ふわっと出る動き」にある。対象のセレクタは両方でそろえる
(() => {
  // base.html の「3秒たっても動かなければ全部出す」予備の処理を止める
  clearTimeout(window.__revealFallback);

  const SELECTOR = [
    "main h1", "main .lead", "main .card", ".genre > h2", ".votes",
    ".note", ".credit", ".chat-log .bubble-row:last-child",
  ].join(", ");
  const DURATION = 1.2; // 秒（style.css の transition とそろえる）
  const STAGGER = 0.08; // 同時に現れる要素を、上から順にずらす秒数

  const targets = Array.from(document.querySelectorAll(SELECTOR))
    .filter((el) => !el.querySelector("input, select, textarea"));

  // 出し終わったら、動きの対象から外す（以後はボタンのホバーなど、元の動きに戻る）
  const finish = (el) => {
    el.dataset.revealed = "";
    el.classList.remove("is-visible");
    el.style.removeProperty("--reveal-delay");
  };

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduceMotion || !("IntersectionObserver" in window)) {
    targets.forEach(finish);
    return;
  }

  const observer = new IntersectionObserver((entries) => {
    entries
      .filter((e) => e.isIntersecting)
      .forEach((e, i) => {
        const el = e.target;
        const delay = i * STAGGER;
        el.style.setProperty("--reveal-delay", `${delay}s`);
        el.classList.add("is-visible");
        observer.unobserve(el);
        setTimeout(() => finish(el), (DURATION + delay) * 1000 + 50);
      });
  });
  targets.forEach((el) => observer.observe(el));
})();
