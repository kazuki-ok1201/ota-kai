// 幹事画面・完了画面で、まわりの状況が変わったら画面に反映する（担当：A 大森）
// - 5秒ごとに app.py の /g/<グループID>/status を見に行く
// - 回答済みの人数・登録した人数が変わったら、ページを読み込み直す
// - 幹事が締め切ったら、結果画面へ移る
// 使い方：画面のどこかに <div data-live-status="{{ status_url }}" data-live-result="{{ result_url }}" hidden></div> を置く
// ngrok 無料版の確認ページに止められないように、ngrok-skip-browser-warning を付けて見に行く

document.addEventListener("DOMContentLoaded", () => {
  const box = document.querySelector("[data-live-status]");
  if (!box) return;

  let last = null;      // 前に見たときの「回答済み/登録」
  let leaving = false;  // ボタンを押して別の画面へ移る途中なら、読み込み直さない
  document.addEventListener("submit", () => { leaving = true; });

  async function check() {
    if (leaving) return;
    try {
      const res = await fetch(box.dataset.liveStatus, {
        headers: { "ngrok-skip-browser-warning": "1" },
        cache: "no-store",
      });
      if (!res.ok) return;
      const s = await res.json();
      if (s.closed) {
        location.href = box.dataset.liveResult;
        return;
      }
      const now = s.answered + "/" + s.total;
      if (last !== null && now !== last) location.reload();
      last = now;
    } catch (e) {
      // 通信できなかったときは、次の5秒後にまた試す
    }
  }

  check();
  setInterval(check, 5000);
});
