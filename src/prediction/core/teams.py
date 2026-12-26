"""
core/teams.py — Capa de datos del módulo de equipos (tableros tipo kanban).

Se guarda en un SQLite propio (TEAMS_DB_PATH), junto a users.sqlite.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core import mailer
from core.database import Database
from core.config import OPTIONS

CONFIG = OPTIONS["teams"]
MSG = CONFIG["messages"]
_lock = threading.RLock()
_database: Optional[Database] = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS teams (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS members (
    team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE, username TEXT NOT NULL,
    PRIMARY KEY (team_id, username)
);
CREATE TABLE IF NOT EXISTS boards (
    id TEXT PRIMARY KEY, team_id TEXT NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    name TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS lists (
    id TEXT PRIMARY KEY, board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    name TEXT NOT NULL, position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY, list_id TEXT NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
    board_id TEXT NOT NULL REFERENCES boards(id) ON DELETE CASCADE,
    title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', assignee TEXT NOT NULL DEFAULT '',
    start_date TEXT NOT NULL DEFAULT '', progress INTEGER NOT NULL DEFAULT 0,
    due_date TEXT NOT NULL DEFAULT '', labels TEXT NOT NULL DEFAULT '[]', position INTEGER NOT NULL,
    created_by TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS comments (
    id TEXT PRIMARY KEY, card_id TEXT NOT NULL REFERENCES cards(id) ON DELETE CASCADE,
    author TEXT NOT NULL, body TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


def _sqlite_path() -> Path:
    default = Path(os.getenv("DB_PATH", "data/catalog.sqlite")).with_name("teams.sqlite")
    return Path(os.getenv("TEAMS_DB_PATH", str(default)))


def _sqlite_setup(con: sqlite3.Connection) -> None:
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    _migrate(con)


def db() -> Database:
    global _database
    if _database is None:
        _database = Database(_sqlite_path, _sqlite_setup)
    return _database


def _migrate(con: sqlite3.Connection) -> None:
    columns = {row[1] for row in con.execute("PRAGMA table_info(cards)")}
    for name, ddl in (("start_date", "TEXT NOT NULL DEFAULT ''"), ("progress", "INTEGER NOT NULL DEFAULT 0")):
        if name not in columns:
            con.execute(f"ALTER TABLE cards ADD COLUMN {name} {ddl}")


def _all(sql: str, args: List[Any] = ()) -> List[Dict[str, Any]]:
    return db().all(sql, args)


def _one(sql: str, args: List[Any] = ()) -> Optional[Dict[str, Any]]:
    return db().one(sql, args)


def _purge_cards(where: str, args: List[Any]) -> None:
    db().execute(f"DELETE FROM comments WHERE card_id IN (SELECT id FROM cards WHERE {where})", args)
    db().execute(f"DELETE FROM cards WHERE {where}", args)


def _uid() -> str:
    return uuid.uuid4().hex[:12]


def _text(value: Any, field: str, required: bool = False) -> str:
    text = str(value or "").strip()
    limit = CONFIG["limits"][field]
    if required and not text:
        raise HTTPException(400, MSG["required"])
    if len(text) > limit:
        raise HTTPException(400, MSG["too_long"].format(max=limit))
    return text


def _not_found() -> HTTPException:
    return HTTPException(404, MSG["not_found"])


# ── Acceso ─────────────────────────────────────────────────────────────
def member_team(team_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    team = _one("SELECT * FROM teams WHERE id = ?", [team_id])
    if not team or not _one("SELECT 1 AS x FROM members WHERE team_id = ? AND username = ?", [team_id, user["username"]]):
        raise _not_found()
    return team


def owner_team(team_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    team = member_team(team_id, user)
    if team["owner"] != user["username"] and user["role"] != "admin":
        raise HTTPException(403, MSG["owner_only"])
    return team


def _team_of(table: str, object_id: str) -> str:
    sql = {
        "boards": "SELECT team_id AS t FROM boards WHERE id = ?",
        "lists": "SELECT b.team_id AS t FROM lists l JOIN boards b ON b.id = l.board_id WHERE l.id = ?",
        "cards": "SELECT b.team_id AS t FROM cards c JOIN boards b ON b.id = c.board_id WHERE c.id = ?",
    }[table]
    row = _one(sql, [object_id])
    if not row:
        raise _not_found()
    return row["t"]


def authorize(table: str, object_id: str, user: Dict[str, Any]) -> str:
    team_id = _team_of(table, object_id)
    member_team(team_id, user)
    return team_id


# ── Equipos ────────────────────────────────────────────────────────────
def list_teams(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    return _all(
        """
        SELECT t.id, t.name, t.description, t.owner,
               (SELECT COUNT(*) FROM members m2 WHERE m2.team_id = t.id) AS member_count,
               (SELECT COUNT(*) FROM boards b WHERE b.team_id = t.id) AS board_count
        FROM teams t JOIN members m ON m.team_id = t.id AND m.username = ?
        ORDER BY t.created_at, t.name
        """,
        [user["username"]],
    )


def create_team(user: Dict[str, Any], name: str, description: str) -> Dict[str, Any]:
    if CONFIG["creators"] == "admin" and user["role"] != "admin":
        raise HTTPException(403, MSG["creators_only"])
    name, description = _text(name, "name", True), _text(description, "description")
    count = _one("SELECT COUNT(*) AS n FROM teams WHERE owner = ?", [user["username"]])["n"]
    if count >= CONFIG["limits"]["teams_per_user"]:
        raise HTTPException(400, MSG["limit"])
    team_id = _uid()
    with _lock:
        db().execute("INSERT INTO teams (id, name, description, owner) VALUES (?, ?, ?, ?)", [team_id, name, description, user["username"]])
        db().execute("INSERT INTO members (team_id, username) VALUES (?, ?)", [team_id, user["username"]])
    return {"id": team_id}


def team_detail(team_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    team = member_team(team_id, user)
    members = [r["username"] for r in _all("SELECT username FROM members WHERE team_id = ? ORDER BY username", [team_id])]
    boards = _all(
        """
        SELECT b.id, b.name, (SELECT COUNT(*) FROM cards c WHERE c.board_id = b.id) AS card_count
        FROM boards b WHERE b.team_id = ? ORDER BY b.created_at, b.name
        """,
        [team_id],
    )
    can_manage = team["owner"] == user["username"] or user["role"] == "admin"
    return {**team, "members": members, "boards": boards, "can_manage": can_manage}


def update_team(team_id: str, user: Dict[str, Any], name: Any, description: Any) -> None:
    owner_team(team_id, user)
    db().execute("UPDATE teams SET name = ?, description = ? WHERE id = ?", [_text(name, "name", True), _text(description, "description"), team_id])


def delete_team(team_id: str, user: Dict[str, Any]) -> None:
    owner_team(team_id, user)
    boards = "SELECT id FROM boards WHERE team_id = ?"
    with _lock:
        _purge_cards(f"board_id IN ({boards})", [team_id])
        db().execute(f"DELETE FROM lists WHERE board_id IN ({boards})", [team_id])
        db().execute("DELETE FROM boards WHERE team_id = ?", [team_id])
        db().execute("DELETE FROM members WHERE team_id = ?", [team_id])
        db().execute("DELETE FROM teams WHERE id = ?", [team_id])


def add_member(team_id: str, user: Dict[str, Any], username: str, exists) -> None:
    owner_team(team_id, user)
    username = username.strip().lower()
    if not exists(username):
        raise HTTPException(404, MSG["user_not_found"])
    count = _one("SELECT COUNT(*) AS n FROM members WHERE team_id = ?", [team_id])["n"]
    if count >= CONFIG["limits"]["members_per_team"]:
        raise HTTPException(400, MSG["limit"])
    db().execute("INSERT OR IGNORE INTO members (team_id, username) VALUES (?, ?)", [team_id, username])


def remove_member(team_id: str, user: Dict[str, Any], username: str) -> None:
    team = member_team(team_id, user)
    username = username.strip().lower()
    if username != user["username"]:
        owner_team(team_id, user)
    if username == team["owner"]:
        raise HTTPException(400, MSG["owner_stays"])
    with _lock:
        db().execute("DELETE FROM members WHERE team_id = ? AND username = ?", [team_id, username])
        db().execute(
            "UPDATE cards SET assignee = '' WHERE assignee = ? AND board_id IN (SELECT id FROM boards WHERE team_id = ?)",
            [username, team_id],
        )


# ── Tableros ───────────────────────────────────────────────────────────
def create_board(team_id: str, user: Dict[str, Any], name: str) -> Dict[str, Any]:
    member_team(team_id, user)
    name = _text(name, "name", True)
    if _one("SELECT COUNT(*) AS n FROM boards WHERE team_id = ?", [team_id])["n"] >= CONFIG["limits"]["boards_per_team"]:
        raise HTTPException(400, MSG["limit"])
    board_id = _uid()
    with _lock:
        db().execute("INSERT INTO boards (id, team_id, name) VALUES (?, ?, ?)", [board_id, team_id, name])
        for position, list_name in enumerate(CONFIG["default_lists"]):
            db().execute("INSERT INTO lists (id, board_id, name, position) VALUES (?, ?, ?, ?)", [_uid(), board_id, list_name, position])
    return {"id": board_id}


def rename_board(board_id: str, user: Dict[str, Any], name: str) -> None:
    authorize("boards", board_id, user)
    db().execute("UPDATE boards SET name = ? WHERE id = ?", [_text(name, "name", True), board_id])


def delete_board(board_id: str, user: Dict[str, Any]) -> None:
    owner_team(_team_of("boards", board_id), user)
    with _lock:
        _purge_cards("board_id = ?", [board_id])
        db().execute("DELETE FROM lists WHERE board_id = ?", [board_id])
        db().execute("DELETE FROM boards WHERE id = ?", [board_id])


def board_detail(board_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    team_id = authorize("boards", board_id, user)
    board = _one("SELECT id, name, team_id FROM boards WHERE id = ?", [board_id])
    lists = _all("SELECT id, name, position FROM lists WHERE board_id = ? ORDER BY position", [board_id])
    cards = _all(
        """
        SELECT c.id, c.list_id, c.title, c.description, c.assignee, c.start_date, c.due_date, c.progress, c.labels, c.position,
               (SELECT COUNT(*) FROM comments m WHERE m.card_id = c.id) AS comment_count
        FROM cards c WHERE c.board_id = ? ORDER BY c.position
        """,
        [board_id],
    )
    for card in cards:
        card["labels"] = json.loads(card["labels"])
    for lst in lists:
        lst["cards"] = [c for c in cards if c["list_id"] == lst["id"]]
    members = [r["username"] for r in _all("SELECT username FROM members WHERE team_id = ? ORDER BY username", [team_id])]
    return {**board, "lists": lists, "members": members, "labels": CONFIG["label_colors"]}


# ── Listas ─────────────────────────────────────────────────────────────
def create_list(board_id: str, user: Dict[str, Any], name: str) -> Dict[str, Any]:
    authorize("boards", board_id, user)
    name = _text(name, "name", True)
    count = _one("SELECT COUNT(*) AS n FROM lists WHERE board_id = ?", [board_id])["n"]
    if count >= CONFIG["limits"]["lists_per_board"]:
        raise HTTPException(400, MSG["limit"])
    list_id = _uid()
    db().execute("INSERT INTO lists (id, board_id, name, position) VALUES (?, ?, ?, ?)", [list_id, board_id, name, count])
    return {"id": list_id}


def rename_list(list_id: str, user: Dict[str, Any], name: str) -> None:
    authorize("lists", list_id, user)
    db().execute("UPDATE lists SET name = ? WHERE id = ?", [_text(name, "name", True), list_id])


def delete_list(list_id: str, user: Dict[str, Any]) -> None:
    authorize("lists", list_id, user)
    board_id = _one("SELECT board_id FROM lists WHERE id = ?", [list_id])["board_id"]
    with _lock:
        _purge_cards("list_id = ?", [list_id])
        db().execute("DELETE FROM lists WHERE id = ?", [list_id])
        _renumber("lists", "board_id", board_id)


def _renumber(table: str, parent_column: str, parent_id: str, ids: Optional[List[str]] = None) -> None:
    ordered = ids if ids is not None else [r["id"] for r in _all(f"SELECT id FROM {table} WHERE {parent_column} = ? ORDER BY position", [parent_id])]
    for position, row_id in enumerate(ordered):
        db().execute(f"UPDATE {table} SET position = ? WHERE id = ?", [position, row_id])


def move_list(list_id: str, user: Dict[str, Any], index: int) -> None:
    authorize("lists", list_id, user)
    board_id = _one("SELECT board_id FROM lists WHERE id = ?", [list_id])["board_id"]
    with _lock:
        ids = [r["id"] for r in _all("SELECT id FROM lists WHERE board_id = ? ORDER BY position", [board_id]) if r["id"] != list_id]
        ids.insert(max(0, min(int(index), len(ids))), list_id)
        _renumber("lists", "board_id", board_id, ids)


# ── Tarjetas ───────────────────────────────────────────────────────────
def create_card(list_id: str, user: Dict[str, Any], title: str) -> Dict[str, Any]:
    authorize("lists", list_id, user)
    title = _text(title, "title", True)
    lst = _one("SELECT board_id FROM lists WHERE id = ?", [list_id])
    count = _one("SELECT COUNT(*) AS n FROM cards WHERE list_id = ?", [list_id])["n"]
    if count >= CONFIG["limits"]["cards_per_list"]:
        raise HTTPException(400, MSG["limit"])
    card_id = _uid()
    db().execute(
        "INSERT INTO cards (id, list_id, board_id, title, description, labels, position, created_by) VALUES (?, ?, ?, ?, '', '[]', ?, ?)",
        [card_id, list_id, lst["board_id"], title, count, user["username"]],
    )
    return {"id": card_id}


def card_detail(card_id: str, user: Dict[str, Any]) -> Dict[str, Any]:
    authorize("cards", card_id, user)
    card = _one("SELECT * FROM cards WHERE id = ?", [card_id])
    card["labels"] = json.loads(card["labels"])
    return card


def _iso_date(value: Any) -> str:
    text = str(value or "").strip()
    if text:
        try:
            date.fromisoformat(text)
        except ValueError:
            raise HTTPException(400, MSG["bad_date"])
    return text


def update_card(card_id: str, user: Dict[str, Any], fields: Dict[str, Any]) -> None:
    team_id = authorize("cards", card_id, user)
    updates: Dict[str, Any] = {}
    notify_assignee = ""
    if "title" in fields:
        updates["title"] = _text(fields["title"], "title", True)
    if "description" in fields:
        updates["description"] = _text(fields["description"], "description")
    if "assignee" in fields:
        assignee = str(fields["assignee"] or "").strip().lower()
        if assignee and not _one("SELECT 1 AS x FROM members WHERE team_id = ? AND username = ?", [team_id, assignee]):
            raise HTTPException(400, MSG["assignee_not_member"])
        updates["assignee"] = assignee
        previous = _one("SELECT assignee FROM cards WHERE id = ?", [card_id])["assignee"]
        notify_assignee = assignee if assignee and assignee != previous else ""
    if "start_date" in fields:
        updates["start_date"] = _iso_date(fields["start_date"])
    if "due_date" in fields:
        updates["due_date"] = _iso_date(fields["due_date"])
    if "progress" in fields:
        try:
            progress = int(fields["progress"] or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, MSG["bad_progress"])
        if not 0 <= progress <= 100:
            raise HTTPException(400, MSG["bad_progress"])
        updates["progress"] = progress
    if "start_date" in updates or "due_date" in updates:
        current = _one("SELECT start_date, due_date FROM cards WHERE id = ?", [card_id])
        start = updates.get("start_date", current["start_date"])
        due = updates.get("due_date", current["due_date"])
        if start and due and start > due:
            raise HTTPException(400, MSG["bad_range"])
    if "labels" in fields:
        labels = [l for l in dict.fromkeys(fields["labels"] or []) if l in CONFIG["label_colors"]]
        updates["labels"] = json.dumps(labels)
    if not updates:
        return
    assignments = ", ".join(f"{k} = ?" for k in updates)
    db().execute(f"UPDATE cards SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", [*updates.values(), card_id])
    if notify_assignee:
        info = _one(
            "SELECT c.title, c.due_date, b.name AS board, t.name AS team FROM cards c JOIN boards b ON b.id = c.board_id JOIN teams t ON t.id = b.team_id WHERE c.id = ?",
            [card_id],
        )
        mailer.notify_card_assigned(notify_assignee, user["username"], info["title"], info["board"], info["team"], info["due_date"])


def delete_card(card_id: str, user: Dict[str, Any]) -> None:
    authorize("cards", card_id, user)
    card = _one("SELECT list_id FROM cards WHERE id = ?", [card_id])
    with _lock:
        _purge_cards("id = ?", [card_id])
        _renumber("cards", "list_id", card["list_id"])


def move_card(card_id: str, user: Dict[str, Any], list_id: str, index: int) -> None:
    team_id = authorize("cards", card_id, user)
    if _team_of("lists", list_id) != team_id:
        raise _not_found()
    card = _one("SELECT list_id FROM cards WHERE id = ?", [card_id])
    with _lock:
        target = [r["id"] for r in _all("SELECT id FROM cards WHERE list_id = ? ORDER BY position", [list_id]) if r["id"] != card_id]
        if card["list_id"] != list_id and len(target) >= CONFIG["limits"]["cards_per_list"]:
            raise HTTPException(400, MSG["limit"])
        target.insert(max(0, min(int(index), len(target))), card_id)
        board_id = _one("SELECT board_id FROM lists WHERE id = ?", [list_id])["board_id"]
        db().execute("UPDATE cards SET list_id = ?, board_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", [list_id, board_id, card_id])
        _renumber("cards", "list_id", list_id, target)
        if card["list_id"] != list_id:
            _renumber("cards", "list_id", card["list_id"])


# ── Comentarios ────────────────────────────────────────────────────────
def list_comments(card_id: str, user: Dict[str, Any]) -> List[Dict[str, Any]]:
    authorize("cards", card_id, user)
    return _all(f"SELECT id, author, body, created_at FROM comments WHERE card_id = ? ORDER BY created_at, {db().row_tiebreak}", [card_id])


def add_comment(card_id: str, user: Dict[str, Any], body: str) -> Dict[str, Any]:
    authorize("cards", card_id, user)
    comment_id = _uid()
    db().execute("INSERT INTO comments (id, card_id, author, body) VALUES (?, ?, ?, ?)", [comment_id, card_id, user["username"], _text(body, "comment", True)])
    return {"id": comment_id}


def delete_comment(comment_id: str, user: Dict[str, Any]) -> None:
    row = _one("SELECT author, card_id FROM comments WHERE id = ?", [comment_id])
    if not row:
        raise _not_found()
    team_id = authorize("cards", row["card_id"], user)
    if row["author"] != user["username"] and not (user["role"] == "admin" or _one("SELECT 1 AS x FROM teams WHERE id = ? AND owner = ?", [team_id, user["username"]])):
        raise HTTPException(403, MSG["owner_only"])
    db().execute("DELETE FROM comments WHERE id = ?", [comment_id])
