"""Madplan endpoints - /api/madplan/... (FamilyLog 0.6.0).

Everything is for the family (family accounts and the administrator); a user
account gets 403. /api/madplan/admin/... is the administrator's: Frida and
the ingredient matches."""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from . import madplan

router = APIRouter()


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except madplan.Invalid as exc:
        raise HTTPException(400, str(exc))
    except madplan.NotFound as exc:
        raise HTTPException(404, str(exc))
    except madplan.Forbidden as exc:
        raise HTTPException(403, str(exc))


def _me(request: Request) -> dict:
    return request.state.user


def require_admin(request: Request) -> None:
    if request.state.user.get("role") != "admin":
        raise HTTPException(403, "Administrator only.")


@router.get("/api/madplan/week")
def madplan_week(request: Request, start: str = ""):
    return _call(madplan.week, _me(request), start or None)


@router.put("/api/madplan/day")
async def madplan_day(request: Request):
    return _call(madplan.set_day, _me(request), await request.json())


@router.post("/api/madplan/suggest")
async def madplan_suggest(request: Request, start: str = ""):
    return _call(madplan.suggest, _me(request), start or None)


@router.get("/api/madplan/shopping")
def madplan_shopping(request: Request, start: str = "", frm: str = ""):
    return _call(madplan.shopping, _me(request), start or None, frm or None)


@router.get("/api/madplan/dishes")
def madplan_dishes(request: Request, q: str = "", category: str = "", favorites: str = "", hidden: bool = False):
    return _call(madplan.dishes, _me(request), q, category, favorites, hidden)


@router.post("/api/madplan/import")
async def madplan_import(request: Request):
    """A recipe from a link - a preview for the dish form, nothing saved (0.6.1)."""
    from . import recipe_import
    _call(madplan.require_family, _me(request))
    body = await request.json()
    try:
        return await recipe_import.preview(str(body.get("url") or ""))
    except recipe_import.ImportError_ as exc:
        raise HTTPException(400, str(exc))


@router.get("/api/madplan/dishes/{dish_id}")
def madplan_dish(dish_id: int, request: Request):
    return _call(madplan.dish, _me(request), dish_id)


@router.post("/api/madplan/dishes")
async def madplan_dish_new(request: Request):
    return _call(madplan.save_dish, _me(request), await request.json())


@router.put("/api/madplan/dishes/{dish_id}")
async def madplan_dish_save(dish_id: int, request: Request):
    return _call(madplan.save_dish, _me(request), await request.json(), dish_id)


@router.delete("/api/madplan/dishes/{dish_id}")
def madplan_dish_delete(dish_id: int, request: Request):
    return _call(madplan.delete_dish, _me(request), dish_id)


@router.post("/api/madplan/dishes/{dish_id}/unhide")
def madplan_dish_unhide(dish_id: int, request: Request):
    return _call(madplan.unhide_dish, _me(request), dish_id)


@router.put("/api/madplan/favorites/{dish_id}")
async def madplan_favorite(dish_id: int, request: Request):
    body = await request.json()
    return _call(madplan.set_favorite, _me(request), dish_id, bool(body.get("on")))


@router.get("/api/madplan/ingredients")
def madplan_ingredients(request: Request):
    _call(madplan.require_family, _me(request))
    return madplan.ingredient_options()


@router.put("/api/madplan/persons")
async def madplan_persons(request: Request):
    _call(madplan.require_family, _me(request))
    return {"persons": _call(madplan.set_persons, (await request.json()).get("persons"))}


# ---- the administrator: Frida ---------------------------------------------------------------------

@router.get("/api/madplan/admin/frida")
def madplan_frida(request: Request):
    require_admin(request)
    return madplan.frida_status()


@router.post("/api/madplan/admin/frida")
async def madplan_frida_import(request: Request, file: UploadFile = File(...)):
    require_admin(request)
    data = await file.read()
    return _call(madplan.import_frida, data, file.filename or "")


@router.get("/api/madplan/admin/ingredients")
def madplan_admin_ingredients(request: Request, only: str = ""):
    require_admin(request)
    return madplan.ingredients_admin(only)


@router.put("/api/madplan/admin/ingredients/{key}")
async def madplan_admin_match(key: str, request: Request):
    require_admin(request)
    body = await request.json()
    if body.get("auto"):
        return _call(madplan.reset_match, key)
    food = body.get("fridaId")
    return _call(madplan.set_match, key, int(food) if food is not None else None)


@router.get("/api/madplan/admin/foods")
def madplan_admin_foods(request: Request, q: str = ""):
    require_admin(request)
    return madplan.search_foods(q)
