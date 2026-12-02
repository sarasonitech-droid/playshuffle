"""Server-authoritative state initialization, move validation, view masking, and campus peer simulation for all 10 games."""

import ast
import copy
import operator
import random
import time

from chess_engine import (
    get_legal_moves_map,
    initial_chess_board,
    make_chess_move,
    pick_bot_chess_move,
)
from database import pick_unseen_items
from game_data import (
    CODE_OUTPUT_QUESTIONS,
    DRAW_WORDS,
    PEER_TWO_TRUTHS_BANK,
    QUIZ_QUESTIONS,
    TWENTY_FOUR_PUZZLES,
    TYPING_PROMPTS,
    VIBE_THIS_OR_THAT,
    WORDLE_WORDS,
)

# Procedural recognizable sketches when a simulated peer is the Artist
BOT_SKETCHES = {
    "Rocket": {
        "hint": "Space launch vehicle",
        "strokes": [
            {"color": "#14b8a6", "size": 4, "pts": [[250, 50], [210, 120], [210, 250], [290, 250], [290, 120], [250, 50]]},
            {"color": "#ec4899", "size": 4, "pts": [[210, 200], [165, 270], [210, 250]]},
            {"color": "#ec4899", "size": 4, "pts": [[290, 200], [335, 270], [290, 250]]},
            {"color": "#a855f7", "size": 4, "pts": [[230, 145], [250, 130], [270, 145], [270, 170], [250, 185], [230, 170], [230, 145]]},
            {"color": "#f97316", "size": 5, "pts": [[225, 255], [235, 315], [250, 275], [265, 320], [275, 255]]},
        ],
    },
    "Pizza": {
        "hint": "Late-night hostel favorite",
        "strokes": [
            {"color": "#f97316", "size": 5, "pts": [[150, 90], [350, 90], [250, 310], [150, 90]]},
            {"color": "#fbbf24", "size": 7, "pts": [[145, 90], [250, 68], [355, 90]]},
            {"color": "#ec4899", "size": 6, "pts": [[220, 135], [230, 135], [225, 145], [220, 135]]},
            {"color": "#ec4899", "size": 6, "pts": [[275, 150], [285, 150], [280, 160], [275, 150]]},
            {"color": "#ec4899", "size": 6, "pts": [[245, 210], [255, 210], [250, 220], [245, 210]]},
        ],
    },
    "Coffee Mug": {
        "hint": "Exam-night fuel container",
        "strokes": [
            {"color": "#14b8a6", "size": 5, "pts": [[170, 140], [170, 280], [310, 280], [310, 140], [170, 140]]},
            {"color": "#14b8a6", "size": 5, "pts": [[310, 165], [355, 170], [360, 225], [310, 240]]},
            {"color": "#f97316", "size": 3, "pts": [[205, 115], [195, 90], [215, 70]]},
            {"color": "#f97316", "size": 3, "pts": [[245, 115], [235, 90], [255, 70]]},
            {"color": "#f97316", "size": 3, "pts": [[280, 115], [270, 90], [290, 70]]},
        ],
    },
    "Umbrella": {
        "hint": "Monsoon essential",
        "strokes": [
            {"color": "#a855f7", "size": 5, "pts": [[110, 180], [150, 110], [250, 75], [350, 110], [390, 180]]},
            {"color": "#a855f7", "size": 4, "pts": [[110, 180], [180, 165], [250, 180], [320, 165], [390, 180]]},
            {"color": "#14b8a6", "size": 5, "pts": [[250, 75], [250, 295], [275, 315], [295, 295]]},
        ],
    },
    "Laptop": {
        "hint": "Everyday engineering tool",
        "strokes": [
            {"color": "#14b8a6", "size": 5, "pts": [[140, 90], [360, 90], [360, 230], [140, 230], [140, 90]]},
            {"color": "#a855f7", "size": 4, "pts": [[160, 110], [340, 110], [340, 210], [160, 210], [160, 110]]},
            {"color": "#ec4899", "size": 5, "pts": [[140, 230], [100, 300], [400, 300], [360, 230]]},
            {"color": "#f97316", "size": 3, "pts": [[215, 275], [285, 275]]},
        ],
    },
}

BATTLESHIP_FLEET = [
    {"name": "Carrier", "size": 4},
    {"name": "Battleship", "size": 3},
    {"name": "Cruiser", "size": 3},
    {"name": "Submarine", "size": 2},
    {"name": "Destroyer", "size": 2},
]


def _random_battleship_fleet() -> list[dict]:
    occupied = set()
    ships = []
    for spec in BATTLESHIP_FLEET:
        placed = False
        for _ in range(200):
            horiz = random.choice([True, False])
            r = random.randint(0, 7 if horiz else 8 - spec["size"])
            c = random.randint(0, 8 - spec["size"] if horiz else 7)
            cells = [[r, c + i] if horiz else [r + i, c] for i in range(spec["size"])]
            if not any((cr, cc) in occupied for cr, cc in cells):
                for cr, cc in cells:
                    occupied.add((cr, cc))
                ships.append({"name": spec["name"], "size": spec["size"], "cells": cells})
                placed = True
                break
        if not placed:
            raise RuntimeError("Could not place fleet")
    return ships


