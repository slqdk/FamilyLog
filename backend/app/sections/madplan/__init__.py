"""Madplan - the family's dinner plan (FamilyLog 0.6.0). See madplan.py."""
from __future__ import annotations

import sqlite3

from app.core.sections import Section

from . import madplan
from .routes import router


def _m001_madplan(con: sqlite3.Connection) -> None:
    con.executescript("""
    CREATE TABLE IF NOT EXISTS madplan_ingredients (
        key TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        grp TEXT NOT NULL,
        piece INTEGER NOT NULL DEFAULT 0,
        hint TEXT NOT NULL DEFAULT '',
        builtin INTEGER NOT NULL DEFAULT 0,
        frida_id INTEGER,
        frida_manual INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS madplan_foods (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        grp TEXT NOT NULL DEFAULT '',
        kcal REAL, protein REAL, fat REAL, carbs REAL, fiber REAL
    );
    CREATE TABLE IF NOT EXISTS madplan_dishes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slug TEXT UNIQUE,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        minutes INTEGER NOT NULL DEFAULT 30,
        tags TEXT NOT NULL DEFAULT '[]',
        servings INTEGER NOT NULL DEFAULT 4,
        note TEXT NOT NULL DEFAULT '',
        url TEXT NOT NULL DEFAULT '',
        builtin INTEGER NOT NULL DEFAULT 0,
        edited INTEGER NOT NULL DEFAULT 0,
        hidden INTEGER NOT NULL DEFAULT 0,
        created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS madplan_items (
        dish_id INTEGER NOT NULL REFERENCES madplan_dishes(id) ON DELETE CASCADE,
        pos INTEGER NOT NULL,
        ingredient TEXT NOT NULL REFERENCES madplan_ingredients(key),
        grams INTEGER NOT NULL
    );
    CREATE INDEX IF NOT EXISTS madplan_items_dish ON madplan_items(dish_id);
    CREATE TABLE IF NOT EXISTS madplan_plan (
        day TEXT PRIMARY KEY,
        dish_id INTEGER REFERENCES madplan_dishes(id) ON DELETE SET NULL,
        text TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS madplan_favorites (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        dish_id INTEGER NOT NULL REFERENCES madplan_dishes(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        PRIMARY KEY (user_id, dish_id)
    );
    CREATE TABLE IF NOT EXISTS madplan_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    madplan.seed(con)


SECTION = Section(
    id="madplan",
    title="Madplan",
    router=router,
    migrations=[(1, "dishes, ingredients, Frida foods, the plan, favourites", _m001_madplan)],
    family_prefixes=("/api/madplan/",),
)
