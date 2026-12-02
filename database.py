"""SQLite database schema, helpers, gamification engine, and seed data for PlayShuffle."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash

from config import DB_PATH
from game_data import GAME_CATALOG


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def week_key() -> str:
    now = datetime.now(timezone.utc)
    iso = now.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def xp_to_level_info(xp: int) -> dict:
    """Compute level, title, and progress bar bounds from total XP."""
    level = 1
    threshold = 0
    step = 120
    while xp >= threshold + step:
        threshold += step
        level += 1
        step = int(120 + (level - 1) * 45)
    titles = [
        "Freshman Spark",
        "Campus Challenger",
        "Neon Tactician",
        "Arena Strategist",
        "MITS Maverick",
        "Grand Shuffler",
        "Legend of Gwalior",
    ]
    title = titles[min(level - 1, len(titles) - 1)]
    current_in_level = xp - threshold
    pct = min(100, round((current_in_level / step) * 100)) if step else 100
    return {
        "level": level,
        "title": title,
        "xp": xp,
        "level_floor": threshold,
        "level_ceil": threshold + step,
        "progress_xp": current_in_level,
        "needed_xp": step,
        "progress_pct": pct,
    }


BADGES_CATALOG = [
    {
        "id": "first_shuffle",
        "name": "First Shuffle",
        "description": "Complete your very first PlayShuffle match.",
        "icon": "fa-dice",
        "accent": "teal",
    },
    {
        "id": "first_win",
        "name": "Taste of Victory",
        "description": "Win your first 1v1 campus duel.",
        "icon": "fa-trophy",
        "accent": "orange",
    },
    {
        "id": "hat_trick",
        "name": "Hot Streak",
        "description": "Win 3 matches across PlayShuffle.",
        "icon": "fa-fire",
        "accent": "pink",
    },
    {
        "id": "polymath",
        "name": "Campus Polymath",
        "description": "Play at least 5 different mini-games.",
        "icon": "fa-shapes",
        "accent": "purple",
    },
    {
        "id": "all_rounder",
        "name": "Decathlon Star",
        "description": "Try all 10 PlayShuffle mini-games at least once.",
        "icon": "fa-crown",
        "accent": "orange",
    },
    {
        "id": "code_ninja",
        "name": "Syntax Whisperer",
        "description": "Win a Code Output Predictor or Quiz Arena match.",
        "icon": "fa-code",
        "accent": "teal",
    },
    {
        "id": "social_spark",
        "name": "Social Spark",
        "description": "Make your first mutual MITS connection.",
        "icon": "fa-user-group",
        "accent": "pink",
    },
    {
        "id": "xp_500",
        "name": "Neon Climber",
        "description": "Reach 500 total XP on PlayShuffle.",
        "icon": "fa-rocket",
        "accent": "purple",
    },
]

CHALLENGES_CATALOG = [
    {
        "id": "daily_play_2",
        "period": "daily",
        "title": "Daily Warmup",
        "description": "Play 2 matches in any game today.",
        "metric": "matches_played",
        "target": 2,
        "xp_reward": 60,
        "accent": "teal",
    },
    {
        "id": "daily_win_1",
        "period": "daily",
        "title": "Daily Victor",
        "description": "Win at least 1 match today.",
        "metric": "matches_won",
        "target": 1,
        "xp_reward": 80,
        "accent": "orange",
    },
    {
        "id": "daily_brain",
        "period": "daily",
        "title": "Sharp Mind",
        "description": "Play Quiz Arena, Code Output, or 24 Game today.",
        "metric": "brain_played",
        "target": 1,
        "xp_reward": 55,
        "accent": "purple",
    },
    {
        "id": "weekly_explorer",
        "period": "weekly",
        "title": "Game Hopper",
        "description": "Play 5 matches this week across campus.",
        "metric": "matches_played",
        "target": 5,
        "xp_reward": 180,
        "accent": "pink",
    },
    {
        "id": "weekly_champion",
        "period": "weekly",
        "title": "Weekly Dominator",
        "description": "Win 3 duels this week.",
        "metric": "matches_won",
        "target": 3,
        "xp_reward": 240,
        "accent": "orange",
    },
    {
        "id": "weekly_social",
        "period": "weekly",
        "title": "Meet Someone New",
        "description": "Play a Vibe Check or send a post-game connection request this week.",
        "metric": "social_actions",
        "target": 1,
        "xp_reward": 120,
        "accent": "teal",
    },
]


def init_db():
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                branch TEXT NOT NULL DEFAULT 'CSE',
                year TEXT NOT NULL DEFAULT '2nd Year',
                bio TEXT NOT NULL DEFAULT '',
                interests_json TEXT NOT NULL DEFAULT '[]',
                avatar_emoji TEXT NOT NULL DEFAULT '⚡',
                avatar_color TEXT NOT NULL DEFAULT '#7c3aed',
                contact_handle TEXT NOT NULL DEFAULT '',
                xp INTEGER NOT NULL DEFAULT 0,
                games_played INTEGER NOT NULL DEFAULT 0,
                wins INTEGER NOT NULL DEFAULT 0,
                losses INTEGER NOT NULL DEFAULT 0,
                draws INTEGER NOT NULL DEFAULT 0,
                is_verified INTEGER NOT NULL DEFAULT 0,
                is_bot INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS otp_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                code TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS matchmaking_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                mode TEXT NOT NULL DEFAULT 'random',
                game_id TEXT NOT NULL DEFAULT 'any',
                status TEXT NOT NULL DEFAULT 'waiting',
                matched_match_id INTEGER,
                joined_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id TEXT NOT NULL,
                match_mode TEXT NOT NULL DEFAULT 'random',
                shared_interests_json TEXT NOT NULL DEFAULT '[]',
                player1_id INTEGER NOT NULL,
                player2_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                winner_id INTEGER,
                is_draw INTEGER NOT NULL DEFAULT 0,
                state_json TEXT NOT NULL,
                xp_awarded INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(player1_id) REFERENCES users(id),
                FOREIGN KEY(player2_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS user_game_stats (
                user_id INTEGER NOT NULL,
                game_id TEXT NOT NULL,
                played INTEGER NOT NULL DEFAULT 0,
                wins INTEGER NOT NULL DEFAULT 0,
                losses INTEGER NOT NULL DEFAULT 0,
                draws INTEGER NOT NULL DEFAULT 0,
                xp INTEGER NOT NULL DEFAULT 0,
                best_score INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, game_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_seen_items (
                user_id INTEGER NOT NULL,
                bank_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                seen_at TEXT NOT NULL,
                PRIMARY KEY (user_id, bank_type, item_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_badges (
                user_id INTEGER NOT NULL,
                badge_id TEXT NOT NULL,
                earned_at TEXT NOT NULL,
                PRIMARY KEY (user_id, badge_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_challenges (
                user_id INTEGER NOT NULL,
                challenge_id TEXT NOT NULL,
                period_key TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                claimed INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, challenge_id, period_key),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_user_id INTEGER NOT NULL,
                to_user_id INTEGER NOT NULL,
                match_id INTEGER,
                note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(from_user_id, to_user_id),
                FOREIGN KEY(from_user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(to_user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
    seed_if_empty()


def _increment_challenge(conn, user_id: int, metric: str, delta: int = 1):
    d_key = today_key()
    w_key = week_key()
    now = utc_now_iso()
    for ch in CHALLENGES_CATALOG:
        if ch["metric"] != metric:
            continue
        p_key = d_key if ch["period"] == "daily" else w_key
        row = conn.execute(
            "SELECT progress FROM user_challenges WHERE user_id=? AND challenge_id=? AND period_key=?",
            (user_id, ch["id"], p_key),
        ).fetchone()
        if row:
            new_prog = min(ch["target"], row["progress"] + delta)
            conn.execute(
                "UPDATE user_challenges SET progress=?, updated_at=? WHERE user_id=? AND challenge_id=? AND period_key=?",
                (new_prog, now, user_id, ch["id"], p_key),
            )
        else:
            conn.execute(
                "INSERT INTO user_challenges (user_id, challenge_id, period_key, progress, claimed, updated_at) VALUES (?, ?, ?, ?, 0, ?)",
                (user_id, ch["id"], p_key, min(ch["target"], delta), now),
            )


def evaluate_and_award_badges(conn, user_id: int) -> list[dict]:
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        return []
    existing = {
        r["badge_id"]
        for r in conn.execute(
            "SELECT badge_id FROM user_badges WHERE user_id=?", (user_id,)
        ).fetchall()
    }
    distinct_games = conn.execute(
        "SELECT COUNT(*) AS c FROM user_game_stats WHERE user_id=? AND played > 0",
        (user_id,),
    ).fetchone()["c"]
    brain_wins = conn.execute(
        "SELECT COALESCE(SUM(wins), 0) AS w FROM user_game_stats WHERE user_id=? AND game_id IN ('quiz', 'code_output')",
        (user_id,),
    ).fetchone()["w"]
    conn_count = conn.execute(
        "SELECT COUNT(*) AS c FROM connections WHERE (from_user_id=? OR to_user_id=?) AND status='accepted'",
        (user_id, user_id),
    ).fetchone()["c"]

    checks = {
        "first_shuffle": user["games_played"] >= 1,
        "first_win": user["wins"] >= 1,
        "hat_trick": user["wins"] >= 3,
        "polymath": distinct_games >= 5,
        "all_rounder": distinct_games >= 10,
        "code_ninja": brain_wins >= 1,
        "social_spark": conn_count >= 1,
        "xp_500": user["xp"] >= 500,
    }
    now = utc_now_iso()
    newly_earned = []
    badge_map = {b["id"]: b for b in BADGES_CATALOG}
    for bid, passed in checks.items():
        if passed and bid not in existing:
            conn.execute(
                "INSERT OR IGNORE INTO user_badges (user_id, badge_id, earned_at) VALUES (?, ?, ?)",
                (user_id, bid, now),
            )
            newly_earned.append(badge_map[bid])
    return newly_earned


def finalize_match_rewards(conn, match_row) -> dict:
    """Award XP, update per-game stats, update challenges and badges once per completed match."""
    if match_row["xp_awarded"]:
        return {}
    game_id = match_row["game_id"]
    game_meta = next((g for g in GAME_CATALOG if g["id"] == game_id), None)
    xp_win = game_meta["xp_win"] if game_meta else 75
    xp_play = game_meta["xp_play"] if game_meta else 25

    p1 = match_row["player1_id"]
    p2 = match_row["player2_id"]
    winner_id = match_row["winner_id"]
    is_draw = bool(match_row["is_draw"])

    rewards = {}
    for uid in (p1, p2):
        won = (not is_draw) and (winner_id == uid)
        lost = (not is_draw) and (winner_id is not None) and (winner_id != uid)
        gained_xp = xp_win if won else (int((xp_win + xp_play) / 2) if is_draw else xp_play)

        old_user = conn.execute("SELECT xp FROM users WHERE id=?", (uid,)).fetchone()
        old_lvl = xp_to_level_info(old_user["xp"])["level"] if old_user else 1

        conn.execute(
            """
            UPDATE users
            SET xp = xp + ?,
                games_played = games_played + 1,
                wins = wins + ?,
                losses = losses + ?,
                draws = draws + ?
            WHERE id = ?
            """,
            (gained_xp, 1 if won else 0, 1 if lost else 0, 1 if is_draw else 0, uid),
        )
        conn.execute(
            """
            INSERT INTO user_game_stats (user_id, game_id, played, wins, losses, draws, xp, best_score)
            VALUES (?, ?, 1, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, game_id) DO UPDATE SET
                played = played + 1,
                wins = wins + excluded.wins,
                losses = losses + excluded.losses,
                draws = draws + excluded.draws,
                xp = xp + excluded.xp
            """,
            (uid, game_id, 1 if won else 0, 1 if lost else 0, 1 if is_draw else 0, gained_xp, gained_xp),
        )
        _increment_challenge(conn, uid, "matches_played", 1)
        if won:
            _increment_challenge(conn, uid, "matches_won", 1)
        if game_id in ("quiz", "code_output", "game24"):
            _increment_challenge(conn, uid, "brain_played", 1)
        if game_id == "vibe_check":
            _increment_challenge(conn, uid, "social_actions", 1)

        new_badges = evaluate_and_award_badges(conn, uid)
        new_user = conn.execute("SELECT xp FROM users WHERE id=?", (uid,)).fetchone()
        new_lvl = xp_to_level_info(new_user["xp"])["level"] if new_user else old_lvl
        rewards[str(uid)] = {
            "xp_gained": gained_xp,
            "new_badges": new_badges,
            "leveled_up": new_lvl > old_lvl,
            "new_level": new_lvl,
        }

    conn.execute("UPDATE matches SET xp_awarded = 1 WHERE id = ?", (match_row["id"],))
    return rewards


def pick_unseen_items(conn, user_ids: list[int], bank_type: str, pool: list[dict], count: int) -> list[dict]:
    """Select `count` items never seen before by the given student(s), resetting only if exhausted."""
    placeholders = ",".join("?" for _ in user_ids)
    rows = conn.execute(
        f"SELECT DISTINCT item_id FROM user_seen_items WHERE bank_type=? AND user_id IN ({placeholders})",
        (bank_type, *user_ids),
    ).fetchall()
    seen = {r["item_id"] for r in rows}
    unseen = [item for item in pool if item["id"] not in seen]

    if len(unseen) < count:
        # Reset seen history for these users if they've completed the entire bank
        for uid in user_ids:
            conn.execute(
                "DELETE FROM user_seen_items WHERE user_id=? AND bank_type=?",
                (uid, bank_type),
            )
        # Prefer items not in `seen` first, then top up from remaining
        remaining = [item for item in pool if item["id"] in seen]
        import random
        random.shuffle(unseen)
        random.shuffle(remaining)
        chosen = (unseen + remaining)[:count]
    else:
        import random
        chosen = random.sample(unseen, count)

    now = utc_now_iso()
    for uid in user_ids:
        for item in chosen:
            conn.execute(
                "INSERT OR IGNORE INTO user_seen_items (user_id, bank_type, item_id, seen_at) VALUES (?, ?, ?, ?)",
                (uid, bank_type, item["id"], now),
            )
    return chosen


def seed_if_empty():
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if count > 0:
            return

        now = utc_now_iso()
        demo_pw = generate_password_hash("PlayShuffle@2026")
        peer_pw = generate_password_hash("CampusPeer#2026")

        seeded_students = [
            ("aarav.sharma@mitsgwl.ac.in", demo_pw, "Aarav Sharma", "CSE", "3rd Year", "Full-stack tinkerer, blitz chess nerd & MITS canteen chai connoisseur.", ["AI & ML", "Chess", "Web Dev", "Competitive Coding"], "⚡", "#7c3aed", "ig: @aarav.mits | dc: aarav#404", 460, 9, 6, 2, 1, 0),
            ("ananya.verma@mitsgwl.ac.in", peer_pw, "Ananya Verma", "AI & DS", "3rd Year", "Training neural nets by day, sketching & crushing Wordle duels by night.", ["AI & ML", "Design & UI/UX", "Photography", "Debate & Quiz"], "🦊", "#ec4899", "ig: @ananya.ai", 720, 14, 10, 3, 1, 1),
            ("rohan.tiwari@mitsgwl.ac.in", peer_pw, "Rohan Tiwari", "IT", "4th Year", "CP enthusiast, Linux ricer, and unbeatable at Code Output Predictor.", ["Competitive Coding", "Cybersecurity", "Gaming & Esports", "Chess"], "🐉", "#14b8a6", "dc: rohan_it", 890, 17, 13, 3, 1, 1),
            ("diya.kulkarni@mitsgwl.ac.in", peer_pw, "Diya Kulkarni", "ECE", "2nd Year", "Embedded systems, robotics club lead, and undefeated Connect Four tactician.", ["Robotics & IoT", "Music & Jamming", "Anime & Sci-Fi", "Chess"], "🛰️", "#f97316", "ig: @diya.bots", 615, 12, 8, 3, 1, 1),
            ("kabir.mehta@mitsgwl.ac.in", peer_pw, "Kabir Mehta", "CSE (IoT)", "2nd Year", "110 WPM mechanical keyboard addict & indie guitarist near lawn 2.", ["Web Dev", "Music & Jamming", "Gaming & Esports", "Startups & Finance"], "🎸", "#8b5cf6", "dc: kabir_keys", 540, 11, 7, 4, 0, 1),
            ("sneha.patel@mitsgwl.ac.in", peer_pw, "Sneha Patel", "CSE", "4th Year", "Open-source contributor & campus quiz master. Always down for 24 Game!", ["AI & ML", "Debate & Quiz", "Web Dev", "Design & UI/UX"], "🌟", "#06b6d4", "ig: @sneha.dev", 810, 15, 11, 3, 1, 1),
            ("vikram.singh@mitsgwl.ac.in", peer_pw, "Vikram Singh", "ME", "3rd Year", "CAD builder, basketball forward & stealth Battleship commander.", ["Basketball & Sports", "Robotics & IoT", "Startups & Finance", "Photography"], "🏀", "#f59e0b", "ig: @vikram_hoops", 410, 9, 5, 4, 0, 1),
            ("meera.joshi@mitsgwl.ac.in", peer_pw, "Meera Joshi", "Architecture", "3rd Year", "Sketching Gwalior heritage & winning Draw & Guess rounds in 8 seconds.", ["Design & UI/UX", "Photography", "Anime & Sci-Fi", "Music & Jamming"], "🎨", "#ec4899", "ig: @meera.arch", 585, 11, 8, 2, 1, 1),
            ("arjun.nair@mitsgwl.ac.in", peer_pw, "Arjun Nair", "EE", "1st Year", "Freshman exploring hackathons, puzzle math, and late-night campus vibes.", ["Competitive Coding", "Gaming & Esports", "Anime & Sci-Fi", "Debate & Quiz"], "🚀", "#14b8a6", "dc: arjun_ee", 290, 6, 4, 2, 0, 1),
            ("ishita.dubey@mitsgwl.ac.in", peer_pw, "Ishita Dubey", "IT", "2nd Year", "CTF player & UI animator. Come test your wits in Quiz Arena!", ["Cybersecurity", "Web Dev", "Design & UI/UX", "Chess"], "🔮", "#a855f7", "dc: ishita_sec", 650, 13, 9, 3, 1, 1),
        ]

        user_ids = []
        for s in seeded_students:
            cur = conn.execute(
                """
                INSERT INTO users (
                    email, password_hash, full_name, branch, year, bio,
                    interests_json, avatar_emoji, avatar_color, contact_handle,
                    xp, games_played, wins, losses, draws, is_verified, is_bot, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (s[0], s[1], s[2], s[3], s[4], s[5], json.dumps(s[6]), s[7], s[8], s[9], s[10], s[11], s[12], s[13], s[14], s[15], now),
            )
            user_ids.append(cur.lastrowid)

        # Populate per-game stats so game-wise leaderboards look rich right away
        sample_dist = [
            (0, "chess", 4, 3, 1, 0, 210),
            (0, "quiz", 3, 2, 1, 0, 150),
            (0, "wordle", 2, 1, 0, 1, 100),
            (1, "wordle", 5, 4, 1, 0, 290),
            (1, "draw_guess", 5, 4, 1, 0, 260),
            (1, "vibe_check", 4, 2, 1, 1, 170),
            (2, "code_output", 7, 6, 1, 0, 480),
            (2, "chess", 6, 4, 1, 1, 260),
            (2, "typing", 4, 3, 1, 0, 150),
            (3, "connect4", 6, 5, 1, 0, 340),
            (3, "battleship", 4, 2, 2, 0, 175),
            (3, "game24", 2, 1, 0, 1, 100),
            (4, "typing", 6, 5, 1, 0, 310),
            (4, "vibe_check", 5, 2, 3, 0, 230),
            (5, "quiz", 6, 5, 1, 0, 360),
            (5, "game24", 5, 4, 1, 0, 290),
            (5, "code_output", 4, 2, 1, 1, 160),
            (6, "battleship", 5, 3, 2, 0, 240),
            (6, "connect4", 4, 2, 2, 0, 170),
            (7, "draw_guess", 6, 5, 1, 0, 355),
            (7, "wordle", 5, 3, 1, 1, 230),
            (8, "game24", 3, 2, 1, 0, 150),
            (8, "quiz", 3, 2, 1, 0, 140),
            (9, "code_output", 5, 4, 1, 0, 310),
            (9, "chess", 4, 3, 1, 0, 200),
            (9, "quiz", 4, 2, 1, 1, 140),
        ]
        for idx, gid, played, wins, losses, draws, gxp in sample_dist:
            conn.execute(
                """
                INSERT INTO user_game_stats (user_id, game_id, played, wins, losses, draws, xp, best_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_ids[idx], gid, played, wins, losses, draws, gxp, gxp),
            )

        # Seed a connection & a pending connection for Aarav so Connections page shines immediately
        conn.execute(
            "INSERT INTO connections (from_user_id, to_user_id, note, status, created_at, updated_at) VALUES (?, ?, ?, 'accepted', ?, ?)",
            (user_ids[0], user_ids[1], "Great Wordle duel! Let's team up for the upcoming hackathon.", now, now),
        )
        conn.execute(
            "INSERT INTO connections (from_user_id, to_user_id, note, status, created_at, updated_at) VALUES (?, ?, ?, 'pending', ?, ?)",
            (user_ids[5], user_ids[0], "Your Quiz Arena speed is crazy! Down for a rematch?", now, now),
        )

        # Seed earned badges for seeded users
        for uid in user_ids:
            evaluate_and_award_badges(conn, uid)
