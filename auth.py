"""JWT Authentication, @mitsgwl.ac.in validation, and Email OTP verification."""

import json
import random
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import wraps

import jwt
from flask import Blueprint, g, jsonify, make_response, request
from werkzeug.security import check_password_hash, generate_password_hash

from config import (
    ALLOWED_EMAIL_DOMAIN,
    BRANCH_OPTIONS,
    INTEREST_CATALOG,
    JWT_ALGORITHM,
    JWT_EXPIRY_HOURS,
    JWT_SECRET,
    OTP_EXPIRY_MINUTES,
    SMTP_FROM,
    SMTP_HOST,
    SMTP_PASS,
    SMTP_PORT,
    SMTP_USER,
    YEAR_OPTIONS,
)
from database import get_db, utc_now_iso, xp_to_level_info

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@mitsgwl\.ac\.in$", re.IGNORECASE)


def normalize_mits_email(email: str) -> str:
    return (email or "").strip().lower()


def is_valid_mits_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match(normalize_mits_email(email)))


def _send_otp_email(to_email: str, code: str, full_name: str) -> bool:
    """Send OTP via SMTP when configured; returns True if SMTP sent, False if local relay mode."""
    if not SMTP_HOST or not SMTP_USER:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = f"PlayShuffle MITS Gwalior Verification Code: {code}"
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg.set_content(
            f"Hi {full_name},\n\n"
            f"Your PlayShuffle (@mitsgwl.ac.in) verification OTP is: {code}\n"
            f"This code expires in {OTP_EXPIRY_MINUTES} minutes.\n\n"
            "Shuffle the game. Meet someone new.\n"
            "— PlayShuffle Campus Arena, MITS Gwalior"
        )
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
        return True
    except Exception:
        return False


def _issue_otp(conn, email: str, full_name: str) -> dict:
    code = f"{random.randint(100000, 999999)}"
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(minutes=OTP_EXPIRY_MINUTES)).isoformat()
    conn.execute("UPDATE otp_codes SET used = 1 WHERE email = ? AND used = 0", (email,))
    conn.execute(
        "INSERT INTO otp_codes (email, code, expires_at, used, created_at) VALUES (?, ?, ?, 0, ?)",
        (email, code, expires_at, now.isoformat()),
    )
    smtp_sent = _send_otp_email(email, code, full_name)
    return {"smtp_sent": smtp_sent, "dev_otp": None if smtp_sent else code}


def create_jwt_token(user_id: int, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=JWT_EXPIRY_HOURS)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_jwt_from_request() -> dict | None:
    token = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif request.cookies.get("playshuffle_jwt"):
        token = request.cookies.get("playshuffle_jwt")
    if not token:
        return None
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def jwt_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        payload = decode_jwt_from_request()
        if not payload:
            return jsonify({"error": "Authentication required. Please log in with your @mitsgwl.ac.in account."}), 401
        user_id = int(payload["sub"])
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user or not user["is_verified"]:
            return jsonify({"error": "Account not found or not verified."}), 401
        g.current_user = dict(user)
        return fn(*args, **kwargs)

    return wrapper


def serialize_user_private(row: dict) -> dict:
    """Serialize logged-in student's own profile including private fields."""
    lvl = xp_to_level_info(row["xp"])
    interests = json.loads(row["interests_json"] or "[]")
    gp = row["games_played"] or 0
    win_rate = round((row["wins"] / gp) * 100, 1) if gp > 0 else 0.0
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "branch": row["branch"],
        "year": row["year"],
        "bio": row["bio"],
        "interests": interests,
        "avatar_emoji": row["avatar_emoji"],
        "avatar_color": row["avatar_color"],
        "contact_handle": row["contact_handle"],
        "xp": row["xp"],
        "level_info": lvl,
        "games_played": gp,
        "wins": row["wins"],
        "losses": row["losses"],
        "draws": row["draws"],
        "win_rate": win_rate,
    }


def serialize_user_public(row: dict, include_contact: bool = False) -> dict:
    """Serialize another student's profile. Contact details NEVER exposed without mutual consent."""
    lvl = xp_to_level_info(row["xp"])
    interests = json.loads(row["interests_json"] or "[]")
    gp = row["games_played"] or 0
    win_rate = round((row["wins"] / gp) * 100, 1) if gp > 0 else 0.0
    data = {
        "id": row["id"],
        "full_name": row["full_name"],
        "branch": row["branch"],
        "year": row["year"],
        "bio": row["bio"],
        "interests": interests,
        "avatar_emoji": row["avatar_emoji"],
        "avatar_color": row["avatar_color"],
        "xp": row["xp"],
        "level_info": lvl,
        "games_played": gp,
        "wins": row["wins"],
        "win_rate": win_rate,
    }
    if include_contact:
        data["email"] = row["email"]
        data["contact_handle"] = row["contact_handle"]
    return data


@auth_bp.route("/meta", methods=["GET"])
def auth_meta():
    return jsonify(
        {
            "allowed_domain": ALLOWED_EMAIL_DOMAIN,
            "branches": BRANCH_OPTIONS,
            "years": YEAR_OPTIONS,
            "interests": INTEREST_CATALOG,
        }
    )


