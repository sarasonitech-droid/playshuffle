# PlayShuffle — MITS Gwalior Campus Gaming & Connection Portal

> **Shuffle the game. Meet someone new.**

PlayShuffle is an exclusive, vibrant, gamified 1v1 campus gaming and social discovery portal built for **Madhav Institute of Technology & Science (MITS), Gwalior** students. Match randomly or by shared interests, duel across 10 interactive games, climb overall and per-game leaderboards, unlock badges, complete daily/weekly challenges, and optionally connect with peers under strict mutual-consent privacy.

## Features
- **Exclusive `@mitsgwl.ac.in` Auth & OTP:** Domain-restricted registration, 6-digit email OTP activation (via SMTP or built-in local relay preview), and JWT session protection (`PyJWT`).
- **Smart Conflict-Free Matchmaking:** Random campus shuffle or Interest-based pairing with animated radar search and live human-to-human queue matching (with instant seeded MITS peer matching when testing solo).
- **10 Interactive 1v1 Mini-Games (with built-in How-to-Play guides):**
  1. **Chess Blitz** — Full legal chess (castling, en passant, promotion, 3-minute clocks).
  2. **Battleship** — 8×8 fleet setup (manual or auto-deploy) and salvo radar combat.
  3. **Wordle Duel** — Head-to-head 5-letter word race with live opponent tile grid.
  4. **Draw & Guess** — Neon HTML5 canvas with brush palette, sizes, undo, clear, and live guessing.
  5. **Quiz Arena** — 60-question bank tracked per student so questions never repeat.
  6. **Code Output Predictor** — 45 Python, JavaScript, C, C++, and SQL snippets with non-repeat tracking and explanations.
  7. **Typing Race** — Live WPM, accuracy %, and head-to-head progress bars.
  8. **Connect Four** — 7×6 neon disc drop with 4-in-a-row detection.
  9. **24 Game** — Best-of-3 mental math puzzle using 4 dealt numbers exactly once.
  10. **Vibe Check** — 3 "This or That" dilemmas + "Two Truths & a Lie" icebreaker.
- **Gamification & Social:** XP, levels, badges, daily & weekly challenges, overall & per-game leaderboards, dark/light themes, confetti wins, and consent-first post-game connections (contact handles/emails stay private until accepted).

## Tech Stack
- **Frontend:** HTML5, CSS3 (Glassmorphism + Neon Accents + 3D Tilt), Vanilla Modular JavaScript
- **Backend:** Python 3.12, Flask, Gunicorn
- **Database:** SQLite (auto-created and seeded on first run)
- **Auth:** `PyJWT` + `python-dotenv`

## Local Setup

1. **Clone & enter the project directory:**
   ```bash
   git clone <your-github-repo-url>
   cd playshuffle
   ```

2. **Create a virtual environment & install dependencies:**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set a strong `PLAYSHUFFLE_JWT_SECRET` (and optional SMTP credentials if you want real campus email delivery).

4. **Run locally:**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in Chrome.
   - **Demo Login:** Click **"Use Aarav Sharma (CSE, 3rd Yr)"** (`aarav.sharma@mitsgwl.ac.in` / `PlayShuffle@2026`), or sign up with any `@mitsgwl.ac.in` email and use the local OTP preview banner.

## Deploying on GitHub & Render

1. **Push to GitHub:**
   ```bash
   git init
   git add .
   git commit -m "Initial PlayShuffle MITS Gwalior release"
   git branch -M main
   git remote add origin https://github.com/<your-username>/playshuffle.git
   git push -u origin main
   ```
   *(`.gitignore` ensures `.env`, `.venv`, `__pycache__/`, `data/`, and `*.db` are never committed.)*

2. **Create a Web Service on Render:**
   - Go to [Render Dashboard](https://dashboard.render.com/) -> **New +** -> **Web Service**.
   - Connect your GitHub repository.
   - **Environment:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
   - **Environment Variables:**
     - `PLAYSHUFFLE_JWT_SECRET` = `<long random secret string>`
     - `PLAYSHUFFLE_DB` = `data/playshuffle.db` *(or `/var/data/playshuffle.db` if you attach a Render Persistent Disk at `/var/data`)*
     - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` *(optional, for real email OTP delivery)*
   - *(Render automatically injects `PORT` for Gunicorn.)*