def init_game_state(conn, game_id: str, p1_id: int, p2_id: int, p2_is_bot: bool) -> dict:
    now = time.time()
    p1_key, p2_key = str(p1_id), str(p2_id)

    if game_id == "chess":
        colors = [p1_id, p2_id]
        random.shuffle(colors)
        return {
            "board": initial_chess_board(),
            "turn": "w",
            "white_id": colors[0],
            "black_id": colors[1],
            "castling": {"K": True, "Q": True, "k": True, "q": True},
            "en_passant": None,
            "in_check": False,
            "last_move": None,
            "moves": [],
            "captured": [],
            "clocks": {"w": 180.0, "b": 180.0},
            "last_tick": now,
            "result": None,
            "winner_color": None,
            "bot_next_move_at": now + random.uniform(1.6, 3.2),
        }

    if game_id == "battleship":
        ships_state = {p1_key: None, p2_key: None}
        ready_state = {p1_key: False, p2_key: False}
        if p2_is_bot:
            ships_state[p2_key] = _random_battleship_fleet()
            ready_state[p2_key] = True
        return {
            "phase": "setup",
            "turn": p1_id,
            "ships": ships_state,
            "ready": ready_state,
            "shots": {p1_key: [], p2_key: []},  # shots fired BY each player: [{r,c,hit,sunk}]
            "last_event": "Deploy your 5-ship fleet to start the naval duel!",
            "bot_next_move_at": now + 2.0,
        }

    if game_id == "wordle":
        target = random.choice(WORDLE_WORDS)
        return {
            "target": target,
            "started_at": now,
            "players": {
                p1_key: {"guesses": [], "solved": False, "failed": False, "finish_time": None},
                p2_key: {"guesses": [], "solved": False, "failed": False, "finish_time": None},
            },
            "bot_next_move_at": now + random.uniform(5.0, 8.0),
        }

    if game_id == "draw_guess":
        choices = random.sample(DRAW_WORDS, 3)
        return {
            "round": 1,
            "artist_id": p1_id,
            "guesser_id": p2_id,
            "word_choices": choices,
            "chosen_word": None,
            "hint": None,
            "strokes": [],
            "guesses": [],
            "scores": {p1_key: 0, p2_key: 0},
            "round_started_at": now,
            "round_duration": 55,
            "round_ended": False,
            "bot_next_action_at": now + 3.0,
            "bot_stroke_idx": 0,
        }

    if game_id == "quiz":
        questions = pick_unseen_items(conn, [p1_id, p2_id], "quiz", QUIZ_QUESTIONS, 5)
        return {
            "questions": questions,
            "current_idx": 0,
            "q_started_at": now,
            "q_duration": 15,
            "answers": {p1_key: {}, p2_key: {}},
            "scores": {p1_key: 0, p2_key: 0},
            "reveal_until": None,
            "bot_answered_idx": -1,
        }

    if game_id == "code_output":
        questions = pick_unseen_items(conn, [p1_id, p2_id], "code_output", CODE_OUTPUT_QUESTIONS, 5)
        return {
            "questions": questions,
            "current_idx": 0,
            "q_started_at": now,
            "q_duration": 20,
            "answers": {p1_key: {}, p2_key: {}},
            "scores": {p1_key: 0, p2_key: 0},
            "reveal_until": None,
            "bot_answered_idx": -1,
        }

    if game_id == "typing":
        prompt = random.choice(TYPING_PROMPTS)
        return {
            "prompt": prompt,
            "start_at": now + 3.0,
            "players": {
                p1_key: {"chars": 0, "wpm": 0, "accuracy": 100, "finished": False, "finish_at": None},
                p2_key: {"chars": 0, "wpm": 0, "accuracy": 100, "finished": False, "finish_at": None},
            },
            "bot_target_wpm": random.randint(48, 74),
        }

    if game_id == "connect4":
        return {
            "board": [[0] * 7 for _ in range(6)],
            "turn": p1_id,
            "player1_id": p1_id,
            "player2_id": p2_id,
            "last_cell": None,
            "win_cells": [],
            "bot_next_move_at": now + 1.4,
        }

    if game_id == "game24":
        puzzles = random.sample(TWENTY_FOUR_PUZZLES, 5)
        return {
            "round": 1,
            "puzzles": puzzles,
            "scores": {p1_key: 0, p2_key: 0},
            "round_started_at": now,
            "round_duration": 45,
            "last_solution": None,
            "target_wins": 2,
            "bot_solve_at": now + random.uniform(16.0, 30.0),
        }

    if game_id == "vibe_check":
        dilemmas = random.sample(VIBE_THIS_OR_THAT, 3)
        state = {
            "stage": "this_or_that",  # this_or_that -> two_truths -> guess_lie -> done
            "dilemmas": dilemmas,
            "choices": {p1_key: {}, p2_key: {}},
            "truths": {p1_key: None, p2_key: None},
            "lie_guesses": {p1_key: None, p2_key: None},
            "scores": {p1_key: 0, p2_key: 0},
            "vibe_pct": 0,
        }
        if p2_is_bot:
            state["choices"][p2_key] = {d["id"]: random.choice(["a", "b"]) for d in dilemmas}
            peer_tt = random.choice(PEER_TWO_TRUTHS_BANK)
            state["truths"][p2_key] = peer_tt
        return state

    raise ValueError(f"Unsupported game_id: {game_id}")


# ---------- Wordle helper ----------
def _score_wordle_guess(guess: str, target: str) -> list[str]:
    res = ["absent"] * 5
    remaining = {}
    for i in range(5):
        if guess[i] == target[i]:
            res[i] = "correct"
        else:
            remaining[target[i]] = remaining.get(target[i], 0) + 1
    for i in range(5):
        if res[i] == "absent" and remaining.get(guess[i], 0) > 0:
            res[i] = "present"
            remaining[guess[i]] -= 1
    return res


# ---------- 24 Game safe AST evaluator ----------
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def _eval_24_expr(expr: str, expected_nums: list[int]) -> tuple[bool, float | None, str]:
    cleaned = (expr or "").replace("×", "*").replace("÷", "/").replace("−", "-").strip()
    if not cleaned or len(cleaned) > 64:
        return False, None, "Invalid expression length."
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return False, None, "Check your parentheses and operators."

    used_nums = []

    def _walk(node):
        if isinstance(node, ast.Expression):
            return _walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            if isinstance(node.value, bool) or int(node.value) != node.value:
                raise ValueError("Use only whole numbers from the dealt cards.")
            val = int(node.value)
            used_nums.append(val)
            return float(val)
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPS:
            left = _walk(node.left)
            right = _walk(node.right)
            if isinstance(node.op, ast.Div) and abs(right) < 1e-9:
                raise ZeroDivisionError("Cannot divide by zero.")
            return float(_ALLOWED_OPS[type(node.op)](left, right))
        raise ValueError("Only +, -, *, / and parentheses with the 4 dealt numbers are allowed.")

    try:
        result = _walk(tree)
    except ZeroDivisionError as exc:
        return False, None, str(exc)
    except ValueError as exc:
        return False, None, str(exc)

    if sorted(used_nums) != sorted(expected_nums):
        return False, result, f"You must use all 4 dealt numbers ({expected_nums}) exactly once."
    if abs(result - 24.0) > 1e-6:
        return False, result, f"Evaluates to {round(result, 3)}, not 24."
    return True, 24.0, "Exact 24!"


