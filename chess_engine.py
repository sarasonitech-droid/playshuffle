"""Complete server-authoritative Chess Blitz engine (legal moves, castling, en passant, promotion, checkmate/stalemate)."""

import copy
import random


def initial_chess_board() -> list[list[str]]:
    return [
        ["r", "n", "b", "q", "k", "b", "n", "r"],
        ["p", "p", "p", "p", "p", "p", "p", "p"],
        ["", "", "", "", "", "", "", ""],
        ["", "", "", "", "", "", "", ""],
        ["", "", "", "", "", "", "", ""],
        ["", "", "", "", "", "", "", ""],
        ["P", "P", "P", "P", "P", "P", "P", "P"],
        ["R", "N", "B", "Q", "K", "B", "N", "R"],
    ]


def piece_color(piece: str) -> str | None:
    if not piece:
        return None
    return "w" if piece.isupper() else "b"


def in_bounds(r: int, c: int) -> bool:
    return 0 <= r < 8 and 0 <= c < 8


def find_king(board: list[list[str]], color: str) -> tuple[int, int] | None:
    target = "K" if color == "w" else "k"
    for r in range(8):
        for c in range(8):
            if board[r][c] == target:
                return (r, c)
    return None


def is_square_attacked(board: list[list[str]], tr: int, tc: int, by_color: str) -> bool:
    # Pawns
    pawn_dir = -1 if by_color == "w" else 1
    pawn_char = "P" if by_color == "w" else "p"
    # A white pawn at (r, c) attacks (r - 1, c +- 1), so check (tr - pawn_dir, tc +- 1)
    pr = tr - pawn_dir
    for dc in (-1, 1):
        pc = tc + dc
        if in_bounds(pr, pc) and board[pr][pc] == pawn_char:
            return True

    # Knights
    knight_char = "N" if by_color == "w" else "n"
    for dr, dc in ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)):
        nr, nc = tr + dr, tc + dc
        if in_bounds(nr, nc) and board[nr][nc] == knight_char:
            return True

    # Kings
    king_char = "K" if by_color == "w" else "k"
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            kr, kc = tr + dr, tc + dc
            if in_bounds(kr, kc) and board[kr][kc] == king_char:
                return True

    # Rook / Queen orthogonal
    orth_chars = ("R", "Q") if by_color == "w" else ("r", "q")
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = tr + dr, tc + dc
        while in_bounds(nr, nc):
            p = board[nr][nc]
            if p:
                if p in orth_chars:
                    return True
                break
            nr += dr
            nc += dc

    # Bishop / Queen diagonal
    diag_chars = ("B", "Q") if by_color == "w" else ("b", "q")
    for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        nr, nc = tr + dr, tc + dc
        while in_bounds(nr, nc):
            p = board[nr][nc]
            if p:
                if p in diag_chars:
                    return True
                break
            nr += dr
            nc += dc

    return False


def is_in_check(board: list[list[str]], color: str) -> bool:
    king_pos = find_king(board, color)
    if not king_pos:
        return False
    opp = "b" if color == "w" else "w"
    return is_square_attacked(board, king_pos[0], king_pos[1], opp)


