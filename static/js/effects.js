/* PlayShuffle Visual Effects: Floating Neon Particles, Confetti, 3D Tilt, Theme & Toasts */

window.esc = function (str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
};

window.showToast = function (message, type = "info") {
  const container = document.getElementById("toast-container");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateX(20px)";
    el.style.transition = "all 0.25s ease";
    setTimeout(() => el.remove(), 260);
  }, 3600);
};

/* Theme Toggle */
(function initTheme() {
  const saved = localStorage.getItem("ps_theme") || "dark";
  document.documentElement.setAttribute("data-theme", saved);

  function syncIcons(theme) {
    document.querySelectorAll(".theme-toggle-btn i").forEach((icon) => {
      icon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    syncIcons(saved);
    document.querySelectorAll(".theme-toggle-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cur = document.documentElement.getAttribute("data-theme") || "dark";
        const next = cur === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("ps_theme", next);
        syncIcons(next);
      });
    });
  });
})();

/* Floating Neon Particles */
(function initParticles() {
  const canvas = document.getElementById("particles-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const colors = ["#a855f7", "#14b8a6", "#ec4899", "#f97316"];
  let particles = [];

  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  resize();
  window.addEventListener("resize", resize);

  const count = Math.min(48, Math.max(20, Math.floor(window.innerWidth / 32)));
  for (let i = 0; i < count; i++) {
    particles.push({
      x: Math.random() * canvas.width,
      y: Math.random() * canvas.height,
      r: 1.4 + Math.random() * 2.6,
      vx: (Math.random() - 0.5) * 0.38,
      vy: (Math.random() - 0.5) * 0.38,
      color: colors[i % colors.length],
      alpha: 0.22 + Math.random() * 0.38,
    });
  }

  function step() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (const p of particles) {
      p.x += p.vx;
      p.y += p.vy;
      if (p.x < 0) p.x = canvas.width;
      if (p.x > canvas.width) p.x = 0;
      if (p.y < 0) p.y = canvas.height;
      if (p.y > canvas.height) p.y = 0;

      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = p.color;
      ctx.globalAlpha = p.alpha;
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
})();

/* Confetti Burst */
window.launchConfetti = function () {
  const canvas = document.getElementById("confetti-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;

  const palette = ["#a855f7", "#14b8a6", "#ec4899", "#f97316", "#facc15", "#38bdf8"];
  const pieces = [];
  for (let i = 0; i < 130; i++) {
    pieces.push({
      x: canvas.width * (0.2 + Math.random() * 0.6),
      y: canvas.height * 0.28,
      vx: (Math.random() - 0.5) * 14,
      vy: -6 - Math.random() * 11,
      w: 6 + Math.random() * 6,
      h: 4 + Math.random() * 5,
      rot: Math.random() * Math.PI * 2,
      vrot: (Math.random() - 0.5) * 0.25,
      color: palette[i % palette.length],
      life: 1.0,
    });
  }

  function frame() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    let alive = false;
    for (const p of pieces) {
      p.vy += 0.34;
      p.x += p.vx;
      p.y += p.vy;
      p.rot += p.vrot;
      p.life -= 0.0085;
      if (p.life > 0 && p.y < canvas.height + 30) {
        alive = true;
        ctx.save();
        ctx.globalAlpha = Math.max(0, p.life);
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.color;
        ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
        ctx.restore();
      }
    }
    if (alive) {
      requestAnimationFrame(frame);
    } else {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
  }
  requestAnimationFrame(frame);
};

/* 3D Hover Tilt */
window.initTiltCards = function () {
  if (window.matchMedia("(pointer: coarse)").matches) return;
  document.querySelectorAll(".tilt-card").forEach((card) => {
    if (card.dataset.tiltBound) return;
    card.dataset.tiltBound = "1";
    card.addEventListener("mousemove", (e) => {
      const rect = card.getBoundingClientRect();
      const x = (e.clientX - rect.left) / rect.width - 0.5;
      const y = (e.clientY - rect.top) / rect.height - 0.5;
      card.style.transform = `perspective(900px) rotateX(${(-y * 6).toFixed(2)}deg) rotateY(${(x * 6).toFixed(2)}deg) translateY(-3px)`;
    });
    card.addEventListener("mouseleave", () => {
      card.style.transform = "";
    });
  });
};

/* Offline Icon Fallback when external Font Awesome CDN is blocked/offline */
(function initOfflineIconFallback() {
  const ICON_FALLBACKS = {
    "fa-moon": "🌙", "fa-sun": "☀️", "fa-right-from-bracket": "↪", "fa-house": "🏠",
    "fa-gamepad": "🎮", "fa-ranking-star": "🏆", "fa-bullseye": "🎯", "fa-user-group": "👥",
    "fa-id-card": "🪪", "fa-bolt": "⚡", "fa-trophy": "🏆", "fa-chart-line": "📈",
    "fa-award": "🏅", "fa-shuffle": "🔀", "fa-dice": "🎲", "fa-sparkles": "✨",
    "fa-crown": "👑", "fa-book-open": "📖", "fa-play": "▶", "fa-clock": "⏱",
    "fa-chess-knight": "♞", "fa-ship": "🚢", "fa-spell-check": "🔤", "fa-palette": "🎨",
    "fa-terminal": "💻", "fa-keyboard": "⌨", "fa-circle-dot": "🔴", "fa-calculator": "🧮",
    "fa-masks-theater": "🎭", "fa-shield-halved": "🛡", "fa-user-check": "🤝",
    "fa-envelope": "✉", "fa-lock": "🔒", "fa-arrow-right": "→", "fa-paper-plane": "📨",
    "fa-envelope-circle-check": "📩", "fa-check-double": "✔", "fa-xmark": "✕",
    "fa-circle-question": "?", "fa-rotate": "↻", "fa-rotate-left": "↶", "fa-trash": "🗑",
    "fa-wand-magic-sparkles": "🪄", "fa-anchor": "⚓", "fa-gift": "🎁", "fa-check": "✓",
    "fa-at": "@", "fa-inbox": "📥", "fa-fire": "🔥", "fa-shapes": "❖", "fa-code": "</>",
    "fa-rocket": "🚀", "fa-grid-2": "⊞"
  };

  function applyFallback() {
    const testEl = document.createElement("i");
    testEl.className = "fa-solid fa-bolt";
    testEl.style.position = "absolute";
    testEl.style.visibility = "hidden";
    document.body.appendChild(testEl);
    const fontFamily = getComputedStyle(testEl).fontFamily || "";
    const width = testEl.getBoundingClientRect().width;
    testEl.remove();
    if (fontFamily.toLowerCase().includes("font awesome") && width > 2) return;

    document.querySelectorAll("i[class*='fa-']").forEach((el) => {
      if (el.dataset.fbApplied) return;
      for (const cls of el.classList) {
        if (ICON_FALLBACKS[cls]) {
          el.textContent = ICON_FALLBACKS[cls];
          el.style.fontStyle = "normal";
          el.dataset.fbApplied = "1";
          break;
        }
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setTimeout(applyFallback, 450);
    const obs = new MutationObserver(() => applyFallback());
    obs.observe(document.body, { childList: true, subtree: true });
  });
})();
