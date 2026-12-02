"""Smart matchmaking (Random & Interest-based, conflict-free) and live match endpoints."""

import json
import random
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from auth import jwt_required, serialize_user_public
from database import finalize_match_rewards, get_db, utc_now_iso
from game_data import GAME_BY_ID, GAME_CATALOG
from games_engine import apply_game_action, build_player_view, init_game_state, tick_game_state

match_bp = Blueprint("matchmaking", __name__, url_prefix="/api")


def _shared_interests(u1: dict, u2: dict) -> list[str]:
    i1 = set(json.loads(u1["interests_json"] or "[]"))
    i2 = set(json.loads(u2["interests_json"] or "[]"))
    return sorted(i1 & i2)


def _recent_opponent_ids(conn, user_id: int) -> set[int]:
    rows = conn.execute(
        """
        SELECT player1_id, player2_id FROM matches
        WHERE player1_id = ? OR player2_id = ?
        ORDER BY id DESC LIMIT 3
        """,
        (user_id, user_id),
    ).fetchall()
    opp = set()
    for r in rows:
        opp.add(r["player2_id"] if r["player1_id"] == user_id else r["player1_id"])
    return opp


def _active_opponent_ids(conn, user_id: int) -> set[int]:
    rows = conn.execute(
        """
        SELECT player1_id, player2_id FROM matches
        WHERE status = 'active' AND (player1_id = ? OR player2_id = ?)
        """,
        (user_id, user_id),
    ).fetchall()
    opp = set()
    for r in rows:
        opp.add(r["player2_id"] if r["player1_id"] == user_id else r["player1_id"])
    return opp


def _create_match_record(conn, game_id: str, mode: str, p1: dict, p2: dict) -> int:
    shared = _shared_interests(p1, p2)
    state = init_game_state(conn, game_id, p1["id"], p2["id"], bool(p2["is_bot"]))
    now = utc_now_iso()
    cur = conn.execute(
        """
        INSERT INTO matches (
            game_id, match_mode, shared_interests_json, player1_id, player2_id,
            status, state_json, xp_awarded, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, 'active', ?, 0, ?, ?)
        """,
        (game_id, mode, json.dumps(shared), p1["id"], p2["id"], json.dumps(state), now, now),
    )
    return cur.lastrowid


@match_bp.route("/matchmaking/join", methods=["POST"])
@jwt_required
def join_matchmaking():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "random")
    if mode not in ("random", "interest"):
        mode = "random"
    game_id = data.get("game_id", "any")
    if game_id != "any" and game_id not in GAME_BY_ID:
        return jsonify({"error": "Unknown game selected."}), 400

    me = g.current_user
    uid = me["id"]
    now = utc_now_iso()

    with get_db() as conn:
        # Remove any stale entry for me
        conn.execute("DELETE FROM matchmaking_queue WHERE user_id = ?", (uid,))

        active_opps = _active_opponent_ids(conn, uid)
        recent_opps = _recent_opponent_ids(conn, uid)

        # Look for waiting human students
        waiting = conn.execute(
            """
            SELECT q.*, u.* FROM matchmaking_queue q
            JOIN users u ON u.id = q.user_id
            WHERE q.status = 'waiting' AND q.user_id != ?
            ORDER BY q.joined_at ASC
            """,
            (uid,),
        ).fetchall()

        candidates = []
        for row in waiting:
            opp_dict = dict(row)
            opp_uid = opp_dict["user_id"]
            if opp_uid in active_opps:
                continue
            if game_id != "any" and opp_dict["game_id"] != "any" and opp_dict["game_id"] != game_id:
                continue
            shared = _shared_interests(me, opp_dict)
            score = len(shared) * 10
            if opp_uid not in recent_opps:
                score += 5
            if mode == "interest" or opp_dict["mode"] == "interest":
                score += len(shared) * 15
            candidates.append((score, opp_dict))

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            _, peer = candidates[0]
            chosen_game = game_id if game_id != "any" else (
                peer["game_id"] if peer["game_id"] != "any" else random.choice(GAME_CATALOG)["id"]
            )
            match_id = _create_match_record(conn, chosen_game, mode, me, peer)
            conn.execute(
                "UPDATE matchmaking_queue SET status = 'matched', matched_match_id = ? WHERE user_id = ?",
                (match_id, peer["user_id"]),
            )
            return jsonify({"status": "matched", "match_id": match_id})

        # Enqueue current user
        conn.execute(
            """
            INSERT INTO matchmaking_queue (user_id, mode, game_id, status, matched_match_id, joined_at)
            VALUES (?, ?, ?, 'waiting', NULL, ?)
            """,
            (uid, mode, game_id, now),
        )

    return jsonify({"status": "waiting", "mode": mode, "game_id": game_id})


