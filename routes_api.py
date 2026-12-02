"""API routes for Dashboard, Games Catalog, Leaderboard, Challenges, Profile, and Connections."""

import json
from flask import Blueprint, g, jsonify, request

from auth import jwt_required, serialize_user_private, serialize_user_public
from config import BRANCH_OPTIONS, INTEREST_CATALOG, YEAR_OPTIONS
from database import (
    BADGES_CATALOG,
    CHALLENGES_CATALOG,
    _increment_challenge,
    evaluate_and_award_badges,
    get_db,
    today_key,
    utc_now_iso,
    week_key,
    xp_to_level_info,
)
from game_data import GAME_CATALOG

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _build_challenges_for_user(conn, uid: int) -> list[dict]:
    d_key, w_key = today_key(), week_key()
    rows = conn.execute(
        "SELECT * FROM user_challenges WHERE user_id = ? AND period_key IN (?, ?)",
        (uid, d_key, w_key),
    ).fetchall()
    prog_map = {(r["challenge_id"], r["period_key"]): dict(r) for r in rows}
    out = []
    for ch in CHALLENGES_CATALOG:
        p_key = d_key if ch["period"] == "daily" else w_key
        rec = prog_map.get((ch["id"], p_key), {"progress": 0, "claimed": 0})
        prog = min(ch["target"], rec["progress"])
        out.append(
            {
                **ch,
                "period_key": p_key,
                "progress": prog,
                "completed": prog >= ch["target"],
                "claimed": bool(rec["claimed"]),
            }
        )
    return out


def _build_badges_for_user(conn, uid: int) -> list[dict]:
    earned = {
        r["badge_id"]: r["earned_at"]
        for r in conn.execute("SELECT badge_id, earned_at FROM user_badges WHERE user_id = ?", (uid,)).fetchall()
    }
    return [
        {**b, "earned": b["id"] in earned, "earned_at": earned.get(b["id"])}
        for b in BADGES_CATALOG
    ]


@api_bp.route("/dashboard", methods=["GET"])
@jwt_required
def dashboard():
    uid = g.current_user["id"]
    with get_db() as conn:
        user_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
        challenges = _build_challenges_for_user(conn, uid)
        badges = _build_badges_for_user(conn, uid)

        # Recent matches for user
        mrows = conn.execute(
            """
            SELECT m.*, u1.full_name AS p1_name, u1.avatar_emoji AS p1_emoji, u1.branch AS p1_branch,
                   u2.full_name AS p2_name, u2.avatar_emoji AS p2_emoji, u2.branch AS p2_branch
            FROM matches m
            JOIN users u1 ON u1.id = m.player1_id
            JOIN users u2 ON u2.id = m.player2_id
            WHERE (m.player1_id = ? OR m.player2_id = ?) AND m.status = 'finished'
            ORDER BY m.updated_at DESC LIMIT 6
            """,
            (uid, uid),
        ).fetchall()
        recent_matches = []
        game_name_map = {g["id"]: g["name"] for g in GAME_CATALOG}
        for r in mrows:
            is_p1 = r["player1_id"] == uid
            opp_name = r["p2_name"] if is_p1 else r["p1_name"]
            opp_emoji = r["p2_emoji"] if is_p1 else r["p1_emoji"]
            opp_branch = r["p2_branch"] if is_p1 else r["p1_branch"]
            result = "draw" if r["is_draw"] else ("win" if r["winner_id"] == uid else "loss")
            recent_matches.append(
                {
                    "id": r["id"],
                    "game_id": r["game_id"],
                    "game_name": game_name_map.get(r["game_id"], r["game_id"]),
                    "opponent_name": opp_name,
                    "opponent_emoji": opp_emoji,
                    "opponent_branch": opp_branch,
                    "result": result,
                    "updated_at": r["updated_at"],
                }
            )

        top3 = conn.execute(
            "SELECT id, full_name, branch, year, avatar_emoji, avatar_color, xp, wins, games_played FROM users WHERE is_verified = 1 ORDER BY xp DESC LIMIT 3"
        ).fetchall()
        rank_row = conn.execute(
            "SELECT COUNT(*) + 1 AS r FROM users WHERE is_verified = 1 AND xp > ?",
            (user_row["xp"],),
        ).fetchone()
        campus_online = conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_verified = 1").fetchone()["c"]
        pending_reqs = conn.execute(
            "SELECT COUNT(*) AS c FROM connections WHERE to_user_id = ? AND status = 'pending'",
            (uid,),
        ).fetchone()["c"]

    return jsonify(
        {
            "user": serialize_user_private(user_row),
            "rank": rank_row["r"],
            "campus_players": campus_online,
            "pending_connections": pending_reqs,
            "challenges": challenges,
            "badges_earned": sum(1 for b in badges if b["earned"]),
            "badges_total": len(badges),
            "recent_matches": recent_matches,
            "top3": [
                {
                    "id": t["id"],
                    "full_name": t["full_name"],
                    "branch": t["branch"],
                    "year": t["year"],
                    "avatar_emoji": t["avatar_emoji"],
                    "avatar_color": t["avatar_color"],
                    "xp": t["xp"],
                    "level": xp_to_level_info(t["xp"])["level"],
                }
                for t in top3
            ],
        }
    )


