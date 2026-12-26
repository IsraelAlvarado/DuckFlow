"""
routers/teams.py — Equipos, tableros, listas y tarjetas (kanban).

Requiere autenticación activa: los equipos se asocian a usuarios.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import auth, teams
from core.deps import current_user

router = APIRouter(prefix="/teams")
User = Dict[str, Any]


def user_dep(user: User = Depends(current_user)) -> User:
    if not auth.enabled():
        raise HTTPException(400, teams.MSG["auth_required"])
    return user


class Named(BaseModel):
    name: str


class TeamBody(BaseModel):
    name: str
    description: str = ""


class Username(BaseModel):
    username: str


class Title(BaseModel):
    title: str


class Position(BaseModel):
    index: int = 0


class CardMove(Position):
    list_id: str


class Comment(BaseModel):
    body: str


@router.get("/config")
def config(user: User = Depends(user_dep)):
    return {k: teams.CONFIG[k] for k in ("label_colors", "poll_seconds", "limits", "creators", "schedule")}


@router.get("/users")
def users(q: str = "", user: User = Depends(user_dep)):
    query = q.strip().lower()
    found = [u["username"] for u in auth.list_users() if u["active"] and query in u["username"]]
    return {"users": found[: teams.CONFIG["user_search_limit"]]}


@router.get("")
def list_teams(user: User = Depends(user_dep)):
    return {"teams": teams.list_teams(user)}


@router.post("")
def create_team(body: TeamBody, user: User = Depends(user_dep)):
    return teams.create_team(user, body.name, body.description)


@router.get("/boards/{board_id}")
def board(board_id: str, user: User = Depends(user_dep)):
    return teams.board_detail(board_id, user)


@router.patch("/boards/{board_id}")
def rename_board(board_id: str, body: Named, user: User = Depends(user_dep)):
    teams.rename_board(board_id, user, body.name)
    return {"ok": True}


@router.delete("/boards/{board_id}")
def delete_board(board_id: str, user: User = Depends(user_dep)):
    teams.delete_board(board_id, user)
    return {"ok": True}


@router.post("/boards/{board_id}/lists")
def create_list(board_id: str, body: Named, user: User = Depends(user_dep)):
    return teams.create_list(board_id, user, body.name)


@router.patch("/lists/{list_id}")
def rename_list(list_id: str, body: Named, user: User = Depends(user_dep)):
    teams.rename_list(list_id, user, body.name)
    return {"ok": True}


@router.delete("/lists/{list_id}")
def delete_list(list_id: str, user: User = Depends(user_dep)):
    teams.delete_list(list_id, user)
    return {"ok": True}


@router.post("/lists/{list_id}/move")
def move_list(list_id: str, body: Position, user: User = Depends(user_dep)):
    teams.move_list(list_id, user, body.index)
    return {"ok": True}


@router.post("/lists/{list_id}/cards")
def create_card(list_id: str, body: Title, user: User = Depends(user_dep)):
    return teams.create_card(list_id, user, body.title)


@router.get("/cards/{card_id}")
def card(card_id: str, user: User = Depends(user_dep)):
    return teams.card_detail(card_id, user)


@router.patch("/cards/{card_id}")
def update_card(card_id: str, body: Dict[str, Any], user: User = Depends(user_dep)):
    teams.update_card(card_id, user, body)
    return {"ok": True}


@router.delete("/cards/{card_id}")
def delete_card(card_id: str, user: User = Depends(user_dep)):
    teams.delete_card(card_id, user)
    return {"ok": True}


@router.post("/cards/{card_id}/move")
def move_card(card_id: str, body: CardMove, user: User = Depends(user_dep)):
    teams.move_card(card_id, user, body.list_id, body.index)
    return {"ok": True}


@router.get("/cards/{card_id}/comments")
def comments(card_id: str, user: User = Depends(user_dep)):
    return {"comments": teams.list_comments(card_id, user)}


@router.post("/cards/{card_id}/comments")
def add_comment(card_id: str, body: Comment, user: User = Depends(user_dep)):
    return teams.add_comment(card_id, user, body.body)


@router.delete("/comments/{comment_id}")
def delete_comment(comment_id: str, user: User = Depends(user_dep)):
    teams.delete_comment(comment_id, user)
    return {"ok": True}


@router.get("/{team_id}")
def team(team_id: str, user: User = Depends(user_dep)):
    return teams.team_detail(team_id, user)


@router.patch("/{team_id}")
def update_team(team_id: str, body: TeamBody, user: User = Depends(user_dep)):
    teams.update_team(team_id, user, body.name, body.description)
    return {"ok": True}


@router.delete("/{team_id}")
def delete_team(team_id: str, user: User = Depends(user_dep)):
    teams.delete_team(team_id, user)
    return {"ok": True}


@router.post("/{team_id}/members")
def add_member(team_id: str, body: Username, user: User = Depends(user_dep)):
    teams.add_member(team_id, user, body.username, lambda name: any(u["username"] == name and u["active"] for u in auth.list_users()))
    return {"ok": True}


@router.delete("/{team_id}/members/{username}")
def remove_member(team_id: str, username: str, user: User = Depends(user_dep)):
    teams.remove_member(team_id, user, username)
    return {"ok": True}


@router.post("/{team_id}/boards")
def create_board(team_id: str, body: Named, user: User = Depends(user_dep)):
    return teams.create_board(team_id, user, body.name)
