import csv
import io
import secrets
from datetime import datetime
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import Game
from app.taxonomy import format_names, genre_names, mechanism_names

router = APIRouter(prefix="/api/admin", tags=["admin"])


def is_admin(authorization: str | None) -> bool:
    """Whether an Authorization header carries the admin bearer token."""
    if not authorization or not authorization.startswith("Bearer "):
        return False
    return secrets.compare_digest(authorization[7:], settings.admin_token)


def require_admin(authorization: str = Header(...)):
    if not is_admin(authorization):
        raise HTTPException(status_code=401, detail="Invalid admin token.")


class GameAdminOut(BaseModel):
    id: int
    name: str
    bgg_id: int | None
    game_format: str | None
    genres: list[str] | None
    mechanisms: list[str] | None
    ai_rationale: str | None
    verified: bool
    verified_by: str | None
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GameCreate(BaseModel):
    name: str
    bgg_id: int
    game_format: str | None = None
    genres: list[str] | None = None
    mechanisms: list[str] | None = None


class GameUpdate(BaseModel):
    name: str | None = None
    bgg_id: int | None = None
    game_format: str | None = None
    genres: list[str] | None = None
    mechanisms: list[str] | None = None


class PaginatedGames(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[GameAdminOut]


# Columns shared by CSV export and import.
CSV_COLUMNS = [
    "Game_ID", "Name", "GameFormat",
    "Genre1", "Genre2", "Genre3", "Genre4", "Genre5",
    "Mech1", "Mech2", "Mech3", "Mech4", "Mech5",
    "Verified", "AI_Rationale",
]
GENRE_COLUMNS = [f"Genre{i}" for i in range(1, 6)]
MECH_COLUMNS = [f"Mech{i}" for i in range(1, 6)]


@router.get("/export", dependencies=[Depends(require_admin)])
def export_csv(db: Session = Depends(get_db)):
    games = db.query(Game).order_by(Game.name).all()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for g in games:
        genres = g.genres or []
        mechs = g.mechanisms or []
        writer.writerow({
            "Game_ID": g.bgg_id or "",
            "Name": g.name,
            "GameFormat": g.game_format or "",
            "Genre1": genres[0] if len(genres) > 0 else "",
            "Genre2": genres[1] if len(genres) > 1 else "",
            "Genre3": genres[2] if len(genres) > 2 else "",
            "Genre4": genres[3] if len(genres) > 3 else "",
            "Genre5": genres[4] if len(genres) > 4 else "",
            "Mech1": mechs[0] if len(mechs) > 0 else "",
            "Mech2": mechs[1] if len(mechs) > 1 else "",
            "Mech3": mechs[2] if len(mechs) > 2 else "",
            "Mech4": mechs[3] if len(mechs) > 3 else "",
            "Mech5": mechs[4] if len(mechs) > 4 else "",
            "Verified": "TRUE" if g.verified else "FALSE",
            "AI_Rationale": g.ai_rationale or "",
        })
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gamelist_export.csv"},
    )


class ImportRowIssue(BaseModel):
    row: int  # line number in the CSV file (header is line 1)
    game_id: str
    name: str
    reason: str


class ImportResult(BaseModel):
    dry_run: bool
    created: int
    updated: int
    unchanged: int
    skipped: list[ImportRowIssue]


def _canonical(value: str, valid: list[str]) -> str | None:
    """Return the taxonomy spelling of value (case-insensitive), or None if unknown."""
    lookup = {v.lower(): v for v in valid}
    return lookup.get(value.strip().lower())


