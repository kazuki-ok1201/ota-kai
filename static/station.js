// （12/13 A 大森。B の画面の調整）回答フォームで読む
// 最寄り駅の候補を、入力欄のすぐ下に出す
// - ひらがな・カタカナ・漢字のどれでも、打った途中から候補が出る（読みは data/station_readings.csv → datalist の data-kana）
//   ブラウザの datalist は漢字に変換するまで候補が出ず、スマホによって出る場所も違うので、自分で出す
// - 候補をタップすると決まる。キーボードでは ↑↓ で選び、Enter で決める。Esc で閉じる
// - 「市ヶ谷」「麹町」のような書き方の違いと、読みをそのまま打った「しんじゅく」は、欄を離れたときに駅名へ直す
// - 一覧にない駅を送れないチェックは、今までどおり form.js（と app.py）がする
// - JavaScript がないときは、ブラウザの datalist の候補が出る
(function () {
  const MAX = 6; // 出す候補の数

  // 比べるための形：ひらがなに、ヶ・ヵ → ケ・カ、麹 → 麴、空白と最後の「駅」をとる
  const toHira = (s) => s.replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60));
  const norm = (s) => toHira(s.replace(/[\s　]/g, '').replace(/駅$/, '').replace(/ヶ/g, 'ケ').replace(/ヵ/g, 'カ').replace(/麹/g, '麴'));

  function setup(input) {
    const list = input.list;
    if (!list) return;
    const stations = [...list.options].map((o) => ({ name: o.value, kana: o.dataset.kana || '', key: norm(o.value) }));
    // ブラウザの候補は出さない（list は空にする。form.js は読み込みのときに一覧を写してあり、送るときは input[list] を探す）
    input.setAttribute('list', '');

    const box = document.createElement('ul');
    box.className = 'station-suggest';
    box.id = 'station-suggest';
    box.setAttribute('role', 'listbox');
    box.hidden = true;
    input.insertAdjacentElement('afterend', box);
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-controls', box.id);
    input.setAttribute('aria-expanded', 'false');

    let items = [], active = -1;

    function find(q) {
      const k = norm(q);
      if (!k) return [];
      const first = [], second = [];
      for (const s of stations) {
        if (s.key.startsWith(k) || s.kana.startsWith(k)) first.push(s);
        else if (s.key.includes(k) || (k.length >= 2 && s.kana.includes(k))) second.push(s);
      }
      // 前から合うものを先に。その中では読みの短い順（「しん」なら新宿が、新宿御苑前より先）
      const len = (s) => (s.kana || s.key).length;
      first.sort((a, b) => len(a) - len(b));
      return first.concat(second).slice(0, MAX);
    }

    function show(found) {
      items = found;
      active = -1;
      box.innerHTML = '';
      found.forEach((s, i) => {
        const li = document.createElement('li');
        li.id = 'station-opt-' + i;
        li.setAttribute('role', 'option');
        li.innerHTML = `<span class="station-suggest__name"></span><span class="station-suggest__kana"></span>`;
        li.firstChild.textContent = s.name;
        li.lastChild.textContent = s.kana;
        // pointerdown：欄からフォーカスが外れる前に決める（タップで候補が消えないように）
        li.addEventListener('pointerdown', (e) => { e.preventDefault(); pick(i); });
        box.appendChild(li);
      });
      const open = found.length > 0 && !(found.length === 1 && found[0].name === input.value);
      box.hidden = !open;
      input.setAttribute('aria-expanded', String(open));
      input.removeAttribute('aria-activedescendant');
    }
    function hide() { box.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }

    function pick(i) {
      const s = items[i];
      if (!s) return;
      input.value = s.name;
      input.dispatchEvent(new Event('input', { bubbles: true })); // form.js のチェックをやり直す（エラーを消す）
      input.dispatchEvent(new Event('change', { bubbles: true }));
      hide();
    }
    function move(d) {
      if (box.hidden || !items.length) return;
      active = (active + d + items.length) % items.length;
      [...box.children].forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
      input.setAttribute('aria-activedescendant', 'station-opt-' + active);
    }

    input.addEventListener('input', () => show(find(input.value)));
    input.addEventListener('focus', () => { if (input.value) show(find(input.value)); });
    input.addEventListener('keydown', (e) => {
      if (e.isComposing) return; // 変換中の Enter・矢印は、日本語入力に任せる
      if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
      else if (e.key === 'Enter' && !box.hidden && active >= 0) { e.preventDefault(); pick(active); }
      else if (e.key === 'Escape') hide();
    });
    // 欄を離れたとき：書き方の違い・読みのままの入力が、1つの駅にだけ当たるなら、その駅名に直す
    input.addEventListener('blur', () => {
      hide();
      const k = norm(input.value);
      if (!k) return;
      const same = stations.filter((s) => s.key === k || s.kana === k);
      if (same.length === 1 && same[0].name !== input.value) {
        input.value = same[0].name;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        hide();
      }
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('input#station').forEach(setup);
  });
})();