@api_bp.route("/games", methods=["GET"])
@jwt_required
def list_games():
    uid = g.current_user["id"]
    with get_db() as conn:
        stats_rows = conn.execute("SELECT * FROM user_game_stats WHERE user_id = ?", (uid,)).fetchall()
        smap = {r["game_id"]: dict(r) for r in stats_rows}
    games = []
    for g_item in GAME_CATALOG:
        st = smap.get(g_item["id"], {"played": 0, "wins": 0, "losses": 0, "draws": 0, "xp": 0})
        games.append({**g_item, "my_stats": st})
    return jsonify({"games": games})


@api_bp.route("/leaderboard", methods=["GET"])
@jwt_required
def leaderboard():
    game_id = request.args.get("game", "all")
    uid = g.current_user["id"]

    with get_db() as conn:
        if game_id == "all":
            rows = conn.execute(
                """
                SELECT id, full_name, branch, year, avatar_emoji, avatar_color, xp, games_played, wins, losses, draws
                FROM users WHERE is_verified = 1
                ORDER BY xp DESC, wins DESC, id ASC LIMIT 50
                """
            ).fetchall()
            entries = []
            for idx, r in enumerate(rows, start=1):
                gp = r["games_played"] or 0
                entries.append(
                    {
                        "rank": idx,
                        "id": r["id"],
                        "is_me": r["id"] == uid,
                        "full_name": r["full_name"],
                        "branch": r["branch"],
                        "year": r["year"],
                        "avatar_emoji": r["avatar_emoji"],
                        "avatar_color": r["avatar_color"],
                        "xp": r["xp"],
                        "level": xp_to_level_info(r["xp"])["level"],
                        "played": gp,
                        "wins": r["wins"],
                        "win_rate": round((r["wins"] / gp) * 100, 1) if gp else 0.0,
                    }
                )
        else:
            rows = conn.execute(
                """
                SELECT u.id, u.full_name, u.branch, u.year, u.avatar_emoji, u.avatar_color,
                       s.xp, s.played, s.wins, s.losses, s.draws
                FROM user_game_stats s
                JOIN users u ON u.id = s.user_id
                WHERE s.game_id = ? AND u.is_verified = 1
                ORDER BY s.xp DESC, s.wins DESC, u.id ASC LIMIT 50
                """,
                (game_id,),
            ).fetchall()
            entries = []
            for idx, r in enumerate(rows, start=1):
                gp = r["played"] or 0
                entries.append(
                    {
                        "rank": idx,
                        "id": r["id"],
                        "is_me": r["id"] == uid,
                        "full_name": r["full_name"],
                        "branch": r["branch"],
                        "year": r["year"],
                        "avatar_emoji": r["avatar_emoji"],
                        "avatar_color": r["avatar_color"],
                        "xp": r["xp"],
                        "level": xp_to_level_info(r["xp"])["level"],
                        "played": gp,
                        "wins": r["wins"],
                        "win_rate": round((r["wins"] / gp) * 100, 1) if gp else 0.0,
                    }
                )
    return jsonify({"game": game_id, "entries": entries})


