// （担当：B 小出）回答フォーム：幹事のトークンを、アドレスバーから消す（2026-12-19。デザインラボ PROPOSALS.md の P-14）
// 会を作ると、app.py は幹事を回答フォーム（/g/<会>?admin=<トークン>）へ移す。幹事がアドレスバーの URL をそのまま
// みんなに送ると、受け取った人も幹事として登録され、締め切れてしまう。そこで、トークンはこのタブ（sessionStorage）に控えて、
// アドレスからは消す。注文票の送り先には ?admin= を付けておくので、送れば今までどおり幹事として登録される。
// - 再読み込みしたとき：アドレスにトークンがなくても、控えがあれば送り先に付ける（greeting.js も控えを見て、幹事のあいさつにする）
// - 入力エラーで戻ってきたとき：POST の URL にトークンが付いて戻るので、もう一度控えて消す（この画面では greeting.js は読まない）
// - 控えられないとき（sessionStorage が使えない）：アドレスに残したまま。送り先も今の URL のまま（今までと同じ）
// - /resume から戻ってきた画面：送り先（action）がもう決まっているので、変えない
(function () {
  const form = document.getElementById('order-form');
  if (!form) return;
  const KEY = 'middish-admin:' + location.pathname.split('/')[2];
  const url = new URL(location.href);
  const fromUrl = url.searchParams.get('admin') || '';
  let token = '';
  try {
    if (fromUrl) {
      sessionStorage.setItem(KEY, fromUrl);
      url.searchParams.delete('admin');
      history.replaceState(history.state, '', url.pathname + url.search + url.hash);
    }
    token = sessionStorage.getItem(KEY) || '';
  } catch (e) { return; /* 控えられないときは、アドレスに残したまま */ }
  if (token && !form.hasAttribute('action')) form.setAttribute('action', location.pathname + '?admin=' + encodeURIComponent(token));
})();