@router.post("/import", response_model=ImportResult, dependencies=[Depends(require_admin)])
async def import_csv(
    file: UploadFile = File(...),
    dry_run: bool = Query(False, description="Validate and count changes without saving."),
    db: Session = Depends(get_db),
):
    """Upsert games from a CSV with the export's columns, matching on Game_ID (the BGG ID).

    Every row is the full record for its game: blank cells clear the field. Rows with no
    Game_ID, an unknown format/genre/mechanism, a repeated Game_ID, or a Game_ID shared by
    several existing games are skipped and reported; all other rows are saved.
    """
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded.")
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise HTTPException(status_code=400, detail=f"CSV is missing columns: {', '.join(missing)}.")

    formats, genres_valid, mechs_valid = format_names(), genre_names(), mechanism_names()
    by_bgg: dict[int, list[Game]] = {}
    for g in db.query(Game).filter(Game.bgg_id.isnot(None)).all():
        by_bgg.setdefault(g.bgg_id, []).append(g)

    created = updated = unchanged = 0
    skipped: list[ImportRowIssue] = []
    seen: set[int] = set()
    now = datetime.utcnow()

    for line, row in enumerate(reader, start=2):
        gid_raw = (row.get("Game_ID") or "").strip()
        name = (row.get("Name") or "").strip()

        def skip(reason: str):
            skipped.append(ImportRowIssue(row=line, game_id=gid_raw, name=name, reason=reason))

        if not any((v or "").strip() for v in row.values()):
            continue  # blank line
        if not gid_raw.isdigit():
            skip("Game_ID is missing or not a number.")
            continue
        gid = int(gid_raw)
        if gid in seen:
            skip("Game_ID appears more than once in this file; only the first row was used.")
            continue
        seen.add(gid)
        if not name:
            skip("Name is blank.")
            continue

        problems = []
        fmt_raw = (row.get("GameFormat") or "").strip()
        fmt = _canonical(fmt_raw, formats) if fmt_raw else None
        if fmt_raw and fmt is None:
            problems.append(f"unknown GameFormat '{fmt_raw}'")
        tag_lists = []
        for cols, valid, label in ((GENRE_COLUMNS, genres_valid, "genre"), (MECH_COLUMNS, mechs_valid, "mechanism")):
            tags = []
            for c in cols:
                v = (row.get(c) or "").strip()
                if not v:
                    continue
                canon = _canonical(v, valid)
                if canon is None:
                    problems.append(f"unknown {label} '{v}'")
                elif canon not in tags:
                    tags.append(canon)
            tag_lists.append(tags or None)
        verified_raw = (row.get("Verified") or "").strip().upper()
        if verified_raw not in ("TRUE", "FALSE", ""):
            problems.append(f"Verified must be TRUE or FALSE, not '{row.get('Verified')}'")
        if problems:
            msg = "; ".join(problems)
            skip(msg[0].upper() + msg[1:] + ".")
            continue

        genres, mechs = tag_lists
        verified = verified_raw == "TRUE"
        rationale = (row.get("AI_Rationale") or "").strip() or None

        matches = by_bgg.get(gid, [])
        if len(matches) > 1:
            skip(f"{len(matches)} games in the database share this Game_ID; fix the duplicates first.")
            continue

        if not matches:
            game = Game(
                name=name, bgg_id=gid, game_format=fmt, genres=genres, mechanisms=mechs,
                ai_rationale=rationale, verified=verified,
                verified_by="import" if verified else None, verified_at=now if verified else None,
            )
            db.add(game)
            by_bgg[gid] = [game]
            created += 1
            continue

        game = matches[0]
        before = (game.name, game.game_format, game.genres, game.mechanisms, game.ai_rationale, game.verified)
        after = (name, fmt, genres, mechs, rationale, verified)
        if before == after:
            unchanged += 1
            continue
        game.name, game.game_format, game.genres, game.mechanisms, game.ai_rationale = name, fmt, genres, mechs, rationale
        if verified != game.verified:
            game.verified = verified
            game.verified_by = "import" if verified else None
            game.verified_at = now if verified else None
        game.updated_at = now
        updated += 1

    if dry_run:
        db.rollback()
    else:
        db.commit()
    return ImportResult(dry_run=dry_run, created=created, updated=updated, unchanged=unchanged, skipped=skipped)


@router.post("/games", response_model=GameAdminOut, dependencies=[Depends(require_admin)])
def create_game(body: GameCreate, db: Session = Depends(get_db)):
    existing = db.query(Game).filter(Game.name.ilike(body.name.strip())).first()
    if existing:
        raise HTTPException(status_code=409, detail="A game with that name already exists.")
    game = Game(
        name=body.name.strip(),
        bgg_id=body.bgg_id,
        game_format=body.game_format,
        genres=body.genres,
        mechanisms=body.mechanisms,
        verified=True,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.get("/games", response_model=PaginatedGames, dependencies=[Depends(require_admin)])
def list_games(
    verified: bool | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Game)
    if verified is not None:
        q = q.filter(Game.verified == verified)
    if search:
        q = q.filter(Game.name.ilike(f"%{search}%"))
    total = q.count()
    items = q.order_by(Game.name).offset((page - 1) * page_size).limit(page_size).all()
    return PaginatedGames(total=total, page=page, page_size=page_size, items=items)


@router.get("/games/{game_id}", response_model=GameAdminOut, dependencies=[Depends(require_admin)])
def get_game(game_id: int, db: Session = Depends(get_db)):
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    return game


@router.put("/games/{game_id}", response_model=GameAdminOut, dependencies=[Depends(require_admin)])
def update_game(game_id: int, body: GameUpdate, db: Session = Depends(get_db)):
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    if body.name is not None:
        game.name = body.name.strip()
    if body.bgg_id is not None:
        game.bgg_id = body.bgg_id
    if body.game_format is not None:
        game.game_format = body.game_format
    if body.genres is not None:
        game.genres = body.genres
    if body.mechanisms is not None:
        game.mechanisms = body.mechanisms
    game.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(game)
    return game


@router.delete("/games/{game_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_game(game_id: int, db: Session = Depends(get_db)):
    """Permanently delete a game (e.g. a duplicate). This cannot be undone."""
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    db.delete(game)
    db.commit()


@router.post("/games/{game_id}/verify", response_model=GameAdminOut, dependencies=[Depends(require_admin)])
def verify_game(game_id: int, db: Session = Depends(get_db)):
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    game.verified = True
    game.verified_by = "admin"
    game.verified_at = datetime.utcnow()
    game.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(game)
    return game


@router.post("/games/{game_id}/unverify", response_model=GameAdminOut, dependencies=[Depends(require_admin)])
def unverify_game(game_id: int, db: Session = Depends(get_db)):
    game = db.get(Game, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found.")
    game.verified = False
    game.verified_by = None
    game.verified_at = None
    game.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(game)
    return game
