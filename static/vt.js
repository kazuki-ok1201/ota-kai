// （担当：B 小出）全画面で読む
// ボタンで場面が切り替わる（vt.css と組で使う）
// - 次の画面に入ったとき、画面に見えている見出し・カードなどに .vt-layer を付けて、画面より遅れて追いつかせる
//   （motion.js の「ふわっと出る」とは二重にしない。見えているものは場面の動き、下にあるものは今までどおりスクロールで出る）
// - ブラウザの「戻る」では、逆向きに動かす
// - 同じページの中で場面を替えるときは、window.vtMarkLayers を呼ぶ（order.js）
// 動きの時間は vt.css の変数（--vt-exit など）で決まる。「動きを減らす」設定のときは何もしない
(function () {
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 中の部品として動かすもの：main の子。画面の大半を占める入れ物は、その子を動かす（中身が順に追いつくように）
  function layersIn(root) {
    const out = [];
    const vh = innerHeight;
    const walk = (el, depth) => {
      for (const c of el.children) {
        if (c.hidden || c.matches('script, template, style, [data-cooking-overlay]')) continue;
        const r = c.getBoundingClientRect();
        if (r.height === 0 || r.top >= vh) continue; // 見えていないもの（下にあるもの）は、スクロールで出る動きに任せる
        if (depth < 3 && r.height > vh * 0.6 && c.children.length > 1) walk(c, depth + 1);
        else out.push(c);
      }
    };
    walk(root, 0);
    return out;
  }

  function markLayers(back) {
    const main = document.querySelector('main');
    if (!main) return;
    document.documentElement.classList.toggle('vt-back', !!back);
    layersIn(main).forEach((el, i) => {
      el.style.setProperty('--vt-i', i);
      el.classList.add('vt-layer');
      // motion.js の「ふわっと出る」の対象なら、出し終わった扱いにする（場面の動きと二重にならないように）
      el.dataset.revealed = '';
      el.querySelectorAll('*').forEach((k) => { k.dataset.revealed = ''; });
      el.addEventListener('animationend', function end(e) {
        if (e.target !== el) return;
        el.classList.remove('vt-layer');
        el.style.removeProperty('--vt-i');
        el.removeEventListener('animationend', end);
      });
    });
  }

  // ---- ページをまたぐとき（新しいページ側）----
  window.addEventListener('pagereveal', (e) => {
    if (!e.viewTransition) return;
    if (reduced()) { e.viewTransition.skipTransition(); return; }
    let back = false;
    const act = window.navigation && navigation.activation;
    if (act && act.navigationType === 'traverse' && act.from && act.entry) back = act.from.index > act.entry.index;
    if (back) e.viewTransition.types.add('back');
    // calm（回答フォーム → チャット）：部品を遅れて追いつかせない（その場に置いたまま入れ替える）
    if (document.documentElement.dataset.vt !== 'calm') markLayers(back);
  });

  // 同じページの中で場面を替えるとき（回答フォームの「注文票を書く」など）に使えるように
  window.vtMarkLayers = markLayers;
})();