# ---------- Connect 4 helper ----------
def _check_connect4_win(board: list[list[int]], pid_num: int) -> list[list[int]]:
    rows, cols = 6, 7
    for r in range(rows):
        for c in range(cols):
            if board[r][c] != pid_num:
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                cells = [[r + k * dr, c + k * dc] for k in range(4)]
                if all(0 <= cr < rows and 0 <= cc < cols and board[cr][cc] == pid_num for cr, cc in cells):
                    return cells
    return []


# ---------- Advance simulated peer & timers ----------
def tick_game_state(match: dict, p2_is_bot: bool) -> dict | None:
    """Update timed games and advance simulated peer actions. Returns outcome dict if match finished."""
    if match["status"] != "active":
        return None
    game_id = match["game_id"]
    state = match["state"]
    p1_id = match["player1_id"]
    p2_id = match["player2_id"]
    p1_key, p2_key = str(p1_id), str(p2_id)
    now = time.time()

    # 1. CHESS BLITZ
    if game_id == "chess":
        elapsed = max(0.0, now - state["last_tick"])
        turn = state["turn"]
        state["clocks"][turn] = max(0.0, state["clocks"][turn] - elapsed)
        state["last_tick"] = now

        if state["clocks"][turn] <= 0 and not state["result"]:
            state["result"] = "timeout"
            winner_color = "b" if turn == "w" else "w"
            state["winner_color"] = winner_color
            winner_id = state["white_id"] if winner_color == "w" else state["black_id"]
            return {"winner_id": winner_id, "is_draw": False}

        bot_color = "w" if state["white_id"] == p2_id else "b"
        if p2_is_bot and not state["result"] and state["turn"] == bot_color and now >= state.get("bot_next_move_at", 0):
            mv = pick_bot_chess_move(state)
            if mv:
                make_chess_move(state, *mv)
                state["bot_next_move_at"] = now + random.uniform(1.4, 3.0)
                if state["result"] == "checkmate":
                    w_id = state["white_id"] if state["winner_color"] == "w" else state["black_id"]
                    return {"winner_id": w_id, "is_draw": False}
                if state["result"] == "stalemate":
                    return {"winner_id": None, "is_draw": True}
        return None

    # 2. BATTLESHIP
    if game_id == "battleship":
        if p2_is_bot and state["phase"] == "battle" and state["turn"] == p2_id and now >= state.get("bot_next_move_at", 0):
            already = {(s["r"], s["c"]) for s in state["shots"][p2_key]}
            # Smart target hunting: prioritize neighbors of existing unsunk hits
            p1_ships = state["ships"][p1_key]
            p1_hits = {(s["r"], s["c"]) for s in state["shots"][p2_key] if s["hit"]}
            candidates = []
            for hr, hc in p1_hits:
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = hr + dr, hc + dc
                    if 0 <= nr < 8 and 0 <= nc < 8 and (nr, nc) not in already:
                        candidates.append((nr, nc))
            if not candidates:
                candidates = [(r, c) for r in range(8) for c in range(8) if (r, c) not in already]
            if candidates:
                tr, tc = random.choice(candidates)
                return _apply_battleship_shot(state, p2_id, p1_id, tr, tc)
        return None

    # 3. WORDLE DUEL
    if game_id == "wordle":
        p1_st = state["players"][p1_key]
        p2_st = state["players"][p2_key]
        if p2_is_bot and not p2_st["solved"] and not p2_st["failed"] and now >= state.get("bot_next_move_at", 0):
            g_num = len(p2_st["guesses"]) + 1
            if g_num >= 4 and random.random() < 0.65:
                guess = state["target"]
            elif g_num == 6:
                guess = state["target"] if random.random() < 0.7 else random.choice(WORDLE_WORDS)
            else:
                guess = random.choice(WORDLE_WORDS)
            fb = _score_wordle_guess(guess, state["target"])
            p2_st["guesses"].append({"word": guess, "feedback": fb})
            if guess == state["target"]:
                p2_st["solved"] = True
                p2_st["finish_time"] = now - state["started_at"]
            elif len(p2_st["guesses"]) >= 6:
                p2_st["failed"] = True
                p2_st["finish_time"] = now - state["started_at"]
            state["bot_next_move_at"] = now + random.uniform(6.5, 11.0)
        return _evaluate_wordle_finish(state, p1_id, p2_id)

    # 4. DRAW & GUESS
    if game_id == "draw_guess":
        if state["round_ended"]:
            return None
        artist_id = state["artist_id"]
        guesser_id = state["guesser_id"]

        if not state["chosen_word"] and now - state["round_started_at"] > 10:
            choice = state["word_choices"][0]
            state["chosen_word"] = choice["word"]
            state["hint"] = choice["hint"]

        if p2_is_bot:
            if artist_id == p2_id:
                # Bot picks a drawable sketch and draws progressively
                if not state["chosen_word"]:
                    sketch_name = random.choice(list(BOT_SKETCHES.keys()))
                    state["chosen_word"] = sketch_name
                    state["hint"] = BOT_SKETCHES[sketch_name]["hint"]
                    state["bot_stroke_idx"] = 0
                elif now >= state.get("bot_next_action_at", 0):
                    sketch = BOT_SKETCHES.get(state["chosen_word"])
                    if sketch and state["bot_stroke_idx"] < len(sketch["strokes"]):
                        state["strokes"].append(sketch["strokes"][state["bot_stroke_idx"]])
                        state["bot_stroke_idx"] += 1
                        state["bot_next_action_at"] = now + 2.2
            elif guesser_id == p2_id and state["chosen_word"] and now >= state.get("bot_next_action_at", 0):
                # Bot makes playful guesses and solves once user has drawn enough
                total_pts = sum(len(s.get("pts", [])) for s in state["strokes"])
                elapsed = now - state["round_started_at"]
                if total_pts >= 10 and elapsed >= 15 and random.random() < 0.55:
                    return _handle_draw_guess_text(state, p2_id, state["chosen_word"], p1_id, p2_id)
                else:
                    decoys = ["Star?", "Cloud?", "Tree?", "House?", "Laptop?", "Rocket?", "Guitar?"]
                    state["guesses"].append({"user_id": p2_id, "text": random.choice(decoys), "correct": False})
                    state["bot_next_action_at"] = now + random.uniform(5.0, 8.0)

        if now - state["round_started_at"] >= state["round_duration"]:
            return _advance_draw_round(state, p1_id, p2_id)
        return None

    # 5 & 6. QUIZ ARENA & CODE OUTPUT PREDICTOR
    if game_id in ("quiz", "code_output"):
        idx = state["current_idx"]
        if idx >= len(state["questions"]):
            return _finish_scored_quiz(state, p1_id, p2_id)

        if state["reveal_until"] is not None:
            if now >= state["reveal_until"]:
                state["current_idx"] += 1
                state["reveal_until"] = None
                state["q_started_at"] = now
                if state["current_idx"] >= len(state["questions"]):
                    return _finish_scored_quiz(state, p1_id, p2_id)
            return None

        q = state["questions"][idx]
        if p2_is_bot and state.get("bot_answered_idx", -1) < idx and (now - state["q_started_at"]) >= random.uniform(3.0, 7.5):
            state["bot_answered_idx"] = idx
            correct = random.random() < (0.72 if game_id == "quiz" else 0.68)
            choice = q["ans"] if correct else random.choice([i for i in range(4) if i != q["ans"]])
            elapsed = now - state["q_started_at"]
            pts = (100 + max(0, int((state["q_duration"] - elapsed) * (50 / state["q_duration"])))) if choice == q["ans"] else 0
            state["answers"][p2_key][str(idx)] = {"choice": choice, "correct": choice == q["ans"], "pts": pts}
            state["scores"][p2_key] += pts

        p1_done = str(idx) in state["answers"][p1_key]
        p2_done = str(idx) in state["answers"][p2_key]
        timed_out = (now - state["q_started_at"]) >= state["q_duration"]
        if (p1_done and p2_done) or timed_out:
            state["reveal_until"] = now + 2.2
        return None

    # 7. TYPING RACE
    if game_id == "typing":
        total_len = len(state["prompt"])
        if now >= state["start_at"]:
            if p2_is_bot and not state["players"][p2_key]["finished"]:
                elapsed_min = max(0.01, (now - state["start_at"]) / 60.0)
                chars = min(total_len, int(state["bot_target_wpm"] * 5 * elapsed_min))
                state["players"][p2_key]["chars"] = chars
                state["players"][p2_key]["wpm"] = state["bot_target_wpm"]
                state["players"][p2_key]["accuracy"] = 97
                if chars >= total_len:
                    state["players"][p2_key]["finished"] = True
                    state["players"][p2_key]["finish_at"] = now
            p1_fin = state["players"][p1_key]["finished"]
            p2_fin = state["players"][p2_key]["finished"]
            if p1_fin and p2_fin:
                s1 = state["players"][p1_key]["wpm"] * (state["players"][p1_key]["accuracy"] / 100.0)
                s2 = state["players"][p2_key]["wpm"] * (state["players"][p2_key]["accuracy"] / 100.0)
                if abs(s1 - s2) < 0.5:
                    t1 = state["players"][p1_key]["finish_at"] or now
                    t2 = state["players"][p2_key]["finish_at"] or now
                    return {"winner_id": p1_id if t1 <= t2 else p2_id, "is_draw": False}
                return {"winner_id": p1_id if s1 > s2 else p2_id, "is_draw": False}
            if (now - state["start_at"]) > 90 and (p1_fin or p2_fin):
                return {"winner_id": p1_id if p1_fin else p2_id, "is_draw": False}
        return None

    # 8. CONNECT FOUR
    if game_id == "connect4":
        if p2_is_bot and state["turn"] == p2_id and now >= state.get("bot_next_move_at", 0):
            col = _pick_bot_connect4_col(state["board"])
            if col is not None:
                return _apply_connect4_drop(state, p2_id, p1_id, p2_id, col)
        return None

    # 9. 24 GAME
    if game_id == "game24":
        if p2_is_bot and now >= state.get("bot_solve_at", 0):
            puz = state["puzzles"][state["round"] - 1]
            state["scores"][p2_key] += 1
            state["last_solution"] = f"Opponent solved: {puz['sol']} = 24"
            return _advance_24_round(state, p1_id, p2_id, now)
        if now - state["round_started_at"] >= state["round_duration"]:
            puz = state["puzzles"][state["round"] - 1]
            state["last_solution"] = f"Time up! Solution: {puz['sol']} = 24"
            return _advance_24_round(state, p1_id, p2_id, now)
        return None

    # 10. VIBE CHECK
    if game_id == "vibe_check":
        if p2_is_bot:
            # If stage became guess_lie and bot hasn't guessed p1's lie yet
            if state["stage"] == "guess_lie" and state["lie_guesses"][p2_key] is None and state["truths"][p1_key]:
                # Bot guesses one of the 3 statements realistically
                state["lie_guesses"][p2_key] = random.randint(0, 2)
                return _check_vibe_complete(state, p1_id, p2_id)
        return None

    return None


