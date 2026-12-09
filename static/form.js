// フォームの共通処理（担当：B 小出）
// - 入力欄のエラーを、欄のすぐ下に出す
// - 駅名を、Dの駅一覧（datalist）にあるものだけにする
// - チャットで空のまま送信しない
// - 送信ボタンの2度押しを防ぐ
// - 回答フォームの「あいさつ → 注文票」の切り替え
// - 幹事画面の締め切り後に「献立を考えています」を出す
// ※ 画面側のチェックは外せるので、本当のチェックは app.py（A）でも行う

// 「新宿駅」「 新宿 」→「新宿」
function normalizeStation(value) {
  return value.replace(/[\s　]/g, "").replace(/駅$/, "");
}

document.addEventListener("DOMContentLoaded", () => {
  // 0. 回答フォーム：「注文票を書く」を押したら、あいさつを閉じてフォームを出す（style.css の .order-steps）
  document.querySelectorAll("[data-order-steps]").forEach((steps) => {
    const open = steps.querySelector("[data-open-order]");
    if (!open) return;
    open.addEventListener("click", (e) => {
      e.preventDefault();
      steps.classList.add("is-open");
      window.scrollTo(0, 0);
      const first = steps.querySelector("form input:not([type=hidden])");
      if (first) first.focus();
    });
  });

  // 1. data-error-msg を持つ入力欄：エラーの文言を、data-error-id の要素（欄のすぐ下）に出す
  document.querySelectorAll("input[data-error-msg]").forEach((input) => {
    const error = document.getElementById(input.dataset.errorId);
    const options = input.list
      ? new Set(Array.from(input.list.options).map((o) => o.value))
      : null;

    const check = () => {
      input.setCustomValidity("");
      // 駅名：一覧にない駅は受け付けない
      if (options) {
        const v = normalizeStation(input.value);
        if (v !== "" && !options.has(v)) {
          input.setCustomValidity(input.dataset.errorMsg);
        }
      }
    };

    input.addEventListener("input", () => {
      check();
      if (error) error.hidden = true;
    });
    input.addEventListener("change", () => {
      if (options) input.value = normalizeStation(input.value);
      check();
    });
    input.addEventListener("invalid", () => {
      if (!input.validity.customError) input.setCustomValidity(input.dataset.errorMsg);
      if (error) {
        error.textContent = input.dataset.errorMsg;
        error.hidden = false;
      }
    });
    check();
  });

  // 2. すべてのフォーム：送信時の処理
  document.querySelectorAll("form").forEach((form) => {
    // どのボタンで送信したかを覚える（古いブラウザ向け。Enterキーでも既定のボタンのクリックとして記録される）
    form.addEventListener("click", (e) => {
      const button = e.target.closest("button");
      if (button) form._lastButton = button;
    });

    form.addEventListener("submit", (e) => {
      // 2度押し：1回目の送信のあとは送らない
      if (form.dataset.submitted) {
        e.preventDefault();
        return;
      }

      // チャット：選択肢のボタンでなく、文章も空なら送らない
      const text = form.querySelector("[data-chat-text]");
      if (text) {
        const submitter = e.submitter || form._lastButton;
        const pressedChoice = submitter && submitter.name === "button";
        if (!pressedChoice && text.value.trim() === "") {
          e.preventDefault();
          const hint = document.getElementById(text.dataset.errorId);
          if (hint) hint.hidden = false;
          text.focus();
          return;
        }
      }

      // 駅名を「新宿」の形にそろえてから送る
      form.querySelectorAll("input[list]").forEach((i) => {
        i.value = normalizeStation(i.value);
      });

      form.dataset.submitted = "1";

      // 締め切り：結果が出るまでの待ち時間に「献立を考えています」を出す
      if (form.hasAttribute("data-cooking")) {
        const overlay = document.querySelector("[data-cooking-overlay]");
        if (overlay) overlay.hidden = false;
      }
      // 送信の中身が決まったあとでボタンを押せなくする（先に押せなくすると、押したボタンの値が送られない）
      setTimeout(() => {
        form.querySelectorAll("button").forEach((b) => { b.disabled = true; });
      }, 0);
    });
  });
});

// 「戻る」で画面に戻ったとき、押せなくしたボタンを元に戻す
window.addEventListener("pageshow", (e) => {
  if (!e.persisted) return;
  document.querySelectorAll("[data-cooking-overlay]").forEach((o) => { o.hidden = true; });
  document.querySelectorAll("form").forEach((form) => {
    delete form.dataset.submitted;
    form.querySelectorAll("button").forEach((b) => {
      b.disabled = b.hasAttribute("data-keep-disabled");
    });
  });
});