@match_bp.route("/matchmaking/status", methods=["GET"])
@jwt_required
def matchmaking_status():
    uid = g.current_user["id"]
    me = g.current_user

    with get_db() as conn:
        q = conn.execute("SELECT * FROM matchmaking_queue WHERE user_id = ?", (uid,)).fetchone()
        if not q:
            return jsonify({"status": "idle"})

        if q["status"] == "matched" and q["matched_match_id"]:
            mid = q["matched_match_id"]
            conn.execute("DELETE FROM matchmaking_queue WHERE user_id = ?", (uid,))
            return jsonify({"status": "matched", "match_id": mid})

        # After ~3.5s waiting without another real student in queue, match with an online MITS peer
        joined_dt = datetime.fromisoformat(q["joined_at"])
        waited = (datetime.now(timezone.utc) - joined_dt).total_seconds()
        if waited >= 3.2:
            active_opps = _active_opponent_ids(conn, uid)
            recent_opps = _recent_opponent_ids(conn, uid)
            peers = conn.execute(
                "SELECT * FROM users WHERE is_bot = 1 AND is_verified = 1 AND id != ?",
                (uid,),
            ).fetchall()
            eligible = [dict(p) for p in peers if p["id"] not in active_opps]
            if not eligible:
                eligible = [dict(p) for p in peers]

            if eligible:
                non_recent = [p for p in eligible if p["id"] not in recent_opps]
                pool = non_recent or eligible
                if q["mode"] == "interest":
                    pool.sort(key=lambda p: len(_shared_interests(me, p)), reverse=True)
                    top_overlap = len(_shared_interests(me, pool[0]))
                    top_pool = [p for p in pool if len(_shared_interests(me, p)) == top_overlap]
                    peer = random.choice(top_pool)
                else:
                    peer = random.choice(pool)

                chosen_game = q["game_id"] if q["game_id"] != "any" else random.choice(GAME_CATALOG)["id"]
                match_id = _create_match_record(conn, chosen_game, q["mode"], me, peer)
                conn.execute("DELETE FROM matchmaking_queue WHERE user_id = ?", (uid,))
                return jsonify({"status": "matched", "match_id": match_id})

    return jsonify({"status": "waiting"})


@match_bp.route("/matchmaking/cancel", methods=["POST"])
@jwt_required
def cancel_matchmaking():
    uid = g.current_user["id"]
    with get_db() as conn:
        conn.execute("DELETE FROM matchmaking_queue WHERE user_id = ?", (uid,))
    return jsonify({"status": "cancelled"})


def _serialize_match_payload(conn, match_row, viewer_id: int, rewards: dict | None = None) -> dict:
    p1 = dict(conn.execute("SELECT * FROM users WHERE id = ?", (match_row["player1_id"],)).fetchone())
    p2 = dict(conn.execute("SELECT * FROM users WHERE id = ?", (match_row["player2_id"],)).fetchone())

    # Check connection status between viewer and opponent (never reveal contact without accepted consent)
    opp_id = p2["id"] if viewer_id == p1["id"] else p1["id"]
    conn_row = conn.execute(
        """
        SELECT * FROM connections
        WHERE (from_user_id = ? AND to_user_id = ?) OR (from_user_id = ? AND to_user_id = ?)
        """,
        (viewer_id, opp_id, opp_id, viewer_id),
    ).fetchone()
    conn_status = conn_row["status"] if conn_row else "none"
    accepted = conn_status == "accepted"

    match_dict = dict(match_row)
    match_dict["state"] = json.loads(match_row["state_json"])
    view = build_player_view(match_dict, viewer_id)
    game_meta = GAME_BY_ID.get(match_row["game_id"], {})

    return {
        "id": match_row["id"],
        "game_id": match_row["game_id"],
        "game": game_meta,
        "match_mode": match_row["match_mode"],
        "shared_interests": json.loads(match_row["shared_interests_json"] or "[]"),
        "status": match_row["status"],
        "winner_id": match_row["winner_id"],
        "is_draw": bool(match_row["is_draw"]),
        "player1": serialize_user_public(p1, include_contact=(p1["id"] == viewer_id or accepted)),
        "player2": serialize_user_public(p2, include_contact=(p2["id"] == viewer_id or accepted)),
        "connection_status": conn_status,
        "view": view,
        "rewards": rewards or {},
    }