def _apply_battleship_shot(state: dict, shooter_id: int, target_id: int, r: int, c: int) -> dict | None:
    s_key, t_key = str(shooter_id), str(target_id)
    if any(s["r"] == r and s["c"] == c for s in state["shots"][s_key]):
        return None
    target_ships = state["ships"][t_key]
    hit_ship = None
    for ship in target_ships:
        if [r, c] in ship["cells"]:
            hit_ship = ship
            break
    all_shooter_hits = {(s["r"], s["c"]) for s in state["shots"][s_key] if s["hit"]}
    if hit_ship:
        all_shooter_hits.add((r, c))
    sunk_name = None
    if hit_ship and all((cr, cc) in all_shooter_hits for cr, cc in hit_ship["cells"]):
        sunk_name = hit_ship["name"]

    state["shots"][s_key].append({"r": r, "c": c, "hit": bool(hit_ship), "sunk": sunk_name})
    if sunk_name:
        state["last_event"] = f"Direct hit! {sunk_name} has been SUNK!"
    elif hit_ship:
        state["last_event"] = "BOOM! Direct hit on enemy hull!"
    else:
        state["last_event"] = "Splash! Shot missed."

    total_ship_cells = sum(s["size"] for s in target_ships)
    if len(all_shooter_hits) >= total_ship_cells:
        return {"winner_id": shooter_id, "is_draw": False}

    state["turn"] = target_id
    state["bot_next_move_at"] = time.time() + random.uniform(1.1, 2.0)
    return None


