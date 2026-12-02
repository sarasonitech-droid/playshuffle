/* PlayShuffle — All 10 Interactive Multiplayer Mini-Game Renderers */

window.GameRenderers = (function () {
  const CHESS_GLYPHS = {
    K: "♔", Q: "♕", R: "♖", B: "♗", N: "♘", P: "♙",
    k: "♚", q: "♛", r: "♜", b: "♝", n: "♞", p: "♟",
  };

  // Persistent ephemeral UI state per active match
  let uiState = {
    matchId: null,
    chessSelected: null,
    chessPromoPending: null,
    bsShips: [],
    bsHoriz: true,
    bsSizes: [
      { name: "Carrier", size: 4 },
      { name: "Battleship", size: 3 },
      { name: "Cruiser", size: 3 },
      { name: "Submarine", size: 2 },
      { name: "Destroyer", size: 2 },
    ],
    wordleBuffer: "",
    drawColor: "#14b8a6",
    drawSize: 5,
    drawStrokesDrawn: 0,
    drawIsDrawing: false,
    drawCurrentPts: [],
    typingBound: false,
    typingInput: "",
    g24Expr: "",
    g24UsedIndices: [],
    g24Round: 0,
    vibeChoices: {},
    vibeTruths: ["", "", ""],
    vibeLieIdx: 0,
  };

  function resetForMatch(matchId) {
    if (uiState.matchId !== matchId) {
      uiState = {
        ...uiState,
        matchId,
        chessSelected: null,
        chessPromoPending: null,
        bsShips: [],
        bsHoriz: true,
        wordleBuffer: "",
        drawStrokesDrawn: 0,
        drawIsDrawing: false,
        drawCurrentPts: [],
        typingBound: false,
        typingInput: "",
        g24Expr: "",
        g24UsedIndices: [],
        g24Round: 0,
        vibeChoices: {},
        vibeTruths: ["", "", ""],
        vibeLieIdx: 0,
      };
    }
  }

  function fmtClock(sec) {
    const s = Math.max(0, Math.floor(sec));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}:${rem < 10 ? "0" : ""}${rem}`;
  }

  /* ---------------- 1. CHESS BLITZ ---------------- */
  function renderChess(root, match, myId, sendAction) {
    const v = match.view;
    const myTurn = v.turn === v.my_color && match.status === "active";
    const flip = v.my_color === "b";
    const rows = flip ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];
    const cols = flip ? [7, 6, 5, 4, 3, 2, 1, 0] : [0, 1, 2, 3, 4, 5, 6, 7];

    const sel = uiState.chessSelected;
    const legalTargets = sel ? (v.legal_moves[`${sel[0]},${sel[1]}`] || []) : [];

    let boardHtml = `<div class="chess-board">`;
    for (const r of rows) {
      for (const c of cols) {
        const piece = v.board[r][c];
        const isLight = (r + c) % 2 === 0;
        const isSel = sel && sel[0] === r && sel[1] === c;
        const isLast = v.last_move && ((v.last_move[0][0] === r && v.last_move[0][1] === c) || (v.last_move[1][0] === r && v.last_move[1][1] === c));
        const isLegal = legalTargets.some(([tr, tc]) => tr === r && tc === c);
        const isCheckKing = v.in_check && ((v.turn === "w" && piece === "K") || (v.turn === "b" && piece === "k"));
        const cls = [
          "chess-sq",
          isLight ? "light" : "dark",
          isSel ? "selected" : "",
          isLast ? "last-move" : "",
          isCheckKing ? "in-check" : "",
          isLegal ? "legal-target" : "",
        ].filter(Boolean).join(" ");
        const pCls = piece ? (piece === piece.toUpperCase() ? "chess-piece-w" : "chess-piece-b") : "";
        boardHtml += `<div class="${cls}" data-r="${r}" data-c="${c}">
          ${piece ? `<span class="${pCls}">${CHESS_GLYPHS[piece]}</span>` : ""}
        </div>`;
      }
    }
    boardHtml += `</div>`;

    const oppColor = v.my_color === "w" ? "b" : "w";
    root.innerHTML = `
      <div class="chess-layout">
        <div>${boardHtml}</div>
        <div style="display:flex;flex-direction:column;gap:14px;">
          <div class="clock-box ${v.turn === oppColor ? "active-clock" : ""}">
            <span><i class="fa-regular fa-clock"></i> Opponent (${oppColor === "w" ? "White" : "Black"})</span>
            <span>${fmtClock(v.clocks[oppColor])}</span>
          </div>
          <div class="glass-card" style="padding:16px;">
            <div style="font-weight:800;font-size:1.05rem;margin-bottom:6px;">
              ${myTurn ? `<span style="color:var(--neon-teal)">● Your Move (${v.my_color === "w" ? "White" : "Black"})</span>` : `<span class="muted">● Waiting for opponent...</span>`}
            </div>
            ${v.in_check ? `<div class="neon-chip chip-pink">CHECK! Protect your King</div>` : ""}
            ${uiState.chessPromoPending ? `
              <div style="margin-top:12px;">
                <div class="muted" style="font-size:0.85rem;margin-bottom:6px;">Promote pawn to:</div>
                <div style="display:flex;gap:8px;">
                  ${["q", "r", "b", "n"].map((pt) => `<button class="btn btn-sm btn-teal promo-btn" data-p="${pt}">${pt.toUpperCase()}</button>`).join("")}
                </div>
              </div>` : ""}
          </div>
          <div class="clock-box ${v.turn === v.my_color ? "active-clock" : ""}">
            <span><i class="fa-regular fa-clock"></i> You (${v.my_color === "w" ? "White" : "Black"})</span>
            <span>${fmtClock(v.clocks[v.my_color])}</span>
          </div>
          <div>
            <div class="muted" style="font-size:0.82rem;margin-bottom:6px;">Move Log</div>
            <div class="move-log">${v.moves.length ? v.moves.map((m, i) => `<span class="neon-chip chip-purple">${i + 1}. ${esc(m)}</span>`).join("") : `<span class="muted">Game started — White to move</span>`}</div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".chess-sq").forEach((sq) => {
      sq.addEventListener("click", () => {
        if (!myTurn) return;
        const r = Number(sq.dataset.r);
        const c = Number(sq.dataset.c);
        const piece = v.board[r][c];
        const isMine = piece && ((v.my_color === "w" && piece === piece.toUpperCase()) || (v.my_color === "b" && piece === piece.toLowerCase()));

        if (sel && legalTargets.some(([tr, tc]) => tr === r && tc === c)) {
          const movingPiece = v.board[sel[0]][sel[1]];
          const isPromo = movingPiece.toLowerCase() === "p" && (r === 0 || r === 7);
          if (isPromo) {
            uiState.chessPromoPending = { fr: sel[0], fc: sel[1], tr: r, tc: c };
            renderChess(root, match, myId, sendAction);
            return;
          }
          const fr = sel[0], fc = sel[1];
          uiState.chessSelected = null;
          sendAction({ action: "move", fr, fc, tr: r, tc: c });
          return;
        }
        if (isMine) {
          uiState.chessSelected = [r, c];
        } else {
          uiState.chessSelected = null;
        }
        renderChess(root, match, myId, sendAction);
      });
    });

    root.querySelectorAll(".promo-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = uiState.chessPromoPending;
        if (!p) return;
        uiState.chessPromoPending = null;
        uiState.chessSelected = null;
        sendAction({ action: "move", ...p, promotion: btn.dataset.p });
      });
    });
  }

  /* ---------------- 2. BATTLESHIP ---------------- */
  function renderBattleship(root, match, myId, sendAction) {
    const v = match.view;
    if (v.phase === "setup") {
      if (v.my_ready) {
        root.innerHTML = `<div style="text-align:center;padding:30px;">
          <h3>Fleet Locked &amp; Ready!</h3>
          <p class="muted" style="margin-top:8px;">Waiting for your opponent to finish deploying their ships...</p>
        </div>`;
        return;
      }
      const nextIdx = uiState.bsShips.length;
      const nextShip = uiState.bsSizes[nextIdx];
      const occupied = new Set(uiState.bsShips.flatMap((s) => s.cells.map(([r, c]) => `${r},${c}`)));

      let grid = `<div class="bs-grid">`;
      for (let r = 0; r < 8; r++) {
        for (let c = 0; c < 8; c++) {
          const hasShip = occupied.has(`${r},${c}`);
          grid += `<div class="bs-cell ${hasShip ? "ship" : ""}" data-r="${r}" data-c="${c}">${hasShip ? "🚢" : ""}</div>`;
        }
      }
      grid += `</div>`;

      root.innerHTML = `
        <div style="display:flex;flex-direction:column;align-items:center;gap:14px;">
          <div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;align-items:center;">
            <span class="neon-chip chip-teal">
              ${nextShip ? `Place ${nextShip.name} (${nextShip.size} cells)` : "All 5 ships placed! Lock Fleet!"}
            </span>
            <button class="btn btn-sm btn-secondary" id="bs-rotate-btn">
              <i class="fa-solid fa-rotate"></i> ${uiState.bsHoriz ? "Horizontal" : "Vertical"}
            </button>
            <button class="btn btn-sm btn-secondary" id="bs-reset-btn">Reset</button>
            <button class="btn btn-sm btn-teal" id="bs-auto-btn"><i class="fa-solid fa-wand-magic-sparkles"></i> Auto-Deploy Fleet</button>
          </div>
          ${grid}
          ${nextIdx === 5 ? `<button class="btn btn-primary" id="bs-lock-btn"><i class="fa-solid fa-anchor"></i> Lock Fleet &amp; Start Battle</button>` : ""}
        </div>
      `;

      root.querySelector("#bs-rotate-btn").onclick = () => {
        uiState.bsHoriz = !uiState.bsHoriz;
        renderBattleship(root, match, myId, sendAction);
      };
      root.querySelector("#bs-reset-btn").onclick = () => {
        uiState.bsShips = [];
        renderBattleship(root, match, myId, sendAction);
      };
      root.querySelector("#bs-auto-btn").onclick = () => {
        sendAction({ action: "place_fleet" });
      };
      const lockBtn = root.querySelector("#bs-lock-btn");
      if (lockBtn) {
        lockBtn.onclick = () => sendAction({ action: "place_fleet", ships: uiState.bsShips });
      }
      root.querySelectorAll(".bs-cell").forEach((cell) => {
        cell.onclick = () => {
          if (!nextShip) return;
          const r = Number(cell.dataset.r), c = Number(cell.dataset.c);
          const cells = [];
          for (let i = 0; i < nextShip.size; i++) {
            const nr = uiState.bsHoriz ? r : r + i;
            const nc = uiState.bsHoriz ? c + i : c;
            if (nr >= 8 || nc >= 8 || occupied.has(`${nr},${nc}`)) {
              showToast("Ship doesn't fit there!", "error");
              return;
            }
            cells.push([nr, nc]);
          }
          uiState.bsShips.push({ ...nextShip, cells });
          renderBattleship(root, match, myId, sendAction);
        };
      });
      return;
    }

    // Battle phase
    const myTurn = v.turn === myId && match.status === "active";
    const myShipSet = new Set((v.my_ships || []).flatMap((s) => s.cells.map(([r, c]) => `${r},${c}`)));
    const oppShotsMap = new Map(v.opp_shots.map((s) => [`${s.r},${s.c}`, s]));
    const myShotsMap = new Map(v.my_shots.map((s) => [`${s.r},${s.c}`, s]));

    let ownHtml = `<div class="bs-grid">`;
    let enemyHtml = `<div class="bs-grid">`;
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const key = `${r},${c}`;
        const os = oppShotsMap.get(key);
        const hasMyShip = myShipSet.has(key);
        ownHtml += `<div class="bs-cell ${os ? (os.hit ? "hit" : "miss") : hasMyShip ? "ship" : ""}">
          ${os ? (os.hit ? "💥" : "•") : hasMyShip ? "🚢" : ""}
        </div>`;

        const ms = myShotsMap.get(key);
        enemyHtml += `<div class="bs-cell enemy-cell ${ms ? (ms.hit ? "hit" : "miss") : ""}" data-r="${r}" data-c="${c}">
          ${ms ? (ms.hit ? "💥" : "•") : ""}
        </div>`;
      }
    }
    ownHtml += `</div>`;
    enemyHtml += `</div>`;

    root.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:16px;">
        <span class="neon-chip ${myTurn ? "chip-teal" : "chip-purple"}">
          ${myTurn ? "🎯 Your Turn — Click Enemy Radar to Fire!" : "⏳ Opponent aiming..."}
        </span>
        <span class="muted">${esc(v.last_event)} | Enemy Ships Sunk: <strong>${v.sunk_count}/5</strong></span>
      </div>
      <div class="bs-grids">
        <div><h4>Your Fleet</h4>${ownHtml}</div>
        <div><h4>Enemy Radar</h4>${enemyHtml}</div>
      </div>
    `;

    root.querySelectorAll(".enemy-cell").forEach((cell) => {
      cell.onclick = () => {
        if (!myTurn) return;
        const r = Number(cell.dataset.r), c = Number(cell.dataset.c);
        if (myShotsMap.has(`${r},${c}`)) return;
        sendAction({ action: "fire", r, c });
      };
    });
  }

  /* ---------------- 3. WORDLE DUEL ---------------- */
  function renderWordle(root, match, myId, sendAction) {
    const v = match.view;
    const keyStatus = {};
    for (const g of v.my_guesses) {
      for (let i = 0; i < 5; i++) {
        const ch = g.word[i];
        const st = g.feedback[i];
        const cur = keyStatus[ch];
        if (st === "correct" || (st === "present" && cur !== "correct") || (!cur && st === "absent")) {
          keyStatus[ch] = st;
        }
      }
    }

    let rowsHtml = "";
    for (let r = 0; r < 6; r++) {
      const guessObj = v.my_guesses[r];
      const isActiveRow = !guessObj && r === v.my_guesses.length && !v.my_solved && !v.my_failed;
      rowsHtml += `<div class="wordle-row">`;
      for (let c = 0; c < 5; c++) {
        const letter = guessObj ? guessObj.word[c] : isActiveRow ? (uiState.wordleBuffer[c] || "") : "";
        const cls = guessObj ? guessObj.feedback[c] : "";
        rowsHtml += `<div class="wordle-tile ${cls}">${esc(letter)}</div>`;
      }
      rowsHtml += `</div>`;
    }

    const kbRows = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"];
    const kbHtml = kbRows.map((row, ri) => `
      <div class="kb-row">
        ${ri === 2 ? `<button class="kb-key" data-k="ENTER">ENTER</button>` : ""}
        ${row.split("").map((ch) => `<button class="kb-key ${keyStatus[ch] || ""}" data-k="${ch}">${ch}</button>`).join("")}
        ${ri === 2 ? `<button class="kb-key" data-k="BACK">⌫</button>` : ""}
      </div>
    `).join("");

    let oppHtml = "";
    for (let r = 0; r < 6; r++) {
      const fb = v.opp_grid[r] || [];
      oppHtml += `<div class="mini-wordle-row">`;
      for (let c = 0; c < 5; c++) {
        oppHtml += `<div class="mini-tile ${fb[c] || ""}"></div>`;
      }
      oppHtml += `</div>`;
    }

    root.innerHTML = `
      <div class="wordle-layout">
        <div style="display:flex;flex-direction:column;align-items:center;">
          <div class="wordle-board">${rowsHtml}</div>
          ${v.target ? `<div class="neon-chip chip-teal" style="margin-top:14px;">Target Word: <strong>${esc(v.target)}</strong></div>` : ""}
          <div class="wordle-kb">${kbHtml}</div>
        </div>
        <div class="glass-card" style="padding:18px;text-align:center;">
          <h4 style="margin-bottom:10px;">Opponent Progress</h4>
          <div class="mini-wordle-grid">${oppHtml}</div>
          <p class="muted" style="font-size:0.8rem;margin-top:10px;">
            ${v.opp_solved ? "✅ Opponent solved it!" : v.opp_failed ? "❌ Opponent ran out of tries" : `Attempt ${v.opp_grid.length}/6`}
          </p>
        </div>
      </div>
    `;

    const handleWordleKey = (key) => {
      if (v.my_solved || v.my_failed || match.status !== "active") return;
      if (key === "BACK" || key === "BACKSPACE") {
        uiState.wordleBuffer = uiState.wordleBuffer.slice(0, -1);
        renderWordle(root, match, myId, sendAction);
      } else if (key === "ENTER") {
        if (uiState.wordleBuffer.length !== 5) {
          showToast("Type a 5-letter word first!", "error");
          return;
        }
        const word = uiState.wordleBuffer;
        uiState.wordleBuffer = "";
        sendAction({ action: "guess", word });
      } else if (/^[A-Z]$/.test(key) && uiState.wordleBuffer.length < 5) {
        uiState.wordleBuffer += key;
        renderWordle(root, match, myId, sendAction);
      }
    };

    root.querySelectorAll(".kb-key").forEach((b) => {
      b.onclick = () => handleWordleKey(b.dataset.k);
    });

    window._activeWordleKeyHandler = (e) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const k = e.key.toUpperCase();
      if (k === "BACKSPACE" || k === "ENTER" || /^[A-Z]$/.test(k)) {
        e.preventDefault();
        handleWordleKey(k);
      }
    };
  }

  /* ---------------- 4. DRAW & GUESS ---------------- */
  function _paintStrokes(canvas, strokes) {
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    for (const s of strokes) {
      const pts = s.pts || [];
      if (pts.length < 2) continue;
      ctx.beginPath();
      ctx.strokeStyle = s.color || "#14b8a6";
      ctx.lineWidth = s.size || 4;
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) {
        ctx.lineTo(pts[i][0], pts[i][1]);
      }
      ctx.stroke();
    }
  }

  function renderDrawGuess(root, match, myId, sendAction) {
    const v = match.view;
    // Preserve typed guess text across 1s polls
    const existingGuessInput = root.querySelector("#dg-guess-input");
    const savedGuessText = existingGuessInput ? existingGuessInput.value : "";
    const wasFocused = existingGuessInput && document.activeElement === existingGuessInput;

    // Avoid tearing down canvas while user is actively drawing a stroke
    if (uiState.drawIsDrawing) return;

    const colors = ["#14b8a6", "#a855f7", "#ec4899", "#f97316", "#facc15", "#ffffff", "#0d1024"];

    root.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <span class="neon-chip chip-pink">Round ${v.round}/2</span>
          <span class="neon-chip chip-teal">${v.is_artist ? "🎨 You are the Artist" : "🔎 You are Guessing"}</span>
          ${v.word ? `<span class="neon-chip chip-orange">Draw: <strong>${esc(v.word)}</strong></span>` : v.word_mask ? `<span class="neon-chip chip-purple mono">${esc(v.word_mask)}</span>` : ""}
          ${v.hint ? `<span class="muted" style="font-size:0.85rem;">Hint: ${esc(v.hint)}</span>` : ""}
        </div>
        <span class="neon-chip chip-orange"><i class="fa-regular fa-clock"></i> ${v.time_left}s</span>
      </div>

      ${v.is_artist && v.word_choices.length ? `
        <div class="glass-card" style="padding:16px;margin-bottom:14px;text-align:center;">
          <div style="margin-bottom:10px;font-weight:700;">Pick a word to sketch:</div>
          <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap;">
            ${v.word_choices.map((wc) => `<button class="btn btn-teal dg-word-btn" data-w="${esc(wc.word)}">${esc(wc.word)}</button>`).join("")}
          </div>
        </div>
      ` : ""}

      <div class="draw-layout">
        <div>
          <canvas id="draw-canvas" width="500" height="400"></canvas>
          ${v.is_artist ? `
            <div class="draw-tools">
              ${colors.map((col) => `<button class="swatch ${uiState.drawColor === col ? "active" : ""}" data-col="${col}" style="background:${col};${col === "#0d1024" ? "border:1px solid #64748b;" : ""}"></button>`).join("")}
              <input type="range" id="dg-brush-size" min="2" max="16" value="${uiState.drawSize}" style="width:90px;" />
              <button class="btn btn-sm btn-secondary" id="dg-undo-btn"><i class="fa-solid fa-rotate-left"></i> Undo</button>
              <button class="btn btn-sm btn-danger" id="dg-clear-btn"><i class="fa-solid fa-trash"></i> Clear</button>
            </div>
          ` : ""}
        </div>

        <div class="glass-card" style="padding:18px;">
          <h4 style="margin-bottom:10px;">Live Guesses</h4>
          <div class="guess-feed" id="dg-feed">
            ${v.guesses.length ? v.guesses.map((g) => `<div class="guess-bubble ${g.correct ? "correct" : ""}">${esc(g.text)} ${g.correct ? "✅" : ""}</div>`).join("") : `<div class="muted">No guesses yet...</div>`}
          </div>
          ${!v.is_artist ? `
            <form id="dg-guess-form" style="display:flex;gap:8px;">
              <input type="text" id="dg-guess-input" placeholder="Type your guess..." autocomplete="off" value="${esc(savedGuessText)}" />
              <button type="submit" class="btn btn-primary">Guess</button>
            </form>
          ` : `<p class="muted" style="font-size:0.85rem;">Sketch clearly — no letters or numbers!</p>`}
        </div>
      </div>
    `;

    const canvas = root.querySelector("#draw-canvas");
    _paintStrokes(canvas, v.strokes);

    root.querySelectorAll(".dg-word-btn").forEach((b) => {
      b.onclick = () => sendAction({ action: "pick_word", word: b.dataset.w });
    });

    if (v.is_artist) {
      root.querySelectorAll(".swatch").forEach((sw) => {
        sw.onclick = () => {
          uiState.drawColor = sw.dataset.col;
          root.querySelectorAll(".swatch").forEach((x) => x.classList.remove("active"));
          sw.classList.add("active");
        };
      });
      root.querySelector("#dg-brush-size").oninput = (e) => {
        uiState.drawSize = Number(e.target.value);
      };
      root.querySelector("#dg-undo-btn").onclick = () => sendAction({ action: "undo" });
      root.querySelector("#dg-clear-btn").onclick = () => sendAction({ action: "clear" });

      const getPos = (e) => {
        const rect = canvas.getBoundingClientRect();
        return [
          Math.round(((e.clientX - rect.left) / rect.width) * canvas.width),
          Math.round(((e.clientY - rect.top) / rect.height) * canvas.height),
        ];
      };

      canvas.onpointerdown = (e) => {
        if (!v.word) { showToast("Pick a word first!", "info"); return; }
        uiState.drawIsDrawing = true;
        uiState.drawCurrentPts = [getPos(e)];
        canvas.setPointerCapture(e.pointerId);
      };
      canvas.onpointermove = (e) => {
        if (!uiState.drawIsDrawing) return;
        const pt = getPos(e);
        uiState.drawCurrentPts.push(pt);
        _paintStrokes(canvas, [...v.strokes, { color: uiState.drawColor, size: uiState.drawSize, pts: uiState.drawCurrentPts }]);
      };
      const endStroke = () => {
        if (!uiState.drawIsDrawing) return;
        uiState.drawIsDrawing = false;
        if (uiState.drawCurrentPts.length >= 2) {
          sendAction({
            action: "draw",
            strokes: [{ color: uiState.drawColor, size: uiState.drawSize, pts: uiState.drawCurrentPts }],
          });
        }
        uiState.drawCurrentPts = [];
      };
      canvas.onpointerup = endStroke;
      canvas.onpointercancel = endStroke;
    } else {
      const form = root.querySelector("#dg-guess-form");
      const inp = root.querySelector("#dg-guess-input");
      if (wasFocused && inp) {
        inp.focus();
        inp.setSelectionRange(inp.value.length, inp.value.length);
      }
      if (form) {
        form.onsubmit = (e) => {
          e.preventDefault();
          const text = inp.value.trim();
          if (!text) return;
          inp.value = "";
          sendAction({ action: "guess", text });
        };
      }
    }
  }

  /* ---------------- 5 & 6. QUIZ ARENA & CODE OUTPUT PREDICTOR ---------------- */
  function renderQuizOrCode(root, match, myId, sendAction) {
    const v = match.view;
    const q = v.question;
    const isCode = match.game_id === "code_output";
    const myAns = v.my_answer;

    root.innerHTML = `
      <div style="max-width:780px;margin:0 auto;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
          <div style="display:flex;gap:8px;align-items:center;">
            <span class="neon-chip chip-purple">Question ${v.current_idx + 1} / ${v.total}</span>
            <span class="neon-chip chip-teal">${esc(isCode ? q.lang : q.cat)}</span>
          </div>
          <div style="display:flex;gap:10px;align-items:center;">
            <span class="muted">${v.opp_answered ? "✅ Opponent answered" : "⏳ Opponent thinking"}</span>
            <span class="neon-chip chip-orange"><i class="fa-regular fa-clock"></i> ${v.time_left}s</span>
          </div>
        </div>

        <div class="glass-card" style="padding:24px;">
          ${isCode ? `
            <p class="muted" style="margin-bottom:10px;font-weight:600;">What is the exact output of this ${esc(q.lang)} snippet?</p>
            <pre class="code-block">${esc(q.code)}</pre>
          ` : `
            <h3 style="font-size:1.28rem;line-height:1.45;">${esc(q.q)}</h3>
          `}

          <div class="quiz-options">
            ${q.opts.map((opt, idx) => {
              let cls = "quiz-opt";
              if (v.reveal && q.ans !== undefined) {
                if (idx === q.ans) cls += " right";
                else if (myAns && myAns.choice === idx) cls += " wrong";
              } else if (myAns && myAns.choice === idx) {
                cls += " picked";
              }
              return `<button class="${cls}" data-idx="${idx}" ${myAns ? "disabled" : ""}>
                <span class="neon-chip chip-purple">${"ABCD"[idx]}</span>
                <span class="${isCode ? "mono" : ""}">${esc(opt)}</span>
              </button>`;
            }).join("")}
          </div>

          ${v.reveal && q.exp ? `
            <div class="neon-chip chip-teal" style="margin-top:16px;display:block;border-radius:12px;padding:12px 14px;">
              <strong>Explanation:</strong> ${esc(q.exp)}
            </div>
          ` : ""}
        </div>
      </div>
    `;

    root.querySelectorAll(".quiz-opt").forEach((btn) => {
      btn.onclick = () => sendAction({ action: "answer", choice: Number(btn.dataset.idx) });
    });
  }

  /* ---------------- 7. TYPING RACE ---------------- */
  function renderTyping(root, match, myId, sendAction) {
    const v = match.view;
    const prompt = v.prompt;

    if (!root.querySelector("#typing-box")) {
      root.innerHTML = `
        <div style="max-width:840px;margin:0 auto;">
          <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px;margin-bottom:12px;">
            <span class="neon-chip chip-orange" id="tp-countdown"></span>
            <div style="display:flex;gap:14px;">
              <span class="neon-chip chip-teal" id="tp-my-wpm">You: 0 WPM</span>
              <span class="neon-chip chip-pink" id="tp-opp-wpm">Opponent: 0 WPM</span>
            </div>
          </div>

          <div class="glass-card" style="padding:16px;margin-bottom:14px;">
            <div style="font-size:0.82rem;margin-bottom:6px;">You</div>
            <div class="xp-bar-track"><div class="xp-bar-fill" id="tp-bar-me" style="width:0%"></div></div>
            <div style="font-size:0.82rem;margin:10px 0 6px;">Opponent</div>
            <div class="xp-bar-track"><div class="xp-bar-fill" id="tp-bar-opp" style="width:0%;background:linear-gradient(90deg,#ec4899,#f97316);"></div></div>
          </div>

          <div class="typing-passage" id="tp-passage"></div>
          <textarea id="typing-box" rows="3" placeholder="Start typing here once countdown finishes..." autocomplete="off" spellcheck="false"></textarea>
        </div>
      `;

      const box = root.querySelector("#typing-box");
      let startTime = null;
      let lastPush = 0;

      box.oninput = () => {
        if (!window._latestTypingStarted) {
          box.value = "";
          return;
        }
        if (!startTime) startTime = Date.now();
        uiState.typingInput = box.value;
        const val = box.value;
        let correctChars = 0;
        for (let i = 0; i < val.length && i < prompt.length; i++) {
          if (val[i] === prompt[i]) correctChars++;
          else break;
        }
        const totalTyped = Math.max(1, val.length);
        let allCorrectCount = 0;
        for (let i = 0; i < val.length && i < prompt.length; i++) {
          if (val[i] === prompt[i]) allCorrectCount++;
        }
        const acc = Math.round((allCorrectCount / totalTyped) * 100);
        const mins = Math.max(0.02, (Date.now() - startTime) / 60000);
        const wpm = Math.round((correctChars / 5) / mins);

        _paintTypingPassage(root.querySelector("#tp-passage"), prompt, val);
        const now = Date.now();
        if (correctChars >= prompt.length || now - lastPush > 550) {
          lastPush = now;
          sendAction({ action: "progress", chars: correctChars, wpm, accuracy: acc });
        }
      };
    }

    window._latestTypingStarted = v.started;
    const cd = root.querySelector("#tp-countdown");
    cd.textContent = v.started ? "🔥 RACE LIVE — Type Fast!" : `⏳ Starting in ${Math.ceil(v.countdown)}s...`;
    root.querySelector("#tp-my-wpm").textContent = `You: ${v.me.wpm} WPM (${v.me.accuracy}%)`;
    root.querySelector("#tp-opp-wpm").textContent = `Opponent: ${v.opp.wpm} WPM (${v.opp.accuracy}%)`;
    root.querySelector("#tp-bar-me").style.width = `${Math.round((v.me.chars / prompt.length) * 100)}%`;
    root.querySelector("#tp-bar-opp").style.width = `${Math.round((v.opp.chars / prompt.length) * 100)}%`;
    _paintTypingPassage(root.querySelector("#tp-passage"), prompt, uiState.typingInput);
  }

  function _paintTypingPassage(el, prompt, typed) {
    let html = "";
    for (let i = 0; i < prompt.length; i++) {
      const ch = esc(prompt[i]);
      if (i < typed.length) {
        html += `<span class="${typed[i] === prompt[i] ? "char-ok" : "char-err"}">${ch}</span>`;
      } else if (i === typed.length) {
        html += `<span class="char-cur">${ch}</span>`;
      } else {
        html += ch;
      }
    }
    el.innerHTML = html;
  }

  /* ---------------- 8. CONNECT FOUR ---------------- */
  function renderConnect4(root, match, myId, sendAction) {
    const v = match.view;
    const myTurn = v.turn === myId && match.status === "active";
    const winSet = new Set((v.win_cells || []).map(([r, c]) => `${r},${c}`));

    let cellsHtml = "";
    for (let r = 0; r < 6; r++) {
      for (let c = 0; c < 7; c++) {
        const val = v.board[r][c];
        const cls = val === 1 ? "p1" : val === 2 ? "p2" : "";
        const winCls = winSet.has(`${r},${c}`) ? "win-cell" : "";
        cellsHtml += `<div class="c4-cell ${cls} ${winCls}" data-c="${c}"></div>`;
      }
    }

    root.innerHTML = `
      <div class="c4-board-wrap">
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
          <span class="neon-chip ${myTurn ? "chip-teal" : "chip-purple"}">
            ${myTurn ? "● Your Turn — Drop a Disc!" : "● Opponent's Turn..."}
          </span>
          <span class="neon-chip ${v.my_disc === 1 ? "chip-pink" : "chip-teal"}">
            You play ${v.my_disc === 1 ? "Pink" : "Teal"}
          </span>
        </div>
        <div class="c4-board">${cellsHtml}</div>
      </div>
    `;

    root.querySelectorAll(".c4-cell").forEach((cell) => {
      cell.onclick = () => {
        if (!myTurn) return;
        sendAction({ action: "drop", col: Number(cell.dataset.c) });
      };
    });
  }

  /* ---------------- 9. 24 GAME ---------------- */
  function renderGame24(root, match, myId, sendAction) {
    const v = match.view;
    if (uiState.g24Round !== v.round) {
      uiState.g24Round = v.round;
      uiState.g24Expr = "";
      uiState.g24UsedIndices = [];
    }
    const p1k = String(match.player1.id);
    const p2k = String(match.player2.id);

    root.innerHTML = `
      <div style="max-width:640px;margin:0 auto;text-align:center;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
          <span class="neon-chip chip-purple">Round ${v.round} (First to ${v.target_wins})</span>
          <span class="neon-chip chip-teal">${esc(match.player1.full_name)}: ${v.scores[p1k]} — ${esc(match.player2.full_name)}: ${v.scores[p2k]}</span>
          <span class="neon-chip chip-orange"><i class="fa-regular fa-clock"></i> ${v.time_left}s</span>
        </div>
        ${v.last_solution ? `<div class="muted" style="margin-bottom:8px;font-size:0.88rem;">${esc(v.last_solution)}</div>` : ""}

        <div class="cards-24">
          ${v.nums.map((n, idx) => `
            <button class="num-card-24" data-idx="${idx}" data-val="${n}" ${uiState.g24UsedIndices.includes(idx) ? "disabled" : ""}>${n}</button>
          `).join("")}
        </div>

        <div class="ops-24">
          ${["+", "-", "*", "/", "(", ")"].map((op) => `<button class="btn btn-secondary btn-sm op-24-btn" data-op="${op}">${op === "*" ? "×" : op === "/" ? "÷" : op}</button>`).join("")}
          <button class="btn btn-secondary btn-sm" id="g24-clear-btn">Clear</button>
        </div>

        <div style="display:flex;gap:10px;margin-bottom:12px;">
          <input type="text" id="g24-expr-input" class="mono" value="${esc(uiState.g24Expr)}" placeholder="Click cards & operators or type e.g. (8 / (3 - 8 / 3))" />
          <button class="btn btn-primary" id="g24-eval-btn">= 24</button>
        </div>
        <button class="btn btn-sm btn-secondary" id="g24-skip-btn">Skip Stuck Round</button>
      </div>
    `;

    const inp = root.querySelector("#g24-expr-input");
    inp.oninput = () => { uiState.g24Expr = inp.value; };
    root.querySelectorAll(".num-card-24").forEach((btn) => {
      btn.onclick = () => {
        uiState.g24UsedIndices.push(Number(btn.dataset.idx));
        uiState.g24Expr += (uiState.g24Expr && /\d|\)$/.test(uiState.g24Expr.trim()) ? " " : "") + btn.dataset.val;
        renderGame24(root, match, myId, sendAction);
      };
    });
    root.querySelectorAll(".op-24-btn").forEach((btn) => {
      btn.onclick = () => {
        uiState.g24Expr += ` ${btn.dataset.op} `;
        renderGame24(root, match, myId, sendAction);
      };
    });
    root.querySelector("#g24-clear-btn").onclick = () => {
      uiState.g24Expr = "";
      uiState.g24UsedIndices = [];
      renderGame24(root, match, myId, sendAction);
    };
    root.querySelector("#g24-eval-btn").onclick = () => sendAction({ action: "submit", expr: inp.value });
    root.querySelector("#g24-skip-btn").onclick = () => sendAction({ action: "skip" });
  }

  /* ---------------- 10. VIBE CHECK ---------------- */
  function renderVibeCheck(root, match, myId, sendAction) {
    const v = match.view;

    if (v.stage === "this_or_that") {
      const submitted = Object.keys(v.my_choices).length === 3;
      if (submitted) {
        root.innerHTML = `<div style="text-align:center;padding:30px;"><h3>Choices Locked!</h3><p class="muted">Waiting for your match to finish their This or That picks...</p></div>`;
        return;
      }
      root.innerHTML = `
        <div style="max-width:680px;margin:0 auto;">
          <div style="margin-bottom:14px;"><span class="neon-chip chip-orange">Stage 1 of 2: This or That</span></div>
          ${v.dilemmas.map((d) => `
            <div class="dilemma-card">
              <div style="font-weight:700;">${esc(d.prompt)}</div>
              <div class="dilemma-btns">
                <button class="vibe-choice-btn ${uiState.vibeChoices[d.id] === "a" ? "selected" : ""}" data-did="${d.id}" data-pick="a">${esc(d.a)}</button>
                <button class="vibe-choice-btn ${uiState.vibeChoices[d.id] === "b" ? "selected" : ""}" data-did="${d.id}" data-pick="b">${esc(d.b)}</button>
              </div>
            </div>
          `).join("")}
          <button class="btn btn-primary btn-full" id="vibe-tot-submit">Lock My Vibe Choices</button>
        </div>
      `;
      root.querySelectorAll(".vibe-choice-btn").forEach((b) => {
        b.onclick = () => {
          uiState.vibeChoices[b.dataset.did] = b.dataset.pick;
          renderVibeCheck(root, match, myId, sendAction);
        };
      });
      root.querySelector("#vibe-tot-submit").onclick = () => {
        sendAction({ action: "this_or_that", choices: uiState.vibeChoices });
      };
      return;
    }

    if (v.stage === "two_truths") {
      if (v.my_truths) {
        root.innerHTML = `<div style="text-align:center;padding:30px;">
          <div class="neon-chip chip-teal" style="margin-bottom:10px;">Vibe Compatibility: ${v.vibe_pct}% 🔥</div>
          <h3>Statements Submitted!</h3><p class="muted">Waiting for your match to write their Two Truths &amp; a Lie...</p>
        </div>`;
        return;
      }
      // Preserve existing text inputs across polls
      const existingInputs = root.querySelectorAll(".tt-input");
      if (existingInputs.length === 3) {
        existingInputs.forEach((inp, i) => { uiState.vibeTruths[i] = inp.value; });
      }
      if (root.querySelector("#tt-form") && document.activeElement && document.activeElement.classList.contains("tt-input")) {
        return;
      }

      root.innerHTML = `
        <div style="max-width:680px;margin:0 auto;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
            <span class="neon-chip chip-pink">Stage 2: Two Truths &amp; a Lie</span>
            <span class="neon-chip chip-teal">Vibe Match: ${v.vibe_pct}% ✨</span>
          </div>
          <form id="tt-form" class="glass-card" style="padding:20px;">
            <p class="muted" style="margin-bottom:14px;">Write 2 true statements &amp; 1 believable lie, then select which one is the lie:</p>
            ${[0, 1, 2].map((i) => `
              <div style="display:flex;gap:10px;align-items:center;margin-bottom:12px;">
                <input type="radio" name="lie_idx" value="${i}" ${uiState.vibeLieIdx === i ? "checked" : ""} style="width:auto;" title="Mark as Lie" />
                <input type="text" class="tt-input" data-i="${i}" placeholder="Statement ${i + 1}..." value="${esc(uiState.vibeTruths[i])}" required />
              </div>
            `).join("")}
            <button type="submit" class="btn btn-primary btn-full">Submit My 2 Truths &amp; a Lie</button>
          </form>
        </div>
      `;
      root.querySelectorAll('input[name="lie_idx"]').forEach((r) => {
        r.onchange = () => { uiState.vibeLieIdx = Number(r.value); };
      });
      root.querySelector("#tt-form").onsubmit = (e) => {
        e.preventDefault();
        const stmts = Array.from(root.querySelectorAll(".tt-input")).map((el) => el.value.trim());
        sendAction({ action: "two_truths", statements: stmts, lie_index: uiState.vibeLieIdx });
      };
      return;
    }

    // Stage: guess_lie or done
    const oppStmts = v.opp_truths ? v.opp_truths.statements : [];
    root.innerHTML = `
      <div style="max-width:680px;margin:0 auto;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px;">
          <span class="neon-chip chip-teal">Vibe Sync: ${v.vibe_pct}%</span>
          <span class="neon-chip chip-purple">Spot Your Match's Lie!</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px;">
          ${oppStmts.map((stmt, idx) => {
            let cls = "vibe-choice-btn";
            if (v.my_lie_guess === idx) cls += " selected";
            return `<button class="${cls}" data-idx="${idx}" ${v.my_lie_guess !== null ? "disabled" : ""} style="text-align:left;padding:16px;">
              <strong>#${idx + 1}:</strong> ${esc(stmt)}
              ${v.opp_truths && v.opp_truths.lie_index === idx ? ` <span class="neon-chip chip-pink">THE LIE!</span>` : ""}
            </button>`;
          }).join("")}
        </div>
      </div>
    `;
    root.querySelectorAll(".vibe-choice-btn").forEach((btn) => {
      btn.onclick = () => sendAction({ action: "guess_lie", guess_index: Number(btn.dataset.idx) });
    });
  }

  function render(root, match, myId, sendAction) {
    resetForMatch(match.id);
    window._activeWordleKeyHandler = null;
    switch (match.game_id) {
      case "chess": return renderChess(root, match, myId, sendAction);
      case "battleship": return renderBattleship(root, match, myId, sendAction);
      case "wordle": return renderWordle(root, match, myId, sendAction);
      case "draw_guess": return renderDrawGuess(root, match, myId, sendAction);
      case "quiz":
      case "code_output": return renderQuizOrCode(root, match, myId, sendAction);
      case "typing": return renderTyping(root, match, myId, sendAction);
      case "connect4": return renderConnect4(root, match, myId, sendAction);
      case "game24": return renderGame24(root, match, myId, sendAction);
      case "vibe_check": return renderVibeCheck(root, match, myId, sendAction);
      default:
        root.innerHTML = `<p class="muted">Unsupported game view.</p>`;
    }
  }

  return { render };
})();

document.addEventListener("keydown", (e) => {
  if (typeof window._activeWordleKeyHandler === "function") {
    window._activeWordleKeyHandler(e);
  }
});