@match_bp.route("/matches/<int:match_id>/state", methods=["GET"])
@jwt_required
def get_match_state(match_id: int):
    uid = g.current_user["id"]
    rewards = {}
    with get_db() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row or uid not in (row["player1_id"], row["player2_id"]):
            return jsonify({"error": "Match not found."}), 404

        p2 = conn.execute("SELECT is_bot FROM users WHERE id = ?", (row["player2_id"],)).fetchone()
        p2_is_bot = bool(p2 and p2["is_bot"])

        if row["status"] == "active":
            match_dict = dict(row)
            match_dict["state"] = json.loads(row["state_json"])
            outcome = tick_game_state(match_dict, p2_is_bot)
            if outcome:
                conn.execute(
                    """
                    UPDATE matches SET status = 'finished', winner_id = ?, is_draw = ?, state_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        outcome["winner_id"],
                        1 if outcome["is_draw"] else 0,
                        json.dumps(match_dict["state"]),
                        utc_now_iso(),
                        match_id,
                    ),
                )
                row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
                rewards = finalize_match_rewards(conn, row)
            else:
                conn.execute(
                    "UPDATE matches SET state_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(match_dict["state"]), utc_now_iso(), match_id),
                )
                row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

        payload = _serialize_match_payload(conn, row, uid, rewards)
    return jsonify(payload)


@match_bp.route("/matches/<int:match_id>/action", methods=["POST"])
@jwt_required
def post_match_action(match_id: int):
    uid = g.current_user["id"]
    body = request.get_json(silent=True) or {}
    rewards = {}

    with get_db() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row or uid not in (row["player1_id"], row["player2_id"]):
            return jsonify({"error": "Match not found."}), 404

        p2 = conn.execute("SELECT is_bot FROM users WHERE id = ?", (row["player2_id"],)).fetchone()
        p2_is_bot = bool(p2 and p2["is_bot"])

        match_dict = dict(row)
        match_dict["state"] = json.loads(row["state_json"])

        # Tick first so clocks/rounds are accurate
        pre_outcome = tick_game_state(match_dict, p2_is_bot)
        if pre_outcome:
            conn.execute(
                """
                UPDATE matches SET status = 'finished', winner_id = ?, is_draw = ?, state_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    pre_outcome["winner_id"],
                    1 if pre_outcome["is_draw"] else 0,
                    json.dumps(match_dict["state"]),
                    utc_now_iso(),
                    match_id,
                ),
            )
            row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            rewards = finalize_match_rewards(conn, row)
            return jsonify(_serialize_match_payload(conn, row, uid, rewards))

        ok, msg, outcome = apply_game_action(match_dict, uid, body)
        if not ok:
            return jsonify({"error": msg}), 400

        if outcome:
            conn.execute(
                """
                UPDATE matches SET status = 'finished', winner_id = ?, is_draw = ?, state_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    outcome["winner_id"],
                    1 if outcome["is_draw"] else 0,
                    json.dumps(match_dict["state"]),
                    utc_now_iso(),
                    match_id,
                ),
            )
            row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            rewards = finalize_match_rewards(conn, row)
        else:
            conn.execute(
                "UPDATE matches SET state_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(match_dict["state"]), utc_now_iso(), match_id),
            )
            row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()

        payload = _serialize_match_payload(conn, row, uid, rewards)
        payload["action_message"] = msg
    return jsonify(payload)