def _pseudo_moves(
    board: list[list[str]],
    r: int,
    c: int,
    castling: dict,
    en_passant: list[int] | None,
) -> list[tuple[int, int]]:
    piece = board[r][c]
    if not piece:
        return []
    color = piece_color(piece)
    opp = "b" if color == "w" else "w"
    ptype = piece.lower()
    moves = []

    if ptype == "p":
        direction = -1 if color == "w" else 1
        start_row = 6 if color == "w" else 1
        nr = r + direction
        if in_bounds(nr, c) and board[nr][c] == "":
            moves.append((nr, c))
            nr2 = r + 2 * direction
            if r == start_row and board[nr2][c] == "":
                moves.append((nr2, c))
        for dc in (-1, 1):
            nc = c + dc
            if in_bounds(nr, nc):
                target = board[nr][nc]
                if target and piece_color(target) == opp:
                    moves.append((nr, nc))
                elif en_passant and en_passant[0] == nr and en_passant[1] == nc:
                    moves.append((nr, nc))

    elif ptype == "n":
        for dr, dc in ((-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)):
            nr, nc = r + dr, c + dc
            if in_bounds(nr, nc) and piece_color(board[nr][nc]) != color:
                moves.append((nr, nc))

    elif ptype in ("b", "r", "q"):
        dirs = []
        if ptype in ("b", "q"):
            dirs.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])
        if ptype in ("r", "q"):
            dirs.extend([(-1, 0), (1, 0), (0, -1), (0, 1)])
        for dr, dc in dirs:
            nr, nc = r + dr, c + dc
            while in_bounds(nr, nc):
                t = board[nr][nc]
                if not t:
                    moves.append((nr, nc))
                else:
                    if piece_color(t) == opp:
                        moves.append((nr, nc))
                    break
                nr += dr
                nc += dc

    elif ptype == "k":
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if in_bounds(nr, nc) and piece_color(board[nr][nc]) != color:
                    moves.append((nr, nc))
        # Castling
        home_row = 7 if color == "w" else 0
        if r == home_row and c == 4 and not is_square_attacked(board, home_row, 4, opp):
            ks_key = "K" if color == "w" else "k"
            qs_key = "Q" if color == "w" else "q"
            rook_char = "R" if color == "w" else "r"
            if castling.get(ks_key) and board[home_row][7] == rook_char:
                if board[home_row][5] == "" and board[home_row][6] == "":
                    if not is_square_attacked(board, home_row, 5, opp) and not is_square_attacked(board, home_row, 6, opp):
                        moves.append((home_row, 6))
            if castling.get(qs_key) and board[home_row][0] == rook_char:
                if board[home_row][1] == "" and board[home_row][2] == "" and board[home_row][3] == "":
                    if not is_square_attacked(board, home_row, 3, opp) and not is_square_attacked(board, home_row, 2, opp):
                        moves.append((home_row, 2))

    return moves