def _evaluate_wordle_finish(state: dict, p1_id: int, p2_id: int) -> dict | None:
    p1 = state["players"][str(p1_id)]
    p2 = state["players"][str(p2_id)]

    # Early finish: if one solved in k guesses and the other already used >= k guesses without solving
    if p1["solved"] and not p2["solved"] and len(p2["guesses"]) >= len(p1["guesses"]):
        return {"winner_id": p1_id, "is_draw": False}
    if p2["solved"] and not p1["solved"] and len(p1["guesses"]) >= len(p2["guesses"]):
        return {"winner_id": p2_id, "is_draw": False}

    p1_done = p1["solved"] or p1["failed"]
    p2_done = p2["solved"] or p2["failed"]
    if not (p1_done and p2_done):
        return None

    if p1["solved"] and not p2["solved"]:
        return {"winner_id": p1_id, "is_draw": False}
    if p2["solved"] and not p1["solved"]:
        return {"winner_id": p2_id, "is_draw": False}
    if p1["solved"] and p2["solved"]:
        if len(p1["guesses"]) != len(p2["guesses"]):
            return {"winner_id": p1_id if len(p1["guesses"]) < len(p2["guesses"]) else p2_id, "is_draw": False}
        t1 = p1["finish_time"] or 9999
        t2 = p2["finish_time"] or 9999
        return {"winner_id": p1_id if t1 <= t2 else p2_id, "is_draw": False}
    return {"winner_id": None, "is_draw": True}


def _advance_draw_round(state: dict, p1_id: int, p2_id: int) -> dict | None:
    if state["round"] == 1:
        state["round"] = 2
        state["artist_id"], state["guesser_id"] = p2_id, p1_id
        state["word_choices"] = random.sample(DRAW_WORDS, 3)
        state["chosen_word"] = None
        state["hint"] = None
        state["strokes"] = []
        state["guesses"] = []
        state["round_started_at"] = time.time()
        state["bot_next_action_at"] = time.time() + 2.0
        state["bot_stroke_idx"] = 0
        return None
    state["round_ended"] = True
    s1 = state["scores"][str(p1_id)]
    s2 = state["scores"][str(p2_id)]
    if s1 == s2:
        return {"winner_id": None, "is_draw": True}
    return {"winner_id": p1_id if s1 > s2 else p2_id, "is_draw": False}


def _handle_draw_guess_text(state: dict, guesser_id: int, text: str, p1_id: int, p2_id: int) -> dict | None:
    target = (state["chosen_word"] or "").strip().lower()
    cleaned = (text or "").strip()
    if not cleaned:
        return None
    is_match = bool(target) and cleaned.lower() == target
    state["guesses"].append({"user_id": guesser_id, "text": cleaned, "correct": is_match})
    if is_match:
        rem = max(5, int(state["round_duration"] - (time.time() - state["round_started_at"])))
        state["scores"][str(guesser_id)] += 100 + rem
        state["scores"][str(state["artist_id"])] += 90
        return _advance_draw_round(state, p1_id, p2_id)
    return None


def _finish_scored_quiz(state: dict, p1_id: int, p2_id: int) -> dict:
    s1 = state["scores"][str(p1_id)]
    s2 = state["scores"][str(p2_id)]
    if s1 == s2:
        return {"winner_id": None, "is_draw": True}
    return {"winner_id": p1_id if s1 > s2 else p2_id, "is_draw": False}


def _apply_connect4_drop(state: dict, actor_id: int, p1_id: int, p2_id: int, col: int) -> dict | None:
    board = state["board"]
    if not (0 <= col < 7):
        return None
    row_to_place = None
    for r in range(5, -1, -1):
        if board[r][col] == 0:
            row_to_place = r
            break
    if row_to_place is None:
        return None
    disc = 1 if actor_id == p1_id else 2
    board[row_to_place][col] = disc
    state["last_cell"] = [row_to_place, col]
    win_cells = _check_connect4_win(board, disc)
    if win_cells:
        state["win_cells"] = win_cells
        return {"winner_id": actor_id, "is_draw": False}
    if all(board[0][c] != 0 for c in range(7)):
        return {"winner_id": None, "is_draw": True}
    state["turn"] = p2_id if actor_id == p1_id else p1_id
    state["bot_next_move_at"] = time.time() + random.uniform(0.9, 1.8)
    return None


def _pick_bot_connect4_col(board: list[list[int]]) -> int | None:
    valid_cols = [c for c in range(7) if board[0][c] == 0]
    if not valid_cols:
        return None

    def sim_drop(col: int, disc: int) -> bool:
        b = [r[:] for r in board]
        for r in range(5, -1, -1):
            if b[r][col] == 0:
                b[r][col] = disc
                return bool(_check_connect4_win(b, disc))
        return False

    for c in valid_cols:
        if sim_drop(c, 2):
            return c
    for c in valid_cols:
        if sim_drop(c, 1):
            return c
    for pref in (3, 2, 4, 1, 5, 0, 6):
        if pref in valid_cols and random.random() < 0.72:
            return pref
    return random.choice(valid_cols)


def _advance_24_round(state: dict, p1_id: int, p2_id: int, now: float) -> dict | None:
    s1 = state["scores"][str(p1_id)]
    s2 = state["scores"][str(p2_id)]
    if s1 >= state["target_wins"] or s2 >= state["target_wins"] or state["round"] >= len(state["puzzles"]):
        if s1 == s2:
            return {"winner_id": None, "is_draw": True}
        return {"winner_id": p1_id if s1 > s2 else p2_id, "is_draw": False}
    state["round"] += 1
    state["round_started_at"] = now
    state["bot_solve_at"] = now + random.uniform(16.0, 29.0)
    return None


