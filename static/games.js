"use strict";
(() => {
  const dialog = document.querySelector("#arcade-game");
  if (!dialog) return;
  const board = dialog.querySelector("#game-board");
  const message = dialog.querySelector("#game-message");
  const next = dialog.querySelector("#game-next");
  const reset = dialog.querySelector("#game-reset");
  const dishes = [
    ["Jalebi","jalebi"], ["Aloo Samosa","samosa"], ["Matka Kulfi","matka-kulfi"],
    ["Cafe Latte","cafe-latte"], ["Bhatti Paneer Tikka","bhatti-paneer"],
    ["Jeera Rice","jeera-rice"], ["Mango Mojito","mango-mojito"],
    ["Chocolate Shake","chocolate-shake"], ["Chana Masala","chana-masala"]
  ];
  const panel = document.querySelector("#standings");
  const filter = panel.querySelector("#rank-game");
  const summary = dialog.querySelector("#round-summary");
  const rewardLink = dialog.querySelector("#round-rewards");
  rewardLink.onclick = e => {
    e.preventDefault();
    dialog.close();
    document.querySelector("#rewards").scrollIntoView({block:"start"});
  };
  function displayWallet(wallet) {
    if (!wallet.wins) return;
    document.querySelectorAll("[data-wallet]").forEach(el => el.textContent = wallet.balance);
    document.querySelector("[data-game-earned]").textContent = Object.values(wallet.wins).reduce((a,b) => a+b,0);
    const progress = document.querySelector("#rewards progress");
    progress.value = Math.min(wallet.balance,progress.max);
    for (const form of document.querySelectorAll(".reward-choice")) {
      const button = form.querySelector('button[type="submit"]');
      if (!button) continue;
      const cost = Number(form.dataset.cost);
      button.disabled = wallet.balance < cost;
      button.textContent = button.disabled ? "Need " + (cost-wallet.balance) + " more pts" : "Redeem · " + cost + " pts";
    }
  }
  const sync = panel.querySelector("#rank-sync");
  const rules = {
    all: "Best score in each game combined · 600 points possible.",
    pairs: "100 points for six moves. Each extra move costs 4 points, down to 10.",
    photo: "20 points per correctly identified dish.",
    words: "20 points per solved word. Skipped words earn zero.",
    duel: "Beat the kitchen for 100 points. A draw or a completed two-player game earns 50. A solo loss earns zero.",
    echo: "Clear all eight rounds for 100 points. Partial scores are rounded to the nearest point.",
    quiz: "20 points per correct answer. Each answer updates the standings."
  };
  let standings = JSON.parse(panel.dataset.initial);
  let serial = 0, current, seed, state, moves;
  function begin(key) {
    current = key;
    moves = [];
    seed = state = crypto.getRandomValues(new Uint32Array(1))[0];
    summary.hidden = true;
  }
  function draw(limit) {
    state = (Math.imul(1664525,state) + 1013904223) >>> 0;
    return Math.floor(state * limit / 4294967296);
  }
  function score(values, key) {
    if (!values) return;
    return key === "all" ? Object.values(values).reduce((a,b) => a+b,0) : values[key];
  }
  function rankings(key) {
    let last, rank;
    return Object.entries(standings.tables)
      .map(([table,values]) => ({table:Number(table),points:score(values,key)}))
      .filter(r => r.points !== undefined)
      .sort((a,b) => b.points-a.points || a.table-b.table)
      .map((r,i) => {
        if (r.points !== last) rank = i+1;
        last = r.points;
        return {...r,rank};
      });
  }
  function renderRanks() {
    displayWallet(standings);
    const key = filter.value;
    const rows = rankings(key);
    const mine = rows.find(r => r.table === standings.table);
    const list = panel.querySelector("#rank-list");
    const format = n => n === undefined ? "—" : n + " / " + (key === "all" ? 600 : 100);
    panel.querySelector("#rank-me").textContent = format(score(standings.personal,key));
    panel.querySelector("#rank-team").textContent = format(mine?.points);
    panel.querySelector("#rank-place").textContent = mine ? "#" + mine.rank : "—";
    panel.querySelector("#rank-rule").textContent = rules[key];
    list.replaceChildren();
    if (!rows.length) node("li",list,"No scores yet. Be the first to play!");
    for (const row of rows) {
      const you = row.table === standings.table;
      const item = node("li",list,"",you ? "mine" : "");
      node("span",item,"#" + row.rank);
      node("span",item,"Table " + String(row.table).padStart(2,"0") + (you ? " · You" : ""));
      node("strong",item,row.points + " pts");
    }
    for (const link of document.querySelectorAll("[data-game]")) {
      const personal = standings.personal[link.dataset.game];
      const won = standings.wins?.[link.dataset.game];
      link.querySelector(".tile-play").textContent = personal == null ? "Play ↗" :
        "Best " + personal + (won ? " · +" + won + " earned ✓" : " · Play ↗");
    }
  }
  let expired = false;
  async function updateRanks(round) {
    if (expired) return;
    const id = ++serial;
    let url = panel.dataset.url;
    const options = {cache:"no-store"};
    if (round) {
      options.method = "POST";
      options.body = new URLSearchParams({csrf:panel.dataset.csrf,seating:panel.dataset.seating,
        game:round.game, seed:round.seed, moves:JSON.stringify(round.moves)});
    } else url += "?seating=" + encodeURIComponent(panel.dataset.seating);
    const label = summary.querySelector("span");
    const control = summary.querySelector("button");
    const visibleRound = () => round && round.moves === moves;
    try {
      const response = await fetch(url,options);
      if (response.status === 409) {
        expired = true;
        standings = {tables:{},personal:{},table:standings.table};
        renderRanks();
        sync.textContent = "This visit ended. Reload Extras for the new table session.";
        if (visibleRound()) label.textContent = "Visit ended. Score not saved.";
        return;
      }
      if (!response.ok) throw Error();
      const result = await response.json();
      if (expired) return;
      if (id === serial) {
        standings = result;
        renderRanks();
        sync.textContent = "Live · Active tables only";
      }
      if (visibleRound()) {
        const rank = rankings(round.game).find(r => r.table === standings.table);
        label.textContent = result.points + " pts · Your best " + result.personal[round.game] +
          (rank ? " · Table #" + rank.rank : "");
        const reward = result.bonus ? "+" + result.bonus + " reward points!" :
          result.wins[round.game] ? "Reward already earned this visit." :
          round.game === "duel" ? "Beat the kitchen to win points." :
          "Reach " + panel.dataset.threshold + " to win points.";
        label.textContent += " · " + reward + " Balance: " + result.balance + " pts";
        rewardLink.hidden = false;
        control.textContent = "View leaderboard";
        control.onclick = () => { dialog.close(); showRanks(round.game); };
        control.hidden = false;
      }
    } catch {
      if (id === serial) sync.textContent = "Standings unavailable. Reconnecting…";
      if (visibleRound()) {
        label.textContent = "Score not confirmed.";
        control.textContent = "Retry saving";
        control.hidden = false;
        control.onclick = () => { control.hidden = true; updateRanks(round); };
      }
    }
  }
  function showRanks(key) {
    filter.value = key;
    renderRanks();
    panel.scrollIntoView({block:"start"});
    updateRanks();
  }
  document.addEventListener("click",e => {
    const link = e.target.closest("[data-ranks]");
    if (link) { e.preventDefault(); showRanks(link.dataset.ranks); }
  });
  filter.onchange = () => { renderRanks(); updateRanks(); };
  sync.textContent = "Live · Active tables only";
  renderRanks();
  setInterval(() => { if (!document.hidden && !dialog.open) updateRanks(); },12000);
  let start;
  const timers = new Set();
  function later(fn, ms) {
    const timer = setTimeout(() => { timers.delete(timer); fn(); }, ms);
    timers.add(timer);
  }
  function stop() {
    timers.forEach(clearTimeout);
    timers.clear();
  }
  function shuffle(values) {
    const a = [...values];
    for (let i = a.length-1; i > 0; i--) {
      const j = draw(i+1);
      [a[i],a[j]] = [a[j],a[i]];
    }
    return a;
  }
  function node(tag, parent, text = "", cls = "") {
    const el = document.createElement(tag);
    el.textContent = text;
    el.className = cls;
    parent.append(el);
    return el;
  }
  function button(text, fn, parent = board) {
    const b = node("button", parent, text);
    b.type = "button";
    b.onclick = fn;
    return b;
  }
  function photo(parent, dish, reveal = true) {
    const img = node("img",parent);
    img.alt = reveal ? dish[0] : "Mystery dish";
    img.src = "/static/dishes/" + dish[1] + ".webp";
  }
  function stage(cls, text) {
    stop();
    board.replaceChildren();
    board.className = cls;
    message.textContent = text;
    next.hidden = true;
    reset.hidden = false;
  }
  function action(text, fn) {
    next.textContent = text;
    next.onclick = fn;
    next.hidden = false;
  }
  function finish(text) {
    stop();
    message.textContent = text;
    board.querySelectorAll("button").forEach(b => b.disabled = true);
    reset.hidden = true;
    rewardLink.hidden = true;
    summary.hidden = false;
    summary.querySelector("span").textContent = expired ? "Visit ended. Score not saved." : "Saving score…";
    summary.querySelector("button").hidden = true;
    updateRanks({game:current, seed, moves});
    action("Play again", () => start());
  }

  function pairs() {
    stage("pairs","Find all six matching dishes. Turn over two cards at a time.");
    let first, locked = false, turns = 0, found = 0;
    const deck = shuffle(dishes).slice(0,6);
    shuffle([...deck,...deck]).forEach((dish,i) => {
      function hide() {
        card.disabled = false;
        card.textContent = "✦";
        card.setAttribute("aria-label","Card " + (i+1));
      }
      const card = button("", () => {
        if (locked) return;
        moves.push(i);
        card.disabled = true;
        card.removeAttribute("aria-label");
        card.replaceChildren();
        photo(card,dish);
        if (!first) { first = {card,dish,hide}; return; }
        turns++;
        if (dish === first.dish) {
          first.card.classList.add("found");
          card.classList.add("found");
          first = null;
          if (++found === 6) return finish("All six pairs in " + turns + " moves!");
        } else {
          locked = true;
          later(() => { first.hide(); hide(); first = null; locked = false; }, 950);
        }
        message.textContent = found + " / 6 pairs · " + turns + (turns === 1 ? " move" : " moves");
      });
      hide();
    });
  }

  function duel() {
    stage("","Beat the kitchen for 100 pts. Draw or finish a two-player game for 50 pts.");
    reset.hidden = true;
    button("Play against the kitchen", () => play(true));
    button("Two players · Pass the phone", () => play(false));
    function play(solo) {
      begin("duel");
      moves.push(Number(solo));
      stage("duel",solo ? "You’re X. Choose a square." : "X goes first. Pass the phone after each turn.");
      const lines = [[0,1,2],[3,4,5],[6,7,8],[0,3,6],[1,4,7],[2,5,8],[0,4,8],[2,4,6]];
      const cells = Array(9).fill("");
      let turn = "X";
      const tiles = cells.map((_,i) => {
        const b = button("", () => { if (!solo || turn === "X") move(i); });
        b.setAttribute("aria-label","Square " + (i+1));
        return b;
      });
      function move(i) {
        if (cells[i]) return;
        moves.push(i);
        tiles[i].textContent = cells[i] = turn;
        tiles[i].removeAttribute("aria-label");
        tiles[i].disabled = true;
        const line = lines.find(row => row.every(n => cells[n] === turn));
        if (line) {
          line.forEach(n => tiles[n].classList.add("right"));
          return finish(solo ? (turn === "X" ? "You win!" : "The kitchen wins!") : turn + " wins!");
        }
        if (cells.every(Boolean)) return finish("It’s a draw!");
        turn = turn === "X" ? "O" : "X";
        message.textContent = turn + " to play";
        if (solo && turn === "O") {
          message.textContent = "Kitchen’s turn…";
          later(() => {
            const target = mark => lines.find(row => row.filter(n => cells[n] === mark).length === 2 && row.some(n => !cells[n]))?.find(n => !cells[n]);
            move(target("O") ?? target("X") ?? [4,...shuffle([0,2,6,8]),1,3,5,7].find(n => !cells[n]));
          },420);
        }
      }
      action("Change mode",duel);
      reset.onclick = () => play(solo);
    }
  }

  function guess() {
    const clues = shuffle(dishes).slice(0,5);
    let score = 0;
    function round(i) {
      const dish = clues[i];
      stage("","Photo " + (i+1) + " / 5 · Which dish is this?");
      const image = node("div",board,"","dish-clue");
      photo(image,dish,false);
      const choices = node("div",board,"","choices");
      const others = shuffle(dishes.filter(d => d !== dish)).slice(0,3);
      shuffle([dish,...others]).forEach(d => {
        const option = button(d[0], () => {
          moves.push(dishes.indexOf(d));
          image.classList.add("reveal");
          Array.from(choices.children).forEach(b => {
            b.disabled = true;
            if (b.textContent === dish[0]) b.className = "right";
          });
          if (d === dish) score++;
          else option.className = "wrong";
          const result = (d === dish ? "Correct! " : "It’s " + dish[0] + ". ") + score + " / " + (i+1) + " correct";
          if (i === 4) return finish(result);
          message.textContent = result;
          action("Next photo", () => round(i+1));
        },choices);
      });
    }
    round(0);
  }

  function echo() {
    stage("echo","Watch the numbers light up, then tap them in order.");
    const pattern = [];
    let ready = false, index = 0;
    const pads = ["#843c51","#24675c","#544889","#a54f20"].map((color,i) => {
      const pad = button(String(i+1), () => {
        if (!ready) return;
        moves.push(i);
        if (pattern[index] !== i) {
          ready = false;
          return finish("Sequence: " + pattern.map(n => n+1).join(" · ") + ". You cleared " + (pattern.length-1) + " rounds.");
        }
        flash(i,140);
        if (++index === pattern.length) {
          ready = false;
          if (pattern.length === 8) { pad.classList.remove("lit"); return finish("Perfect! All eight rounds cleared."); }
          message.textContent = "Correct! Watch the next sequence.";
          later(show,750);
        }
      });
      pad.style.setProperty("--pad",color);
      return pad;
    });
    function flash(i,time) {
      pads[i].classList.add("lit");
      later(() => pads[i].classList.remove("lit"),time);
    }
    function show() {
      next.hidden = true;
      index = 0;
      pattern.push(draw(4));
      message.textContent = "Round " + pattern.length + " / 8 · Watch…";
      pattern.forEach((n,i) => later(() => flash(n,430),300+i*700));
      later(() => { ready = true; message.textContent = "Your turn · Repeat the sequence"; },300+pattern.length*700);
    }
    action("Start",show);
  }

  function words() {
    const puzzles = shuffle([["PANEER","Fresh cheese"],["SAMOSA","A triangular snack"],["JALEBI","Syrupy spirals"],["BIRYANI","Layered rice"],["KULFI","A frozen dessert"],["LASSI","A yogurt drink"],["NAAN","A tandoor bread"],["MASALA","A blend of spices"]]).slice(0,5);
    let score = 0;
    function round(i) {
      const [word,hint] = puzzles[i];
      const prompt = "Word " + (i+1) + " / 5 · " + hint;
      stage("",prompt);
      const line = node("div",board,"","word-line");
      const letters = node("div",board,"","letters");
      const used = [];
      function draw() {
        const value = used.map(b => b.textContent).join("");
        line.textContent = value.padEnd(word.length,"_");
        undo.disabled = !used.length;
        message.textContent = prompt;
        if (value === word) complete(true);
        else if (used.length === word.length) message.textContent = "Try again. Undo a letter or skip this word.";
      }
      function complete(correct) {
        moves.push(correct ? word : "");
        if (correct) score++;
        line.textContent = word;
        board.querySelectorAll("button").forEach(b => b.disabled = true);
        const result = (correct ? "Correct!" : "Skipped.") + " " + score + " / " + (i+1) + " solved";
        if (i === 4) return finish(result);
        message.textContent = result;
        action("Next word", () => round(i+1));
      }
      const mixed = shuffle(word);
      if (mixed.join("") === word) mixed.reverse();
      mixed.forEach(ch => {
        const key = button(ch, () => { key.disabled = true; used.push(key); draw(); },letters);
      });
      const undo = button("Undo letter", () => { used.pop().disabled = false; draw(); });
      action("Skip", () => complete(false));
      draw();
    }
    round(0);
  }

  const games = {pairs,duel,photo:guess,echo,words};
  document.querySelectorAll("[data-game]").forEach(link => {
    const game = games[link.dataset.game];
    if (!game) return;
    link.onclick = event => {
      event.preventDefault();
      dialog.querySelector("h2").textContent = link.querySelector("strong").textContent;
      start = () => { reset.onclick = start; begin(link.dataset.game); game(); dialog.scrollTop = 0; };
      start();
      dialog.showModal();
    };
  });
  dialog.querySelector("#game-close").onclick = () => dialog.close();
  dialog.addEventListener("close",stop);
  window.addEventListener("pagehide", () => { if (dialog.open) dialog.close(); });
})();