@api_bp.route("/challenges", methods=["GET"])
@jwt_required
def challenges():
    uid = g.current_user["id"]
    with get_db() as conn:
        items = _build_challenges_for_user(conn, uid)
    return jsonify({"challenges": items})


@api_bp.route("/challenges/<challenge_id>/claim", methods=["POST"])
@jwt_required
def claim_challenge(challenge_id: str):
    uid = g.current_user["id"]
    ch = next((c for c in CHALLENGES_CATALOG if c["id"] == challenge_id), None)
    if not ch:
        return jsonify({"error": "Challenge not found."}), 404
    p_key = today_key() if ch["period"] == "daily" else week_key()

    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM user_challenges WHERE user_id = ? AND challenge_id = ? AND period_key = ?",
            (uid, challenge_id, p_key),
        ).fetchone()
        if not row or row["progress"] < ch["target"]:
            return jsonify({"error": "Complete the challenge goal before claiming!"}), 400
        if row["claimed"]:
            return jsonify({"error": "Reward already claimed."}), 400

        conn.execute(
            "UPDATE user_challenges SET claimed = 1, updated_at = ? WHERE user_id = ? AND challenge_id = ? AND period_key = ?",
            (utc_now_iso(), uid, challenge_id, p_key),
        )
        conn.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (ch["xp_reward"], uid))
        new_badges = evaluate_and_award_badges(conn, uid)
        user_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())

    return jsonify(
        {
            "message": f"Claimed +{ch['xp_reward']} XP!",
            "xp_gained": ch["xp_reward"],
            "new_badges": new_badges,
            "user": serialize_user_private(user_row),
        }
    )


@api_bp.route("/profile", methods=["GET", "PUT"])
@jwt_required
def profile():
    uid = g.current_user["id"]
    if request.method == "GET":
        with get_db() as conn:
            user_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
            badges = _build_badges_for_user(conn, uid)
            game_stats = conn.execute("SELECT * FROM user_game_stats WHERE user_id = ?", (uid,)).fetchall()
        return jsonify(
            {
                "user": serialize_user_private(user_row),
                "badges": badges,
                "game_stats": [dict(s) for s in game_stats],
                "meta": {
                    "branches": BRANCH_OPTIONS,
                    "years": YEAR_OPTIONS,
                    "interests": INTEREST_CATALOG,
                },
            }
        )

    body = request.get_json(silent=True) or {}
    full_name = (body.get("full_name") or g.current_user["full_name"]).strip()[:60]
    branch = (body.get("branch") or g.current_user["branch"]).strip()
    year = (body.get("year") or g.current_user["year"]).strip()
    bio = (body.get("bio") or "").strip()[:220]
    contact_handle = (body.get("contact_handle") or "").strip()[:80]
    avatar_emoji = (body.get("avatar_emoji") or g.current_user["avatar_emoji"]).strip()[:4]
    avatar_color = (body.get("avatar_color") or g.current_user["avatar_color"]).strip()[:20]
    interests = body.get("interests")
    if not isinstance(interests, list):
        interests = json.loads(g.current_user["interests_json"] or "[]")
    interests = [str(i) for i in interests if str(i) in INTEREST_CATALOG][:6]

    if len(full_name) < 2:
        return jsonify({"error": "Name must be at least 2 characters."}), 400

    with get_db() as conn:
        conn.execute(
            """
            UPDATE users SET full_name=?, branch=?, year=?, bio=?, contact_handle=?,
                             avatar_emoji=?, avatar_color=?, interests_json=?
            WHERE id=?
            """,
            (full_name, branch, year, bio, contact_handle, avatar_emoji, avatar_color, json.dumps(interests), uid),
        )
        updated = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
    return jsonify({"message": "Profile updated!", "user": serialize_user_private(updated)})