def _apply_raw_move(
    board: list[list[str]],
    fr: int,
    fc: int,
    tr: int,
    tc: int,
    castling: dict,
    en_passant: list[int] | None,
    promotion: str = "q",
):
    nb = [row[:] for row in board]
    ncast = dict(castling)
    piece = nb[fr][fc]
    color = piece_color(piece)
    ptype = piece.lower()
    captured = nb[tr][tc]
    new_ep = None

    # En passant capture
    if ptype == "p" and en_passant and tr == en_passant[0] and tc == en_passant[1] and nb[tr][tc] == "":
        cap_r = fr
        captured = nb[cap_r][tc]
        nb[cap_r][tc] = ""

    nb[tr][tc] = piece
    nb[fr][fc] = ""

    # Double pawn push -> set en passant target
    if ptype == "p" and abs(tr - fr) == 2:
        new_ep = [(fr + tr) // 2, fc]

    # Promotion
    if ptype == "p" and (tr == 0 or tr == 7):
        promo_char = promotion.lower() if promotion.lower() in ("q", "r", "b", "n") else "q"
        nb[tr][tc] = promo_char.upper() if color == "w" else promo_char

    # Castling rook move
    if ptype == "k" and abs(tc - fc) == 2:
        home_row = fr
        if tc == 6:
            nb[home_row][5] = nb[home_row][7]
            nb[home_row][7] = ""
        elif tc == 2:
            nb[home_row][3] = nb[home_row][0]
            nb[home_row][0] = ""

    # Update castling rights
    if piece == "K":
        ncast["K"] = False
        ncast["Q"] = False
    elif piece == "k":
        ncast["k"] = False
        ncast["q"] = False
    if (fr, fc) == (7, 7) or (tr, tc) == (7, 7):
        ncast["K"] = False
    if (fr, fc) == (7, 0) or (tr, tc) == (7, 0):
        ncast["Q"] = False
    if (fr, fc) == (0, 7) or (tr, tc) == (0, 7):
        ncast["k"] = False
    if (fr, fc) == (0, 0) or (tr, tc) == (0, 0):
        ncast["q"] = False

    return nb, ncast, new_ep, captured


def get_legal_moves_map(board: list[list[str]], color: str, castling: dict, en_passant: list[int] | None) -> dict[str, list[list[int]]]:
    legal = {}
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if piece_color(p) != color:
                continue
            valid_targets = []
            for tr, tc in _pseudo_moves(board, r, c, castling, en_passant):
                nb, _, _, _ = _apply_raw_move(board, r, c, tr, tc, castling, en_passant)
                if not is_in_check(nb, color):
                    valid_targets.append([tr, tc])
            if valid_targets:
                legal[f"{r},{c}"] = valid_targets
    return legal


def coord_to_alg(r: int, c: int) -> str:
    return f"{'abcdefgh'[c]}{8 - r}"


def make_chess_move(state: dict, fr: int, fc: int, tr: int, tc: int, promotion: str = "q") -> tuple[bool, str]:
    board = state["board"]
    turn = state["turn"]
    piece = board[fr][fc] if in_bounds(fr, fc) else ""
    if not piece or piece_color(piece) != turn:
        return False, "Invalid piece selected."

    legal_map = get_legal_moves_map(board, turn, state["castling"], state["en_passant"])
    targets = legal_map.get(f"{fr},{fc}", [])
    if [tr, tc] not in targets:
        return False, "Illegal chess move."

    nb, ncast, new_ep, captured = _apply_raw_move(
        board, fr, fc, tr, tc, state["castling"], state["en_passant"], promotion
    )
    next_turn = "b" if turn == "w" else "w"
    in_chk = is_in_check(nb, next_turn)
    next_legal = get_legal_moves_map(nb, next_turn, ncast, new_ep)

    notation = f"{'' if piece.lower() == 'p' else piece.upper()}{coord_to_alg(fr, fc)}{'x' if captured else '-'}{coord_to_alg(tr, tc)}"
    if in_chk:
        notation += "#" if not next_legal else "+"

    state["board"] = nb
    state["castling"] = ncast
    state["en_passant"] = new_ep
    state["turn"] = next_turn
    state["in_check"] = in_chk
    state["last_move"] = [[fr, fc], [tr, tc]]
    state["moves"].append(notation)
    if captured:
        state["captured"].append(captured)

    if not next_legal:
        if in_chk:
            state["result"] = "checkmate"
            state["winner_color"] = turn
        else:
            state["result"] = "stalemate"
            state["winner_color"] = None
    return True, notation


PIECE_VALS = {"p": 10, "n": 32, "b": 33, "r": 50, "q": 90, "k": 900}


def pick_bot_chess_move(state: dict) -> tuple[int, int, int, int] | None:
    """Fast 1-ply tactical heuristic for campus peer blitz play."""
    board = state["board"]
    color = state["turn"]
    opp = "b" if color == "w" else "w"
    legal_map = get_legal_moves_map(board, color, state["castling"], state["en_passant"])
    best_score = -10**9
    best_moves = []

    for key, targets in legal_map.items():
        fr, fc = map(int, key.split(","))
        piece = board[fr][fc]
        for tr, tc in targets:
            score = random.uniform(0, 2.5)
            target_piece = board[tr][tc]
            if target_piece:
                score += PIECE_VALS.get(target_piece.lower(), 0) * 1.2
            # Center bonus
            if 2 <= tr <= 5 and 2 <= tc <= 5:
                score += 4
            if 3 <= tr <= 4 and 3 <= tc <= 4:
                score += 3
            nb, ncast, new_ep, _ = _apply_raw_move(
                board, fr, fc, tr, tc, state["castling"], state["en_passant"]
            )
            if is_in_check(nb, opp):
                score += 12
                if not get_legal_moves_map(nb, opp, ncast, new_ep):
                    score += 10000
            # Avoid leaving moved piece hanging on an attacked square if not defended
            if is_square_attacked(nb, tr, tc, opp):
                score -= PIECE_VALS.get(piece.lower(), 0) * 0.7
            if score > best_score:
                best_score = score
                best_moves = [(fr, fc, tr, tc)]
            elif abs(score - best_score) < 0.01:
                best_moves.append((fr, fc, tr, tc))

    return random.choice(best_moves) if best_moves else None
