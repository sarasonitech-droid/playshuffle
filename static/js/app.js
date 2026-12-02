/* PlayShuffle Main SPA Controller — Auth/OTP, JWT Sessions, Matchmaking, & All Pages */

(function () {
  const state = {
    token: localStorage.getItem("ps_jwt") || "",
    user: null,
    meta: { branches: [], years: [], interests: [] },
    games: [],
    currentPage: "home",
    pendingEmail: "",
    mmTimer: null,
    matchTimer: null,
    activeMatchId: null,
    resultShownForMatch: null,
    lbGameFilter: "all",
    lobbyCategory: "All",
  };

  /* ---------- API Helper ---------- */
  async function api(path, opts = {}) {
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
    const res = await fetch(path, { ...opts, headers });
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && !path.startsWith("/api/auth/")) {
      logoutLocal();
      throw new Error(data.error || "Session expired. Please log in again.");
    }
    if (!res.ok) {
      const err = new Error(data.error || "Request failed.");
      err.data = data;
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function setToken(token, user) {
    state.token = token;
    state.user = user;
    localStorage.setItem("ps_jwt", token);
    updateNavUser();
  }

  function logoutLocal() {
    clearTimers();
    state.token = "";
    state.user = null;
    localStorage.removeItem("ps_jwt");
    showAuthView();
  }

  function clearTimers() {
    if (state.mmTimer) { clearInterval(state.mmTimer); state.mmTimer = null; }
    if (state.matchTimer) { clearInterval(state.matchTimer); state.matchTimer = null; }
  }

  function updateNavUser() {
    if (!state.user) return;
    const lvl = state.user.level_info || { level: 1 };
    document.getElementById("nav-lvl").textContent = `Lv ${lvl.level}`;
    document.getElementById("nav-xp").textContent = `${state.user.xp} XP`;
  }

  /* ---------- View Switching ---------- */
  function showAuthView() {
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("auth-view").classList.remove("hidden");
  }

  function showAppShell() {
    document.getElementById("auth-view").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    updateNavUser();
  }

  function setActiveNav(page) {
    document.querySelectorAll(".nav-item").forEach((el) => {
      el.classList.toggle("active", el.dataset.nav === page);
    });
  }

  function showSkeletons() {
    document.getElementById("page-root").innerHTML = `
      <div class="skeleton-grid">
        <div class="skeleton-card"></div>
        <div class="skeleton-card"></div>
        <div class="skeleton-card"></div>
      </div>
    `;
  }

  async function navigate(page, params = {}) {
    clearTimers();
    state.currentPage = page;
    setActiveNav(page);
    if (page !== "game" && page !== "matchmaking") {
      showSkeletons();
    }
    try {
      if (page === "home") await renderHome();
      else if (page === "lobby") await renderLobby();
      else if (page === "matchmaking") await startMatchmaking(params.mode || "random", params.gameId || "any");
      else if (page === "game") await startGameArena(params.matchId);
      else if (page === "leaderboard") await renderLeaderboard();
      else if (page === "challenges") await renderChallenges();
      else if (page === "connections") await renderConnections();
      else if (page === "profile") await renderProfile();
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  /* ---------- AUTH & OTP SETUP ---------- */
  async function initAuthUI() {
    try {
      state.meta = await api("/api/auth/meta");
    } catch {
      state.meta = { branches: ["CSE", "IT", "ECE"], years: ["1st Year", "2nd Year", "3rd Year", "4th Year"], interests: [] };
    }

    const branchSel = document.getElementById("signup-branch");
    branchSel.innerHTML = state.meta.branches.map((b) => `<option value="${esc(b)}">${esc(b)}</option>`).join("");
    const yearSel = document.getElementById("signup-year");
    yearSel.innerHTML = state.meta.years.map((y) => `<option value="${esc(y)}">${esc(y)}</option>`).join("");

    const intWrap = document.getElementById("signup-interests");
    const chosenInterests = new Set();
    intWrap.innerHTML = state.meta.interests.map((item) => `<button type="button" class="interest-tag" data-int="${esc(item)}">${esc(item)}</button>`).join("");
    intWrap.querySelectorAll(".interest-tag").forEach((btn) => {
      btn.onclick = () => {
        const val = btn.dataset.int;
        if (chosenInterests.has(val)) {
          chosenInterests.delete(val);
          btn.classList.remove("selected");
        } else if (chosenInterests.size < 6) {
          chosenInterests.add(val);
          btn.classList.add("selected");
        } else {
          showToast("Pick up to 6 interests.", "info");
        }
      };
    });

    // Tab switch
    document.querySelectorAll("[data-auth-tab]").forEach((tab) => {
      tab.onclick = () => {
        document.querySelectorAll("[data-auth-tab]").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        const isLogin = tab.dataset.authTab === "login";
        document.getElementById("login-form").classList.toggle("hidden", !isLogin);
        document.getElementById("signup-form").classList.toggle("hidden", isLogin);
      };
    });

    // Demo login helper
    document.getElementById("demo-fill-btn").onclick = () => {
      document.getElementById("login-email").value = "aarav.sharma@mitsgwl.ac.in";
      document.getElementById("login-password").value = "PlayShuffle@2026";
      showToast("Demo MITS credentials filled! Click Enter PlayShuffle.", "info");
    };

    // Login submit
    document.getElementById("login-form").onsubmit = async (e) => {
      e.preventDefault();
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      try {
        const res = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
        setToken(res.token, res.user);
        showAppShell();
        showToast(res.message, "success");
        navigate("home");
      } catch (err) {
        if (err.data && err.data.needs_verification) {
          openOtpStep(err.data.email, err.data.dev_otp);
        }
        showToast(err.message, "error");
      }
    };

    // Signup submit
    document.getElementById("signup-form").onsubmit = async (e) => {
      e.preventDefault();
      const payload = {
        full_name: document.getElementById("signup-name").value.trim(),
        email: document.getElementById("signup-email").value.trim(),
        branch: branchSel.value,
        year: yearSel.value,
        avatar_emoji: document.getElementById("signup-emoji").value,
        password: document.getElementById("signup-password").value,
        interests: Array.from(chosenInterests),
      };
      try {
        const res = await api("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) });
        showToast(res.message, "success");
        openOtpStep(res.email, res.dev_otp);
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    // OTP digit boxes UX
    const boxes = Array.from(document.querySelectorAll(".otp-box"));
    boxes.forEach((box, idx) => {
      box.addEventListener("input", () => {
        box.value = box.value.replace(/\D/g, "").slice(0, 1);
        if (box.value && idx < boxes.length - 1) boxes[idx + 1].focus();
      });
      box.addEventListener("keydown", (e) => {
        if (e.key === "Backspace" && !box.value && idx > 0) boxes[idx - 1].focus();
      });
      box.addEventListener("paste", (e) => {
        const pasted = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, 6);
        if (pasted.length === 6) {
          e.preventDefault();
          pasted.split("").forEach((ch, i) => { boxes[i].value = ch; });
          boxes[5].focus();
        }
      });
    });

    document.getElementById("otp-form").onsubmit = async (e) => {
      e.preventDefault();
      const otp = boxes.map((b) => b.value).join("");
      try {
        const res = await api("/api/auth/verify-otp", {
          method: "POST",
          body: JSON.stringify({ email: state.pendingEmail, otp }),
        });
        setToken(res.token, res.user);
        showAppShell();
        launchConfetti();
        showToast(res.message, "success");
        navigate("home");
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    document.getElementById("resend-otp-btn").onclick = async () => {
      try {
        const res = await api("/api/auth/resend-otp", { method: "POST", body: JSON.stringify({ email: state.pendingEmail }) });
        showDevOtp(res.dev_otp);
        showToast(res.message, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    document.getElementById("back-to-auth-btn").onclick = () => {
      document.getElementById("otp-container").classList.add("hidden");
      document.getElementById("auth-tabs-container").classList.remove("hidden");
    };
  }

  function showDevOtp(devOtp) {
    const banner = document.getElementById("dev-otp-banner");
    if (devOtp) {
      banner.innerHTML = `<i class="fa-solid fa-inbox"></i> Campus Mail Relay (Local Preview) — Your OTP is: <strong class="mono" style="font-size:1.1rem;">${esc(devOtp)}</strong>`;
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  function openOtpStep(email, devOtp) {
    state.pendingEmail = email;
    document.getElementById("otp-target-email").textContent = email;
    document.getElementById("auth-tabs-container").classList.add("hidden");
    document.getElementById("otp-container").classList.remove("hidden");
    document.querySelectorAll(".otp-box").forEach((b) => (b.value = ""));
    showDevOtp(devOtp);
  }

  /* ---------- HOME DASHBOARD ---------- */
  async function renderHome() {
    const data = await api("/api/dashboard");
    state.user = data.user;
    updateNavUser();

    const connBadge = document.getElementById("nav-conn-badge");
    if (data.pending_connections > 0) {
      connBadge.textContent = data.pending_connections;
      connBadge.classList.remove("hidden");
    } else {
      connBadge.classList.add("hidden");
    }

    const u = data.user;
    const lvl = u.level_info;
    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <section class="glass-card hero-banner">
          <div>
            <div style="display:flex;align-items:center;gap:14px;margin-bottom:14px;">
              <div class="avatar-circle" style="background:${esc(u.avatar_color)}">${esc(u.avatar_emoji)}</div>
              <div>
                <div class="neon-chip chip-teal" style="margin-bottom:4px;">${esc(u.branch)} • ${esc(u.year)}</div>
                <h2>Hey, ${esc(u.full_name)}!</h2>
              </div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:0.86rem;font-weight:700;margin-bottom:6px;">
              <span>Level ${lvl.level} — ${esc(lvl.title)}</span>
              <span class="muted">${lvl.progress_xp} / ${lvl.needed_xp} XP</span>
            </div>
            <div class="xp-bar-track"><div class="xp-bar-fill" id="hero-xp-fill"></div></div>
            <p class="muted" style="margin-top:12px;font-size:0.9rem;">
              Campus Rank <strong>#${data.rank}</strong> among ${data.campus_players} MITS Gwalior players • Shuffle the game. Meet someone new.
            </p>
          </div>

          <div class="shuffle-cta-box">
            <div style="font-weight:800;font-size:1.05rem;"><i class="fa-solid fa-shuffle"></i> Quick PlayShuffle</div>
            <p class="muted" style="font-size:0.84rem;">Jump straight into a random game with a campus peer.</p>
            <button class="btn btn-primary" id="home-random-btn"><i class="fa-solid fa-dice"></i> Random Match</button>
            <button class="btn btn-teal" id="home-interest-btn"><i class="fa-solid fa-sparkles"></i> Interest-Based Match</button>
          </div>
        </section>

        <section class="stats-row">
          <div class="glass-card stat-card tilt-card">
            <div class="stat-icon accent-purple"><i class="fa-solid fa-bolt"></i></div>
            <div><div class="stat-num">${u.xp}</div><div class="stat-lbl">Total Campus XP</div></div>
          </div>
          <div class="glass-card stat-card tilt-card">
            <div class="stat-icon accent-teal"><i class="fa-solid fa-trophy"></i></div>
            <div><div class="stat-num">${u.wins} / ${u.games_played}</div><div class="stat-lbl">Wins / Played</div></div>
          </div>
          <div class="glass-card stat-card tilt-card">
            <div class="stat-icon accent-pink"><i class="fa-solid fa-chart-line"></i></div>
            <div><div class="stat-num">${u.win_rate}%</div><div class="stat-lbl">Win Rate</div></div>
          </div>
          <div class="glass-card stat-card tilt-card">
            <div class="stat-icon accent-orange"><i class="fa-solid fa-award"></i></div>
            <div><div class="stat-num">${data.badges_earned} / ${data.badges_total}</div><div class="stat-lbl">Badges Earned</div></div>
          </div>
        </section>

        <div class="dash-2col">
          <section class="glass-card panel-card">
            <div class="panel-head">
              <h3><i class="fa-solid fa-bullseye"></i> Active Challenges</h3>
              <button class="btn btn-sm btn-secondary" data-go="challenges">View All</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:12px;">
              ${data.challenges.slice(0, 3).map((ch) => `
                <div style="padding:12px;border-radius:12px;background:var(--surface-soft);border:1px solid var(--glass-border);">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                    <strong>${esc(ch.title)}</strong>
                    <span class="neon-chip chip-${ch.accent}">+${ch.xp_reward} XP</span>
                  </div>
                  <div class="muted" style="font-size:0.82rem;margin-bottom:8px;">${esc(ch.description)}</div>
                  <div class="xp-bar-track" style="height:8px;"><div class="xp-bar-fill" style="width:${Math.round((ch.progress / ch.target) * 100)}%"></div></div>
                </div>
              `).join("")}
            </div>
          </section>

          <section class="glass-card panel-card">
            <div class="panel-head">
              <h3><i class="fa-solid fa-crown"></i> Campus Top 3</h3>
              <button class="btn btn-sm btn-secondary" data-go="leaderboard">Leaderboard</button>
            </div>
            <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:18px;">
              ${data.top3.map((t, i) => `
                <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-radius:12px;background:var(--surface-soft);">
                  <div style="display:flex;align-items:center;gap:10px;">
                    <span class="neon-chip ${i === 0 ? "chip-orange" : i === 1 ? "chip-teal" : "chip-purple"}">#${i + 1}</span>
                    <div class="avatar-circle avatar-sm" style="background:${esc(t.avatar_color)}">${esc(t.avatar_emoji)}</div>
                    <div>
                      <div style="font-weight:700;">${esc(t.full_name)}</div>
                      <div class="muted" style="font-size:0.78rem;">${esc(t.branch)} • Lv ${t.level}</div>
                    </div>
                  </div>
                  <strong>${t.xp} XP</strong>
                </div>
              `).join("")}
            </div>
            <h4 style="margin-bottom:8px;">Recent Matches</h4>
            <div style="display:flex;flex-direction:column;gap:8px;">
              ${data.recent_matches.length ? data.recent_matches.slice(0, 3).map((m) => `
                <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.86rem;padding:8px 10px;border-radius:10px;background:var(--surface-soft);">
                  <span>${esc(m.game_name)} vs ${esc(m.opponent_emoji)} ${esc(m.opponent_name)}</span>
                  <span class="neon-chip ${m.result === "win" ? "chip-teal" : m.result === "draw" ? "chip-orange" : "chip-pink"}">${m.result.toUpperCase()}</span>
                </div>
              `).join("") : `<p class="muted" style="font-size:0.86rem;">No matches played yet — hit Random Match to start!</p>`}
            </div>
          </section>
        </div>
      </div>
    `;

    requestAnimationFrame(() => {
      const fill = document.getElementById("hero-xp-fill");
      if (fill) fill.style.width = `${lvl.progress_pct}%`;
    });

    document.getElementById("home-random-btn").onclick = () => navigate("matchmaking", { mode: "random", gameId: "any" });
    document.getElementById("home-interest-btn").onclick = () => navigate("matchmaking", { mode: "interest", gameId: "any" });
    root.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => navigate(b.dataset.go); });
    initTiltCards();
  }

  /* ---------- GAME LOBBY ---------- */
  async function renderLobby() {
    const res = await api("/api/games");
    state.games = res.games;
    const cats = ["All", ...new Set(state.games.map((g) => g.category))];
    const filtered = state.lobbyCategory === "All" ? state.games : state.games.filter((g) => g.category === state.lobbyCategory);

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <div class="page-header">
          <div>
            <h1>Campus Game Lobby</h1>
            <p class="muted">10 head-to-head games. Read "How to Play" anytime or shuffle directly into a live match.</p>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;">
            <button class="btn btn-primary" id="lobby-shuffle-random"><i class="fa-solid fa-dice"></i> Shuffle Random Game</button>
            <button class="btn btn-teal" id="lobby-shuffle-interest"><i class="fa-solid fa-sparkles"></i> Shuffle by Interests</button>
          </div>
        </div>

        <div class="filter-pills">
          ${cats.map((c) => `<button class="filter-pill ${state.lobbyCategory === c ? "active" : ""}" data-cat="${esc(c)}">${esc(c)}</button>`).join("")}
        </div>

        <div class="games-grid">
          ${filtered.map((g) => `
            <div class="glass-card game-card tilt-card">
              <div>
                <div class="game-card-top">
                  <div class="game-icon-box accent-${esc(g.accent)}"><i class="fa-solid ${esc(g.icon)}"></i></div>
                  <span class="neon-chip chip-${esc(g.accent)}">${esc(g.category)}</span>
                </div>
                <h3 style="margin-top:14px;">${esc(g.name)}</h3>
                <p class="muted" style="font-size:0.84rem;margin:4px 0 10px;">${esc(g.description)}</p>
                <div class="game-meta-row">
                  <span><i class="fa-regular fa-clock"></i> ${esc(g.duration)}</span>
                  <span>•</span>
                  <span>Win: +${g.xp_win} XP</span>
                  <span>•</span>
                  <span>Played: ${g.my_stats.played} (${g.my_stats.wins}W)</span>
                </div>
              </div>
              <div class="game-actions">
                <button class="btn btn-secondary btn-sm howto-open-btn" data-gid="${esc(g.id)}"><i class="fa-solid fa-book-open"></i> How to Play</button>
                <button class="btn btn-primary btn-sm play-game-btn" data-gid="${esc(g.id)}"><i class="fa-solid fa-play"></i> Play Match</button>
              </div>
            </div>
          `).join("")}
        </div>
      </div>
    `;

    root.querySelectorAll("[data-cat]").forEach((p) => {
      p.onclick = () => { state.lobbyCategory = p.dataset.cat; renderLobby(); };
    });
    document.getElementById("lobby-shuffle-random").onclick = () => navigate("matchmaking", { mode: "random", gameId: "any" });
    document.getElementById("lobby-shuffle-interest").onclick = () => navigate("matchmaking", { mode: "interest", gameId: "any" });

    root.querySelectorAll(".howto-open-btn").forEach((b) => {
      b.onclick = () => openHowToModal(b.dataset.gid, true);
    });
    root.querySelectorAll(".play-game-btn").forEach((b) => {
      b.onclick = () => openHowToModal(b.dataset.gid, true);
    });
    initTiltCards();
  }

  function openHowToModal(gameId, allowLaunch = true) {
    const g = state.games.find((x) => x.id === gameId);
    if (!g) return;
    document.getElementById("howto-icon").className = `game-icon-box accent-${g.accent}`;
    document.getElementById("howto-icon").innerHTML = `<i class="fa-solid ${esc(g.icon)}"></i>`;
    document.getElementById("howto-title").textContent = `${g.name} — How to Play`;
    document.getElementById("howto-tagline").textContent = g.tagline;
    document.getElementById("howto-steps").innerHTML = g.how_to_play.map((s) => `<li>${esc(s)}</li>`).join("");
    const footer = document.getElementById("howto-footer");
    if (allowLaunch) {
      footer.innerHTML = `
        <button class="btn btn-secondary" id="ht-random"><i class="fa-solid fa-dice"></i> Random Match</button>
        <button class="btn btn-primary" id="ht-interest"><i class="fa-solid fa-sparkles"></i> Interest Match</button>
      `;
      document.getElementById("ht-random").onclick = () => {
        document.getElementById("howto-modal").classList.add("hidden");
        navigate("matchmaking", { mode: "random", gameId });
      };
      document.getElementById("ht-interest").onclick = () => {
        document.getElementById("howto-modal").classList.add("hidden");
        navigate("matchmaking", { mode: "interest", gameId });
      };
    } else {
      footer.innerHTML = `<button class="btn btn-primary" id="ht-close">Got It!</button>`;
      document.getElementById("ht-close").onclick = () => document.getElementById("howto-modal").classList.add("hidden");
    }
    document.getElementById("howto-modal").classList.remove("hidden");
  }

  /* ---------- MATCHMAKING ---------- */
  async function startMatchmaking(mode, gameId) {
    const root = document.getElementById("page-root");
    const gameObj = state.games.find((g) => g.id === gameId);
    const label = gameObj ? gameObj.name : "Any Campus Game";

    root.innerHTML = `
      <div class="page-enter">
        <div class="glass-card matchmaking-stage">
          <div class="radar-ring">
            <div class="radar-center"><i class="fa-solid fa-shuffle"></i></div>
          </div>
          <h2>Finding your match...</h2>
          <p class="muted">
            Mode: <strong>${mode === "interest" ? "Interest-Based Pairing" : "Random Campus Shuffle"}</strong> • Game: <strong>${esc(label)}</strong>
          </p>
          <div class="neon-chip chip-teal">Scanning MITS Gwalior students online (conflict-free pairing)</div>
          <button class="btn btn-secondary" id="cancel-mm-btn"><i class="fa-solid fa-xmark"></i> Cancel Search</button>
        </div>
      </div>
    `;

    document.getElementById("cancel-mm-btn").onclick = async () => {
      clearTimers();
      await api("/api/matchmaking/cancel", { method: "POST" }).catch(() => {});
      navigate("lobby");
    };

    const joinRes = await api("/api/matchmaking/join", {
      method: "POST",
      body: JSON.stringify({ mode, game_id: gameId }),
    });
    if (joinRes.status === "matched" && joinRes.match_id) {
      await showMatchFoundReveal(joinRes.match_id);
      return;
    }

    state.mmTimer = setInterval(async () => {
      try {
        const st = await api("/api/matchmaking/status");
        if (st.status === "matched" && st.match_id) {
          clearTimers();
          await showMatchFoundReveal(st.match_id);
        }
      } catch (err) {
        clearTimers();
        showToast(err.message, "error");
        navigate("lobby");
      }
    }, 900);
  }

  async function showMatchFoundReveal(matchId) {
    const match = await api(`/api/matches/${matchId}/state`);
    if (!state.games.length) {
      state.games = (await api("/api/games")).games;
    }
    const root = document.getElementById("page-root");
    const shared = match.shared_interests || [];

    root.innerHTML = `
      <div class="page-enter">
        <div class="glass-card matchmaking-stage">
          <span class="neon-chip chip-teal">MATCH FOUND!</span>
          <h2>${esc(match.game.name)}</h2>
          <div class="vs-cards">
            <div class="vs-player">
              <div class="avatar-circle" style="margin:0 auto 8px;background:${esc(match.player1.avatar_color)}">${esc(match.player1.avatar_emoji)}</div>
              <div style="font-weight:800;">${esc(match.player1.full_name)}</div>
              <div class="muted" style="font-size:0.82rem;">${esc(match.player1.branch)} • ${esc(match.player1.year)}</div>
            </div>
            <div class="vs-badge">VS</div>
            <div class="vs-player">
              <div class="avatar-circle" style="margin:0 auto 8px;background:${esc(match.player2.avatar_color)}">${esc(match.player2.avatar_emoji)}</div>
              <div style="font-weight:800;">${esc(match.player2.full_name)}</div>
              <div class="muted" style="font-size:0.82rem;">${esc(match.player2.branch)} • ${esc(match.player2.year)}</div>
            </div>
          </div>
          ${shared.length ? `<div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;">
            <span class="muted" style="font-size:0.85rem;">Shared Interests:</span>
            ${shared.map((i) => `<span class="neon-chip chip-pink">${esc(i)}</span>`).join("")}
          </div>` : `<div class="muted" style="font-size:0.85rem;">Serendipity match — meet someone from another corner of campus!</div>`}
          <button class="btn btn-primary" id="enter-arena-btn"><i class="fa-solid fa-play"></i> Launch Match Now</button>
        </div>
      </div>
    `;
    document.getElementById("enter-arena-btn").onclick = () => navigate("game", { matchId });
  }

  /* ---------- LIVE GAME ARENA ---------- */
  async function startGameArena(matchId) {
    state.activeMatchId = matchId;
    state.resultShownForMatch = null;
    if (!state.games.length) {
      state.games = (await api("/api/games")).games;
    }

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <div class="glass-card arena-hud" id="arena-hud"></div>
        <div class="glass-card arena-board-wrap" id="arena-board"></div>
      </div>
    `;

    const sendAction = async (payload) => {
      try {
        const updated = await api(`/api/matches/${matchId}/action`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        renderArenaSnapshot(updated);
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    const refresh = async () => {
      try {
        const m = await api(`/api/matches/${matchId}/state`);
        renderArenaSnapshot(m);
      } catch (err) {
        clearTimers();
        showToast(err.message, "error");
      }
    };

    const renderArenaSnapshot = (m) => {
      const hud = document.getElementById("arena-hud");
      const board = document.getElementById("arena-board");
      if (!hud || !board) return;

      const scores = m.view && m.view.scores ? m.view.scores : null;
      const p1Score = scores ? ` • ${scores[String(m.player1.id)]} pts` : "";
      const p2Score = scores ? ` • ${scores[String(m.player2.id)]} pts` : "";

      hud.innerHTML = `
        <div class="hud-players">
          <div class="hud-player">
            <div class="avatar-circle avatar-sm" style="background:${esc(m.player1.avatar_color)}">${esc(m.player1.avatar_emoji)}</div>
            <div>
              <div style="font-weight:700;font-size:0.94rem;">${esc(m.player1.full_name)}</div>
              <div class="muted" style="font-size:0.76rem;">${esc(m.player1.branch)}${p1Score}</div>
            </div>
          </div>
          <span class="hud-vs">VS</span>
          <div class="hud-player">
            <div class="avatar-circle avatar-sm" style="background:${esc(m.player2.avatar_color)}">${esc(m.player2.avatar_emoji)}</div>
            <div>
              <div style="font-weight:700;font-size:0.94rem;">${esc(m.player2.full_name)}</div>
              <div class="muted" style="font-size:0.76rem;">${esc(m.player2.branch)}${p2Score}</div>
            </div>
          </div>
        </div>

        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <span class="neon-chip chip-${esc(m.game.accent || "purple")}">${esc(m.game.name)}</span>
          <button class="btn btn-sm btn-secondary" id="arena-howto-btn"><i class="fa-solid fa-circle-question"></i> How to Play</button>
          ${m.status === "active" ? `<button class="btn btn-sm btn-danger" id="arena-resign-btn">Forfeit</button>` : ""}
        </div>
      `;

      document.getElementById("arena-howto-btn").onclick = () => openHowToModal(m.game_id, false);
      const resignBtn = document.getElementById("arena-resign-btn");
      if (resignBtn) {
        resignBtn.onclick = () => sendAction({ action: "resign" });
      }

      GameRenderers.render(board, m, state.user.id, sendAction);

      if (m.status === "finished" && state.resultShownForMatch !== m.id) {
        state.resultShownForMatch = m.id;
        clearTimers();
        showResultModal(m);
      }
    };

    await refresh();
    state.matchTimer = setInterval(refresh, 950);
  }

  async function showResultModal(match) {
    const myId = state.user.id;
    const opp = match.player1.id === myId ? match.player2 : match.player1;
    const won = !match.is_draw && match.winner_id === myId;
    const myReward = (match.rewards && match.rewards[String(myId)]) || null;

    if (won) launchConfetti();

    // Refresh user XP in navbar
    api("/api/auth/me").then((r) => { state.user = r.user; updateNavUser(); }).catch(() => {});

    document.getElementById("result-banner").innerHTML = `
      <div style="font-size:2.4rem;margin-bottom:6px;">${won ? "🏆" : match.is_draw ? "🤝" : "⚡"}</div>
      <h2>${won ? "Victory!" : match.is_draw ? "Friendly Draw!" : "Good Game!"}</h2>
      <p class="muted" style="margin-top:4px;">${esc(match.game.name)} vs ${esc(opp.full_name)} (${esc(opp.branch)})</p>
    `;

    document.getElementById("result-xp-box").innerHTML = myReward ? `
      <div style="display:flex;justify-content:center;gap:10px;flex-wrap:wrap;">
        <span class="neon-chip chip-teal">+${myReward.xp_gained} XP Earned</span>
        ${myReward.leveled_up ? `<span class="neon-chip chip-orange">LEVEL UP → Lv ${myReward.new_level}!</span>` : ""}
      </div>
    ` : `<span class="neon-chip chip-purple">Match Completed</span>`;

    const badgesBox = document.getElementById("result-badges-box");
    if (myReward && myReward.new_badges && myReward.new_badges.length) {
      badgesBox.innerHTML = `<div style="font-weight:700;margin-bottom:6px;">New Badge Unlocked!</div>` +
        myReward.new_badges.map((b) => `<span class="neon-chip chip-pink"><i class="fa-solid ${esc(b.icon)}"></i> ${esc(b.name)}</span>`).join(" ");
    } else {
      badgesBox.innerHTML = "";
    }

    const connBox = document.getElementById("result-connect-box");
    if (match.connection_status === "accepted") {
      connBox.innerHTML = `<div class="neon-chip chip-teal">Connected with ${esc(opp.full_name)} • ${esc(opp.contact_handle || opp.email)}</div>`;
    } else if (match.connection_status === "pending") {
      connBox.innerHTML = `<div class="muted">Connection request pending (contact details stay private until accepted).</div>`;
    } else {
      connBox.innerHTML = `
        <div style="padding:14px;border-radius:14px;background:var(--surface-soft);border:1px solid var(--glass-border);">
          <div style="font-weight:700;margin-bottom:6px;">Want to stay in touch with ${esc(opp.full_name)}?</div>
          <p class="muted" style="font-size:0.82rem;margin-bottom:10px;">Optional request — no email or social handle is shared unless they accept.</p>
          <div style="display:flex;gap:8px;">
            <input type="text" id="post-conn-note" placeholder="Optional note (e.g., GG! Chai break later?)" />
            <button class="btn btn-teal btn-sm" id="send-conn-btn">Connect</button>
          </div>
        </div>
      `;
      document.getElementById("send-conn-btn").onclick = async () => {
        const note = document.getElementById("post-conn-note").value.trim();
        try {
          const r = await api("/api/connections/request", {
            method: "POST",
            body: JSON.stringify({ target_user_id: opp.id, match_id: match.id, note }),
          });
          showToast(r.message, "success");
          connBox.innerHTML = `<span class="neon-chip chip-teal">${esc(r.message)}</span>`;
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    }

    document.getElementById("result-lobby-btn").onclick = () => {
      document.getElementById("result-modal").classList.add("hidden");
      navigate("lobby");
    };
    document.getElementById("result-reshuffle-btn").onclick = () => {
      document.getElementById("result-modal").classList.add("hidden");
      navigate("matchmaking", { mode: match.match_mode || "random", gameId: match.game_id });
    };
    document.getElementById("result-modal").classList.remove("hidden");
  }

  /* ---------- LEADERBOARD ---------- */
  async function renderLeaderboard() {
    if (!state.games.length) state.games = (await api("/api/games")).games;
    const res = await api(`/api/leaderboard?game=${encodeURIComponent(state.lbGameFilter)}`);
    const entries = res.entries;
    const top3 = entries.slice(0, 3);

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <div class="page-header">
          <div>
            <h1>Campus Leaderboard</h1>
            <p class="muted">Overall XP rankings and individual game champions across MITS Gwalior.</p>
          </div>
        </div>

        <div class="filter-pills">
          <button class="filter-pill ${state.lbGameFilter === "all" ? "active" : ""}" data-lb="all">Overall XP</button>
          ${state.games.map((g) => `<button class="filter-pill ${state.lbGameFilter === g.id ? "active" : ""}" data-lb="${esc(g.id)}">${esc(g.name)}</button>`).join("")}
        </div>

        <div class="podium-row">
          ${top3.map((e, idx) => `
            <div class="glass-card podium-card tilt-card">
              <span class="neon-chip ${idx === 0 ? "chip-orange" : idx === 1 ? "chip-teal" : "chip-purple"}">Rank #${e.rank}</span>
              <div class="avatar-circle" style="background:${esc(e.avatar_color)}">${esc(e.avatar_emoji)}</div>
              <h3>${esc(e.full_name)}</h3>
              <div class="muted" style="font-size:0.84rem;">${esc(e.branch)} • ${esc(e.year)}</div>
              <div style="font-size:1.3rem;font-weight:800;" class="grad-text">${e.xp} XP</div>
              <div class="muted" style="font-size:0.82rem;">${e.wins}W / ${e.played}P (${e.win_rate}%)</div>
            </div>
          `).join("")}
        </div>

        <div class="glass-card" style="overflow-x:auto;padding:10px;">
          <table class="lb-table">
            <thead>
              <tr><th>Rank</th><th>Student</th><th>Branch &amp; Year</th><th>Level</th><th>Played</th><th>Wins</th><th>Win Rate</th><th>XP</th></tr>
            </thead>
            <tbody>
              ${entries.length ? entries.map((e) => `
                <tr class="${e.is_me ? "lb-row-me" : ""}">
                  <td><strong>#${e.rank}</strong></td>
                  <td style="display:flex;align-items:center;gap:10px;">
                    <div class="avatar-circle avatar-sm" style="background:${esc(e.avatar_color)}">${esc(e.avatar_emoji)}</div>
                    <strong>${esc(e.full_name)} ${e.is_me ? `<span class="neon-chip chip-purple">You</span>` : ""}</strong>
                  </td>
                  <td>${esc(e.branch)} • ${esc(e.year)}</td>
                  <td>Lv ${e.level}</td>
                  <td>${e.played}</td>
                  <td>${e.wins}</td>
                  <td>${e.win_rate}%</td>
                  <td><strong>${e.xp}</strong></td>
                </tr>
              `).join("") : `<tr><td colspan="8" class="muted" style="text-align:center;padding:24px;">No matches recorded for this game yet. Be the first!</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-lb]").forEach((btn) => {
      btn.onclick = () => { state.lbGameFilter = btn.dataset.lb; renderLeaderboard(); };
    });
    initTiltCards();
  }

  /* ---------- CHALLENGES ---------- */
  async function renderChallenges() {
    const res = await api("/api/challenges");
    const daily = res.challenges.filter((c) => c.period === "daily");
    const weekly = res.challenges.filter((c) => c.period === "weekly");

    const renderGroup = (title, items) => `
      <h2 style="margin:18px 0 12px;">${title}</h2>
      <div class="challenges-grid">
        ${items.map((ch) => `
          <div class="glass-card challenge-card tilt-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span class="neon-chip chip-${esc(ch.accent)}">${ch.period.toUpperCase()}</span>
              <span class="neon-chip chip-teal">+${ch.xp_reward} XP</span>
            </div>
            <h3>${esc(ch.title)}</h3>
            <p class="muted" style="font-size:0.88rem;">${esc(ch.description)}</p>
            <div style="display:flex;justify-content:space-between;font-size:0.82rem;font-weight:700;">
              <span>Progress</span><span>${ch.progress} / ${ch.target}</span>
            </div>
            <div class="xp-bar-track"><div class="xp-bar-fill" style="width:${Math.round((ch.progress / ch.target) * 100)}%"></div></div>
            ${ch.claimed
              ? `<button class="btn btn-secondary btn-sm" disabled><i class="fa-solid fa-check"></i> Claimed</button>`
              : ch.completed
              ? `<button class="btn btn-primary btn-sm claim-ch-btn" data-cid="${esc(ch.id)}"><i class="fa-solid fa-gift"></i> Claim +${ch.xp_reward} XP</button>`
              : `<button class="btn btn-secondary btn-sm" disabled>In Progress</button>`
            }
          </div>
        `).join("")}
      </div>
    `;

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <div class="page-header">
          <div>
            <h1>Daily &amp; Weekly Challenges</h1>
            <p class="muted">Complete goals while playing matches to earn bonus XP and unlock campus badges.</p>
          </div>
        </div>
        ${renderGroup("Daily Missions", daily)}
        ${renderGroup("Weekly Quests", weekly)}
      </div>
    `;

    root.querySelectorAll(".claim-ch-btn").forEach((b) => {
      b.onclick = async () => {
        try {
          const out = await api(`/api/challenges/${b.dataset.cid}/claim`, { method: "POST" });
          state.user = out.user;
          updateNavUser();
          launchConfetti();
          showToast(out.message, "success");
          renderChallenges();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    });
    initTiltCards();
  }

  /* ---------- CONNECTIONS ---------- */
  async function renderConnections() {
    const res = await api("/api/connections");
    const root = document.getElementById("page-root");

    const connBadge = document.getElementById("nav-conn-badge");
    if (res.incoming.length > 0) {
      connBadge.textContent = res.incoming.length;
      connBadge.classList.remove("hidden");
    } else {
      connBadge.classList.add("hidden");
    }

    root.innerHTML = `
      <div class="page-enter">
        <div class="page-header">
          <div>
            <h1>Campus Connections</h1>
            <p class="muted">Mutual opt-in only — contact details are never shared unless both students accept.</p>
          </div>
        </div>

        <div class="dash-2col">
          <div class="glass-card panel-card">
            <h3 style="margin-bottom:14px;">Incoming Requests (${res.incoming.length})</h3>
            <div style="display:flex;flex-direction:column;gap:12px;">
              ${res.incoming.length ? res.incoming.map((c) => `
                <div style="padding:14px;border-radius:14px;background:var(--surface-soft);border:1px solid var(--glass-border);">
                  <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;">
                    <div class="avatar-circle avatar-sm" style="background:${esc(c.peer.avatar_color)}">${esc(c.peer.avatar_emoji)}</div>
                    <div>
                      <strong>${esc(c.peer.full_name)}</strong>
                      <div class="muted" style="font-size:0.8rem;">${esc(c.peer.branch)} • ${esc(c.peer.year)}</div>
                    </div>
                  </div>
                  <p class="muted" style="font-size:0.86rem;margin-bottom:10px;">"${esc(c.note)}"</p>
                  <div style="display:flex;gap:8px;">
                    <button class="btn btn-teal btn-sm conn-resp-btn" data-id="${c.connection_id}" data-dec="accept">Accept</button>
                    <button class="btn btn-danger btn-sm conn-resp-btn" data-id="${c.connection_id}" data-dec="decline">Decline</button>
                  </div>
                </div>
              `).join("") : `<p class="muted">No incoming requests right now.</p>`}
            </div>

            <h3 style="margin:22px 0 12px;">Sent Requests (${res.outgoing.length})</h3>
            <div style="display:flex;flex-direction:column;gap:10px;">
              ${res.outgoing.length ? res.outgoing.map((c) => `
                <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 12px;border-radius:12px;background:var(--surface-soft);">
                  <span>${esc(c.peer.avatar_emoji)} <strong>${esc(c.peer.full_name)}</strong> (${esc(c.peer.branch)})</span>
                  <span class="neon-chip chip-orange">Pending</span>
                </div>
              `).join("") : `<p class="muted">No pending outgoing requests.</p>`}
            </div>
          </div>

          <div class="glass-card panel-card">
            <h3 style="margin-bottom:14px;">Connected Campus Friends (${res.accepted.length})</h3>
            <div style="display:flex;flex-direction:column;gap:12px;">
              ${res.accepted.length ? res.accepted.map((c) => `
                <div style="padding:14px;border-radius:14px;background:var(--surface-soft);border:1px solid rgba(20,184,166,0.35);">
                  <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
                    <div class="avatar-circle avatar-sm" style="background:${esc(c.peer.avatar_color)}">${esc(c.peer.avatar_emoji)}</div>
                    <div>
                      <strong>${esc(c.peer.full_name)}</strong>
                      <div class="muted" style="font-size:0.8rem;">${esc(c.peer.branch)} • ${esc(c.peer.year)} • Lv ${c.peer.level_info.level}</div>
                    </div>
                  </div>
                  <div class="neon-chip chip-teal" style="margin-bottom:6px;"><i class="fa-solid fa-envelope"></i> ${esc(c.peer.email)}</div>
                  ${c.peer.contact_handle ? `<div class="neon-chip chip-purple"><i class="fa-solid fa-at"></i> ${esc(c.peer.contact_handle)}</div>` : ""}
                </div>
              `).join("") : `<p class="muted">Play games and send a connection request after a great match!</p>`}
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll(".conn-resp-btn").forEach((b) => {
      b.onclick = async () => {
        try {
          const out = await api(`/api/connections/${b.dataset.id}/respond`, {
            method: "POST",
            body: JSON.stringify({ decision: b.dataset.dec }),
          });
          if (b.dataset.dec === "accept") launchConfetti();
          showToast(out.message, "success");
          renderConnections();
        } catch (err) {
          showToast(err.message, "error");
        }
      };
    });
  }

  /* ---------- PROFILE ---------- */
  async function renderProfile() {
    const res = await api("/api/profile");
    const u = res.user;
    state.user = u;
    updateNavUser();
    const selectedInts = new Set(u.interests || []);

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="page-enter">
        <div class="page-header">
          <div>
            <h1>Student Profile</h1>
            <p class="muted">${esc(u.email)} • Verified MITS Gwalior Student</p>
          </div>
        </div>

        <div class="dash-2col">
          <form id="profile-form" class="glass-card panel-card">
            <h3 style="margin-bottom:16px;">Personalize Identity</h3>
            <div class="form-row-2">
              <div class="field"><label>Full Name</label><input type="text" id="prof-name" value="${esc(u.full_name)}" required /></div>
              <div class="field"><label>Avatar Emoji</label>
                <select id="prof-emoji">
                  ${["⚡", "🦊", "🐉", "🚀", "🔮", "🎸", "🎨", "🛰️", "🏀", "🌟"].map((e) => `<option value="${e}" ${u.avatar_emoji === e ? "selected" : ""}>${e}</option>`).join("")}
                </select>
              </div>
            </div>
            <div class="form-row-2">
              <div class="field"><label>Branch</label>
                <select id="prof-branch">${res.meta.branches.map((b) => `<option value="${esc(b)}" ${u.branch === b ? "selected" : ""}>${esc(b)}</option>`).join("")}</select>
              </div>
              <div class="field"><label>Year</label>
                <select id="prof-year">${res.meta.years.map((y) => `<option value="${esc(y)}" ${u.year === y ? "selected" : ""}>${esc(y)}</option>`).join("")}</select>
              </div>
            </div>
            <div class="field"><label>Campus Bio</label><textarea id="prof-bio" rows="2" placeholder="Tell campus peers what you build or play...">${esc(u.bio)}</textarea></div>
            <div class="field">
              <label>Private Contact Handle (shared ONLY with accepted connections)</label>
              <input type="text" id="prof-contact" value="${esc(u.contact_handle)}" placeholder="e.g. ig: @yourhandle | dc: yourtag" />
            </div>
            <div class="field">
              <label>Interests (up to 6 — used for Interest Matchmaking)</label>
              <div id="prof-interests" class="interest-picker">
                ${res.meta.interests.map((it) => `<button type="button" class="interest-tag ${selectedInts.has(it) ? "selected" : ""}" data-int="${esc(it)}">${esc(it)}</button>`).join("")}
              </div>
            </div>
            <button type="submit" class="btn btn-primary btn-full">Save Profile</button>
          </form>

          <div style="display:flex;flex-direction:column;gap:20px;">
            <div class="glass-card panel-card">
              <h3 style="margin-bottom:14px;">Performance Snapshot</h3>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
                <div style="padding:12px;border-radius:12px;background:var(--surface-soft);"><div class="muted" style="font-size:0.78rem;">Total XP</div><div style="font-size:1.4rem;font-weight:800;">${u.xp}</div></div>
                <div style="padding:12px;border-radius:12px;background:var(--surface-soft);"><div class="muted" style="font-size:0.78rem;">Win Rate</div><div style="font-size:1.4rem;font-weight:800;">${u.win_rate}%</div></div>
                <div style="padding:12px;border-radius:12px;background:var(--surface-soft);"><div class="muted" style="font-size:0.78rem;">Games Played</div><div style="font-size:1.4rem;font-weight:800;">${u.games_played}</div></div>
                <div style="padding:12px;border-radius:12px;background:var(--surface-soft);"><div class="muted" style="font-size:0.78rem;">Wins / Draws</div><div style="font-size:1.4rem;font-weight:800;">${u.wins} / ${u.draws}</div></div>
              </div>
            </div>

            <div class="glass-card panel-card">
              <h3 style="margin-bottom:14px;">Badges &amp; Achievements</h3>
              <div class="badges-grid">
                ${res.badges.map((b) => `
                  <div class="glass-card badge-card ${b.earned ? "" : "locked"}">
                    <div class="game-icon-box accent-${esc(b.accent)}" style="width:42px;height:42px;font-size:1rem;"><i class="fa-solid ${esc(b.icon)}"></i></div>
                    <div>
                      <div style="font-weight:700;font-size:0.9rem;">${esc(b.name)}</div>
                      <div class="muted" style="font-size:0.76rem;">${esc(b.description)}</div>
                    </div>
                  </div>
                `).join("")}
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    root.querySelectorAll("#prof-interests .interest-tag").forEach((btn) => {
      btn.onclick = () => {
        const val = btn.dataset.int;
        if (selectedInts.has(val)) { selectedInts.delete(val); btn.classList.remove("selected"); }
        else if (selectedInts.size < 6) { selectedInts.add(val); btn.classList.add("selected"); }
        else showToast("Max 6 interests.", "info");
      };
    });

    document.getElementById("profile-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const out = await api("/api/profile", {
          method: "PUT",
          body: JSON.stringify({
            full_name: document.getElementById("prof-name").value.trim(),
            avatar_emoji: document.getElementById("prof-emoji").value,
            branch: document.getElementById("prof-branch").value,
            year: document.getElementById("prof-year").value,
            bio: document.getElementById("prof-bio").value.trim(),
            contact_handle: document.getElementById("prof-contact").value.trim(),
            interests: Array.from(selectedInts),
          }),
        });
        state.user = out.user;
        updateNavUser();
        showToast(out.message, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    };
  }

  /* ---------- BOOTSTRAP ---------- */
  document.addEventListener("DOMContentLoaded", async () => {
    await initAuthUI();

    document.querySelectorAll("[data-nav]").forEach((btn) => {
      btn.addEventListener("click", () => navigate(btn.dataset.nav));
    });

    document.getElementById("logout-btn").onclick = async () => {
      await api("/api/auth/logout", { method: "POST" }).catch(() => {});
      logoutLocal();
      showToast("Logged out of PlayShuffle.", "info");
    };

    document.getElementById("close-howto-btn").onclick = () => {
      document.getElementById("howto-modal").classList.add("hidden");
    };

    if (state.token) {
      try {
        const me = await api("/api/auth/me");
        state.user = me.user;
        showAppShell();
        navigate("home");
        return;
      } catch {
        logoutLocal();
      }
    } else {
      showAuthView();
    }
  });
})();