def _check_vibe_complete(state: dict, p1_id: int, p2_id: int) -> dict | None:
    p1_key, p2_key = str(p1_id), str(p2_id)
    if state["lie_guesses"][p1_key] is None or state["lie_guesses"][p2_key] is None:
        return None
    state["stage"] = "done"
    # Score lie guessing
    p1_lie = state["truths"][p1_key]["lie_index"]
    p2_lie = state["truths"][p2_key]["lie_index"]
    if state["lie_guesses"][p1_key] == p2_lie:
        state["scores"][p1_key] += 50
    else:
        state["scores"][p2_key] += 40
    if state["lie_guesses"][p2_key] == p1_lie:
        state["scores"][p2_key] += 50
    else:
        state["scores"][p1_key] += 40

    s1, s2 = state["scores"][p1_key], state["scores"][p2_key]
    if s1 == s2:
        return {"winner_id": None, "is_draw": True}
    return {"winner_id": p1_id if s1 > s2 else p2_id, "is_draw": False}


# ---------- Process player action ----------
def apply_game_action(match: dict, user_id: int, payload: dict) -> tuple[bool, str, dict | None]:
    """Validate and apply a player action. Returns (ok, message, finish_outcome_or_None)."""
    if match["status"] != "active":
        return False, "Match already finished.", None

    game_id = match["game_id"]
    state = match["state"]
    p1_id = match["player1_id"]
    p2_id = match["player2_id"]
    p1_key, p2_key = str(p1_id), str(p2_id)
    u_key = str(user_id)
    opp_id = p2_id if user_id == p1_id else p1_id
    action = payload.get("action")
    now = time.time()

    if action == "resign":
        return True, "Resigned match.", {"winner_id": opp_id, "is_draw": False}

    # 1. CHESS
    if game_id == "chess":
        if action != "move":
            return False, "Unknown chess action.", None
        my_color = "w" if state["white_id"] == user_id else "b"
        if state["turn"] != my_color:
            return False, "Wait for your opponent's move.", None
        fr, fc = int(payload.get("fr", -1)), int(payload.get("fc", -1))
        tr, tc = int(payload.get("tr", -1)), int(payload.get("tc", -1))
        promo = str(payload.get("promotion", "q"))
        ok, msg = make_chess_move(state, fr, fc, tr, tc, promo)
        if not ok:
            return False, msg, None
        state["last_tick"] = now
        state["bot_next_move_at"] = now + random.uniform(1.2, 2.8)
        if state["result"] == "checkmate":
            w_id = state["white_id"] if state["winner_color"] == "w" else state["black_id"]
            return True, msg, {"winner_id": w_id, "is_draw": False}
        if state["result"] == "stalemate":
            return True, msg, {"winner_id": None, "is_draw": True}
        return True, msg, None

    # 2. BATTLESHIP
    if game_id == "battleship":
        if action == "place_fleet":
            if state["phase"] != "setup":
                return False, "Battle already started.", None
            ships = payload.get("ships")
            if not ships:
                ships = _random_battleship_fleet()
            # Validate 5 ships with exact sizes & no overlap
            if len(ships) != len(BATTLESHIP_FLEET):
                return False, "Place all 5 ships first.", None
            seen_cells = set()
            for idx, s in enumerate(ships):
                cells = s.get("cells", [])
                if len(cells) != BATTLESHIP_FLEET[idx]["size"]:
                    return False, "Invalid ship size.", None
                for cr, cc in cells:
                    if not (0 <= cr < 8 and 0 <= cc < 8) or (cr, cc) in seen_cells:
                        return False, "Ships overlap or sit out of bounds.", None
                    seen_cells.add((cr, cc))
            state["ships"][u_key] = ships
            state["ready"][u_key] = True
            if state["ready"][p1_key] and state["ready"][p2_key]:
                state["phase"] = "battle"
                state["last_event"] = "Both fleets locked! Player 1 fires first."
            return True, "Fleet locked!", None

        if action == "fire":
            if state["phase"] != "battle":
                return False, "Lock in both fleets first.", None
            if state["turn"] != user_id:
                return False, "Not your turn to fire.", None
            r, c = int(payload.get("r", -1)), int(payload.get("c", -1))
            if not (0 <= r < 8 and 0 <= c < 8):
                return False, "Target out of radar bounds.", None
            if any(s["r"] == r and s["c"] == c for s in state["shots"][u_key]):
                return False, "You already fired at those coordinates.", None
            outcome = _apply_battleship_shot(state, user_id, opp_id, r, c)
            return True, state["last_event"], outcome
        return False, "Invalid Battleship action.", None

    # 3. WORDLE DUEL
    if game_id == "wordle":
        if action != "guess":
            return False, "Unknown Wordle action.", None
        pst = state["players"][u_key]
        if pst["solved"] or pst["failed"]:
            return False, "You already completed this board.", None
        guess = (payload.get("word") or "").strip().upper()
        if len(guess) != 5 or not guess.isalpha():
            return False, "Enter a valid 5-letter word.", None
        fb = _score_wordle_guess(guess, state["target"])
        pst["guesses"].append({"word": guess, "feedback": fb})
        if guess == state["target"]:
            pst["solved"] = True
            pst["finish_time"] = now - state["started_at"]
        elif len(pst["guesses"]) >= 6:
            pst["failed"] = True
            pst["finish_time"] = now - state["started_at"]
        outcome = _evaluate_wordle_finish(state, p1_id, p2_id)
        return True, "Solved!" if pst["solved"] else "Guess submitted", outcome

    # 4. DRAW & GUESS
    if game_id == "draw_guess":
        if action == "pick_word":
            if user_id != state["artist_id"]:
                return False, "Only the artist picks the word.", None
            word = payload.get("word")
            choice = next((c for c in state["word_choices"] if c["word"] == word), None)
            if not choice:
                return False, "Invalid word choice.", None
            state["chosen_word"] = choice["word"]
            state["hint"] = choice["hint"]
            return True, "Word selected!", None

        if action == "draw":
            if user_id != state["artist_id"]:
                return False, "Only the artist can draw.", None
            strokes = payload.get("strokes", [])
            if isinstance(strokes, list):
                state["strokes"].extend(strokes[:30])
            return True, "Strokes added", None

        if action == "clear":
            if user_id != state["artist_id"]:
                return False, "Only the artist can clear.", None
            state["strokes"] = []
            return True, "Canvas cleared", None

        if action == "undo":
            if user_id != state["artist_id"]:
                return False, "Only the artist can undo.", None
            if state["strokes"]:
                state["strokes"].pop()
            return True, "Undid last stroke", None

        if action == "guess":
            if user_id != state["guesser_id"]:
                return False, "Artist cannot guess.", None
            outcome = _handle_draw_guess_text(state, user_id, payload.get("text", ""), p1_id, p2_id)
            return True, "Guess checked", outcome

        return False, "Invalid Draw & Guess action.", None

    # 5 & 6. QUIZ ARENA & CODE OUTPUT PREDICTOR
    if game_id in ("quiz", "code_output"):
        if action != "answer":
            return False, "Unknown action.", None
        idx = state["current_idx"]
        if state["reveal_until"] is not None or idx >= len(state["questions"]):
            return False, "Round is transitioning.", None
        if str(idx) in state["answers"][u_key]:
            return False, "You already answered this question.", None
        choice = int(payload.get("choice", -1))
        if choice not in (0, 1, 2, 3):
            return False, "Pick option A, B, C, or D.", None
        q = state["questions"][idx]
        elapsed = now - state["q_started_at"]
        is_correct = choice == q["ans"]
        pts = (100 + max(0, int((state["q_duration"] - elapsed) * (50 / state["q_duration"])))) if is_correct else 0
        state["answers"][u_key][str(idx)] = {"choice": choice, "correct": is_correct, "pts": pts}
        state["scores"][u_key] += pts
        if str(idx) in state["answers"][p1_key] and str(idx) in state["answers"][p2_key]:
            state["reveal_until"] = now + 2.2
        return True, "Answer locked!", None

    # 7. TYPING RACE
    if game_id == "typing":
        if action != "progress":
            return False, "Unknown typing action.", None
        if now < state["start_at"]:
            return True, "Waiting for countdown", None
        total_len = len(state["prompt"])
        chars = max(0, min(total_len, int(payload.get("chars", 0))))
        wpm = max(0, min(260, int(payload.get("wpm", 0))))
        acc = max(0, min(100, int(payload.get("accuracy", 100))))
        pst = state["players"][u_key]
        pst["chars"] = chars
        pst["wpm"] = wpm
        pst["accuracy"] = acc
        if chars >= total_len and not pst["finished"]:
            pst["finished"] = True
            pst["finish_at"] = now
        p1_fin = state["players"][p1_key]["finished"]
        p2_fin = state["players"][p2_key]["finished"]
        if p1_fin and p2_fin:
            s1 = state["players"][p1_key]["wpm"] * (state["players"][p1_key]["accuracy"] / 100.0)
            s2 = state["players"][p2_key]["wpm"] * (state["players"][p2_key]["accuracy"] / 100.0)
            return True, "Race finished!", {"winner_id": p1_id if s1 >= s2 else p2_id, "is_draw": False}
        return True, "Updated", None

    # 8. CONNECT FOUR
    if game_id == "connect4":
        if action != "drop":
            return False, "Unknown Connect4 action.", None
        if state["turn"] != user_id:
            return False, "Wait for your turn.", None
        col = int(payload.get("col", -1))
        if not (0 <= col < 7) or state["board"][0][col] != 0:
            return False, "Column is full or invalid.", None
        outcome = _apply_connect4_drop(state, user_id, p1_id, p2_id, col)
        return True, "Disc dropped!", outcome

    # 9. 24 GAME
    if game_id == "game24":
        if action == "skip":
            puz = state["puzzles"][state["round"] - 1]
            state["last_solution"] = f"Skipped! Sample solution: {puz['sol']} = 24"
            outcome = _advance_24_round(state, p1_id, p2_id, now)
            return True, "Round skipped", outcome
        if action != "submit":
            return False, "Unknown 24 Game action.", None
        puz = state["puzzles"][state["round"] - 1]
        ok, val, msg = _eval_24_expr(payload.get("expr", ""), puz["nums"])
        if not ok:
            return False, msg, None
        state["scores"][u_key] += 1
        state["last_solution"] = f"Solved! {payload.get('expr')} = 24"
        outcome = _advance_24_round(state, p1_id, p2_id, now)
        return True, "24! Point awarded!", outcome

    # 10. VIBE CHECK
    if game_id == "vibe_check":
        if action == "this_or_that":
            answers = payload.get("choices", {})
            for d in state["dilemmas"]:
                val = answers.get(d["id"])
                if val not in ("a", "b"):
                    return False, "Answer all 3 dilemmas!", None
            state["choices"][u_key] = {d["id"]: answers[d["id"]] for d in state["dilemmas"]}
            if len(state["choices"][p1_key]) == 3 and len(state["choices"][p2_key]) == 3:
                matches = sum(
                    1
                    for d in state["dilemmas"]
                    if state["choices"][p1_key].get(d["id"]) == state["choices"][p2_key].get(d["id"])
                )
                state["vibe_pct"] = int(45 + matches * 18)
                state["scores"][p1_key] += matches * 30
                state["scores"][p2_key] += matches * 30
                state["stage"] = "two_truths"
            return True, "Choices locked!", None

        if action == "two_truths":
            stmts = [str(s).strip() for s in (payload.get("statements") or [])]
            lie_idx = int(payload.get("lie_index", -1))
            if len(stmts) != 3 or any(len(s) < 3 for s in stmts) or lie_idx not in (0, 1, 2):
                return False, "Write 3 statements and mark which one is the lie.", None
            state["truths"][u_key] = {"statements": stmts, "lie_index": lie_idx}
            if state["truths"][p1_key] and state["truths"][p2_key]:
                state["stage"] = "guess_lie"
            return True, "Statements saved!", None

        if action == "guess_lie":
            if state["stage"] != "guess_lie":
                return False, "Wait for both players to submit statements.", None
            g_idx = int(payload.get("guess_index", -1))
            if g_idx not in (0, 1, 2):
                return False, "Pick statement 1, 2, or 3.", None
            state["lie_guesses"][u_key] = g_idx
            outcome = _check_vibe_complete(state, p1_id, p2_id)
            return True, "Guess recorded!", outcome

        return False, "Unknown Vibe Check action.", None

    return False, "Unsupported game.", None