@auth_bp.route("/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}
    email = normalize_mits_email(data.get("email", ""))
    password = data.get("password", "")
    full_name = (data.get("full_name") or "").strip()
    branch = (data.get("branch") or "CSE").strip()
    year = (data.get("year") or "2nd Year").strip()
    interests = data.get("interests") or []
    avatar_emoji = (data.get("avatar_emoji") or "⚡").strip()[:4]
    avatar_color = (data.get("avatar_color") or "#7c3aed").strip()

    if not is_valid_mits_email(email):
        return jsonify({"error": "Only official @mitsgwl.ac.in student emails are allowed."}), 400
    if len(full_name) < 2:
        return jsonify({"error": "Please enter your full name."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if not isinstance(interests, list):
        interests = []
    interests = [str(i) for i in interests if str(i) in INTEREST_CATALOG][:6]

    now = utc_now_iso()
    pw_hash = generate_password_hash(password)

    with get_db() as conn:
        existing = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if existing and existing["is_verified"]:
            return jsonify({"error": "This @mitsgwl.ac.in email is already registered. Please log in."}), 409
        if existing and not existing["is_verified"]:
            conn.execute(
                """
                UPDATE users
                SET password_hash=?, full_name=?, branch=?, year=?, interests_json=?, avatar_emoji=?, avatar_color=?
                WHERE id=?
                """,
                (pw_hash, full_name, branch, year, json.dumps(interests), avatar_emoji, avatar_color, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO users (
                    email, password_hash, full_name, branch, year, interests_json,
                    avatar_emoji, avatar_color, is_verified, is_bot, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
                """,
                (email, pw_hash, full_name, branch, year, json.dumps(interests), avatar_emoji, avatar_color, now),
            )
        otp_info = _issue_otp(conn, email, full_name)

    return jsonify(
        {
            "message": f"OTP sent to {email}. Verify to activate your PlayShuffle account.",
            "email": email,
            "smtp_sent": otp_info["smtp_sent"],
            "dev_otp": otp_info["dev_otp"],
        }
    ), 201


@auth_bp.route("/resend-otp", methods=["POST"])
def resend_otp():
    data = request.get_json(silent=True) or {}
    email = normalize_mits_email(data.get("email", ""))
    if not is_valid_mits_email(email):
        return jsonify({"error": "Invalid @mitsgwl.ac.in email."}), 400
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            return jsonify({"error": "No pending registration found for this email."}), 404
        if user["is_verified"]:
            return jsonify({"error": "Account is already verified. Please log in."}), 400
        otp_info = _issue_otp(conn, email, user["full_name"])
    return jsonify(
        {
            "message": f"A fresh 6-digit OTP has been sent to {email}.",
            "smtp_sent": otp_info["smtp_sent"],
            "dev_otp": otp_info["dev_otp"],
        }
    )


@auth_bp.route("/verify-otp", methods=["POST"])
def verify_otp():
    data = request.get_json(silent=True) or {}
    email = normalize_mits_email(data.get("email", ""))
    code = (data.get("otp") or "").strip()

    if not is_valid_mits_email(email) or len(code) != 6:
        return jsonify({"error": "Provide a valid @mitsgwl.ac.in email and 6-digit OTP."}), 400

    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            return jsonify({"error": "Account not found."}), 404

        otp_row = conn.execute(
            "SELECT * FROM otp_codes WHERE email = ? AND code = ? AND used = 0 ORDER BY id DESC LIMIT 1",
            (email, code),
        ).fetchone()
        if not otp_row:
            return jsonify({"error": "Invalid OTP code. Please check and try again."}), 400

        exp = datetime.fromisoformat(otp_row["expires_at"])
        if datetime.now(timezone.utc) > exp:
            return jsonify({"error": "OTP expired. Click Resend OTP to get a new code."}), 400

        conn.execute("UPDATE otp_codes SET used = 1 WHERE id = ?", (otp_row["id"],))
        conn.execute("UPDATE users SET is_verified = 1 WHERE id = ?", (user["id"],))
        updated_user = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())

    token = create_jwt_token(updated_user["id"], updated_user["email"])
    resp = make_response(
        jsonify(
            {
                "message": "Email verified! Welcome to PlayShuffle.",
                "token": token,
                "user": serialize_user_private(updated_user),
            }
        )
    )
    resp.set_cookie("playshuffle_jwt", token, httponly=True, samesite="Lax", max_age=JWT_EXPIRY_HOURS * 3600)
    return resp


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    email = normalize_mits_email(data.get("email", ""))
    password = data.get("password", "")

    if not is_valid_mits_email(email):
        return jsonify({"error": "Please use your official @mitsgwl.ac.in email."}), 400

    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Incorrect email or password."}), 401
        if not user["is_verified"]:
            active_otp = conn.execute(
                "SELECT * FROM otp_codes WHERE email = ? AND used = 0 ORDER BY id DESC LIMIT 1",
                (email,),
            ).fetchone()
            if active_otp and datetime.now(timezone.utc) <= datetime.fromisoformat(active_otp["expires_at"]):
                dev_otp = None if (SMTP_HOST and SMTP_USER) else active_otp["code"]
            else:
                otp_info = _issue_otp(conn, email, user["full_name"])
                dev_otp = otp_info["dev_otp"]
            return jsonify(
                {
                    "error": "Email not verified yet. Enter the OTP sent to your MITS email.",
                    "needs_verification": True,
                    "email": email,
                    "dev_otp": dev_otp,
                }
            ), 403
        user_dict = dict(user)

    token = create_jwt_token(user_dict["id"], user_dict["email"])
    resp = make_response(
        jsonify(
            {
                "message": "Welcome back to PlayShuffle!",
                "token": token,
                "user": serialize_user_private(user_dict),
            }
        )
    )
    resp.set_cookie("playshuffle_jwt", token, httponly=True, samesite="Lax", max_age=JWT_EXPIRY_HOURS * 3600)
    return resp


@auth_bp.route("/logout", methods=["POST"])
def logout():
    resp = make_response(jsonify({"message": "Logged out cleanly."}))
    resp.delete_cookie("playshuffle_jwt")
    return resp


@auth_bp.route("/me", methods=["GET"])
@jwt_required
def me():
    return jsonify({"user": serialize_user_private(g.current_user)})