@api_bp.route("/connections", methods=["GET"])
@jwt_required
def list_connections():
    uid = g.current_user["id"]
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM connections WHERE from_user_id = ? OR to_user_id = ? ORDER BY updated_at DESC",
            (uid, uid),
        ).fetchall()
        accepted, incoming, outgoing = [], [], []
        for r in rows:
            other_id = r["to_user_id"] if r["from_user_id"] == uid else r["from_user_id"]
            other_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (other_id,)).fetchone())
            is_accepted = r["status"] == "accepted"
            item = {
                "connection_id": r["id"],
                "status": r["status"],
                "note": r["note"],
                "updated_at": r["updated_at"],
                # Contact info ONLY shared after mutual acceptance
                "peer": serialize_user_public(other_row, include_contact=is_accepted),
            }
            if is_accepted:
                accepted.append(item)
            elif r["status"] == "pending":
                if r["to_user_id"] == uid:
                    incoming.append(item)
                else:
                    outgoing.append(item)

    return jsonify({"accepted": accepted, "incoming": incoming, "outgoing": outgoing})


@api_bp.route("/connections/request", methods=["POST"])
@jwt_required
def send_connection_request():
    uid = g.current_user["id"]
    body = request.get_json(silent=True) or {}
    target_id = int(body.get("target_user_id", 0))
    match_id = body.get("match_id")
    note = (body.get("note") or "GG! Would love to connect on campus.").strip()[:180]

    if not target_id or target_id == uid:
        return jsonify({"error": "Invalid peer selected."}), 400

    now = utc_now_iso()
    with get_db() as conn:
        target = conn.execute("SELECT * FROM users WHERE id = ? AND is_verified = 1", (target_id,)).fetchone()
        if not target:
            return jsonify({"error": "Student not found."}), 404

        existing = conn.execute(
            """
            SELECT * FROM connections
            WHERE (from_user_id = ? AND to_user_id = ?) OR (from_user_id = ? AND to_user_id = ?)
            """,
            (uid, target_id, target_id, uid),
        ).fetchone()
        if existing:
            if existing["status"] == "accepted":
                return jsonify({"message": "You are already connected!", "status": "accepted"})
            if existing["status"] == "pending" and existing["to_user_id"] == uid:
                # Auto-accept if they already sent us a request!
                conn.execute(
                    "UPDATE connections SET status = 'accepted', updated_at = ? WHERE id = ?",
                    (now, existing["id"]),
                )
                evaluate_and_award_badges(conn, uid)
                evaluate_and_award_badges(conn, target_id)
                return jsonify({"message": "Mutual match! You are now connected.", "status": "accepted"})
            return jsonify({"message": "Connection request already pending.", "status": existing["status"]})

        # If target is a seeded campus peer (is_bot == 1), create request cleanly as pending
        # (user can also receive incoming requests; let's keep real consent-based flow)
        conn.execute(
            """
            INSERT INTO connections (from_user_id, to_user_id, match_id, note, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """,
            (uid, target_id, match_id, note, now, now),
        )
        _increment_challenge(conn, uid, "social_actions", 1)

    return jsonify({"message": "Connection request sent! Contact stays private until accepted.", "status": "pending"}), 201


@api_bp.route("/connections/<int:conn_id>/respond", methods=["POST"])
@jwt_required
def respond_connection(conn_id: int):
    uid = g.current_user["id"]
    body = request.get_json(silent=True) or {}
    decision = body.get("decision")
    if decision not in ("accept", "decline"):
        return jsonify({"error": "Decision must be 'accept' or 'decline'."}), 400

    new_status = "accepted" if decision == "accept" else "declined"
    now = utc_now_iso()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM connections WHERE id = ?", (conn_id,)).fetchone()
        if not row or row["to_user_id"] != uid:
            return jsonify({"error": "Connection request not found."}), 404
        conn.execute(
            "UPDATE connections SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now, conn_id),
        )
        new_badges = []
        if new_status == "accepted":
            new_badges = evaluate_and_award_badges(conn, uid)
            evaluate_and_award_badges(conn, row["from_user_id"])

    return jsonify({"message": f"Connection {new_status}!", "status": new_status, "new_badges": new_badges})