# ---------- View Masking per Player ----------
def build_player_view(match: dict, viewer_id: int) -> dict:
    """Return a clean, cheat-proof game view tailored to `viewer_id`."""
    game_id = match["game_id"]
    raw = match["state"]
    p1_id = match["player1_id"]
    p2_id = match["player2_id"]
    opp_id = p2_id if viewer_id == p1_id else p1_id
    v_key, o_key = str(viewer_id), str(opp_id)
    finished = match["status"] != "active"
    now = time.time()

    if game_id == "chess":
        my_color = "w" if raw["white_id"] == viewer_id else "b"
        legal_moves = {}
        if not finished and raw["turn"] == my_color:
            legal_moves = get_legal_moves_map(raw["board"], my_color, raw["castling"], raw["en_passant"])
        return {
            "board": raw["board"],
            "turn": raw["turn"],
            "my_color": my_color,
            "in_check": raw["in_check"],
            "last_move": raw["last_move"],
            "moves": raw["moves"],
            "captured": raw["captured"],
            "clocks": raw["clocks"],
            "legal_moves": legal_moves,
            "result": raw["result"],
        }

    if game_id == "battleship":
        my_shots = raw["shots"][v_key]
        opp_shots = raw["shots"][o_key]
        opp_ships = raw["ships"][o_key] or []
        sunk_names = {s["sunk"] for s in my_shots if s.get("sunk")}
        revealed_opp_ships = [s for s in opp_ships if finished or s["name"] in sunk_names]
        return {
            "phase": raw["phase"],
            "turn": raw["turn"],
            "my_ships": raw["ships"][v_key],
            "my_ready": raw["ready"][v_key],
            "opp_ready": raw["ready"][o_key],
            "my_shots": my_shots,
            "opp_shots": opp_shots,
            "revealed_opp_ships": revealed_opp_ships,
            "sunk_count": len(sunk_names),
            "last_event": raw["last_event"],
        }

    if game_id == "wordle":
        my_p = raw["players"][v_key]
        opp_p = raw["players"][o_key]
        return {
            "my_guesses": my_p["guesses"],
            "my_solved": my_p["solved"],
            "my_failed": my_p["failed"],
            "opp_grid": [g["feedback"] for g in opp_p["guesses"]],
            "opp_solved": opp_p["solved"],
            "opp_failed": opp_p["failed"],
            "target": raw["target"] if (finished or my_p["solved"] or my_p["failed"]) else None,
            "elapsed": int(now - raw["started_at"]),
        }

    if game_id == "draw_guess":
        is_artist = raw["artist_id"] == viewer_id
        word = raw["chosen_word"]
        masked = " ".join("_" if ch != " " else "  " for ch in word) if word else ""
        return {
            "round": raw["round"],
            "is_artist": is_artist,
            "artist_id": raw["artist_id"],
            "word_choices": raw["word_choices"] if (is_artist and not word) else [],
            "word": word if (is_artist or finished or raw["round_ended"]) else None,
            "word_mask": masked,
            "hint": raw["hint"],
            "strokes": raw["strokes"],
            "guesses": raw["guesses"],
            "scores": raw["scores"],
            "time_left": max(0, int(raw["round_duration"] - (now - raw["round_started_at"]))),
        }

    if game_id in ("quiz", "code_output"):
        idx = min(raw["current_idx"], len(raw["questions"]) - 1)
        q = raw["questions"][idx]
        my_ans = raw["answers"][v_key].get(str(idx))
        opp_ans = raw["answers"][o_key].get(str(idx))
        reveal = raw["reveal_until"] is not None or my_ans is not None or finished
        safe_q = {k: v for k, v in q.items() if k not in ("ans", "exp") or reveal}
        return {
            "total": len(raw["questions"]),
            "current_idx": idx,
            "question": safe_q,
            "my_answer": my_ans,
            "opp_answered": opp_ans is not None,
            "opp_answer": opp_ans if reveal else None,
            "scores": raw["scores"],
            "reveal": reveal,
            "time_left": 0 if raw["reveal_until"] else max(0, int(raw["q_duration"] - (now - raw["q_started_at"]))),
        }

    if game_id == "typing":
        return {
            "prompt": raw["prompt"],
            "countdown": max(0, round(raw["start_at"] - now, 1)),
            "started": now >= raw["start_at"],
            "me": raw["players"][v_key],
            "opp": raw["players"][o_key],
        }

    if game_id == "connect4":
        return {
            "board": raw["board"],
            "turn": raw["turn"],
            "my_disc": 1 if viewer_id == raw["player1_id"] else 2,
            "last_cell": raw["last_cell"],
            "win_cells": raw["win_cells"],
        }

    if game_id == "game24":
        puz = raw["puzzles"][raw["round"] - 1]
        return {
            "round": raw["round"],
            "nums": puz["nums"],
            "scores": raw["scores"],
            "target_wins": raw["target_wins"],
            "last_solution": raw["last_solution"],
            "time_left": max(0, int(raw["round_duration"] - (now - raw["round_started_at"]))),
        }

    if game_id == "vibe_check":
        opp_truths = raw["truths"][o_key]
        masked_opp_truths = None
        if opp_truths:
            masked_opp_truths = {
                "statements": opp_truths["statements"],
                "lie_index": opp_truths["lie_index"] if finished else None,
            }
        return {
            "stage": raw["stage"],
            "dilemmas": raw["dilemmas"],
            "my_choices": raw["choices"][v_key],
            "opp_choices": raw["choices"][o_key] if raw["stage"] != "this_or_that" else {},
            "vibe_pct": raw["vibe_pct"],
            "my_truths": raw["truths"][v_key],
            "opp_truths": masked_opp_truths,
            "my_lie_guess": raw["lie_guesses"][v_key],
            "opp_lie_guess": raw["lie_guesses"][o_key] if finished else None,
            "scores": raw["scores"],
        }

    return raw
