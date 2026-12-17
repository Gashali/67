"""
database.py — единый модуль базы данных для игры «DnD на паре».

Реализует ER-диаграмму из ТЗ на SQLite (стандартная библиотека Python).
Внешних зависимостей нет.

Сущности:
    hero, item, enemy, scene, combat,
    choice, choice_outcome,
    save, save_flag, inventory

Запуск для проверки:  python database.py
"""

import os
import sqlite3
from contextlib import contextmanager
from typing import Optional

DB_FILE = os.getenv("DND_DB_FILE", "dnd_na_pare.db")


# ============================================================
# 1. СХЕМА БД (соответствует ER-диаграмме)
# ============================================================

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

-- Справочник героев (Ф2)
CREATE TABLE IF NOT EXISTS hero (
    hero_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    bonus_hp    INTEGER NOT NULL DEFAULT 0,
    bonus_mp    INTEGER NOT NULL DEFAULT 0,
    bonus_luck  INTEGER NOT NULL DEFAULT 0
);

-- Справочник предметов (Ф18–Ф20)
CREATE TABLE IF NOT EXISTS item (
    item_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    item_type   TEXT NOT NULL CHECK (item_type IN ('potion','key','utility')),
    effect_hp   INTEGER NOT NULL DEFAULT 0,
    effect_mp   INTEGER NOT NULL DEFAULT 0,
    effect_luck INTEGER NOT NULL DEFAULT 0,
    is_key_item INTEGER NOT NULL DEFAULT 0
);

-- Противники (Ф14–Ф16)
CREATE TABLE IF NOT EXISTS enemy (
    enemy_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    hp          INTEGER NOT NULL CHECK (hp > 0),
    mp          INTEGER NOT NULL DEFAULT 0,
    defense_dc  INTEGER NOT NULL,
    attack_mod  INTEGER NOT NULL DEFAULT 0,
    damage_min  INTEGER NOT NULL DEFAULT 1,
    damage_max  INTEGER NOT NULL,
    ai_behavior TEXT NOT NULL DEFAULT 'aggressive',
    CHECK (damage_max >= damage_min)
);

-- Сцены / этапы сюжета (Ф21, Ф25)
CREATE TABLE IF NOT EXISTS scene (
    scene_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter_no  INTEGER NOT NULL,
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    dc          INTEGER,
    is_ending   INTEGER NOT NULL DEFAULT 0,
    ending_code TEXT UNIQUE
);

-- Бои (Ф14)
CREATE TABLE IF NOT EXISTS combat (
    combat_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    enemy_id           INTEGER NOT NULL REFERENCES enemy(enemy_id),
    scene_id           INTEGER NOT NULL REFERENCES scene(scene_id),
    flee_dc            INTEGER NOT NULL,
    win_next_scene_id  INTEGER REFERENCES scene(scene_id),
    lose_next_scene_id INTEGER REFERENCES scene(scene_id)
);

-- Выборы игрока (Ф21–Ф22)
CREATE TABLE IF NOT EXISTS choice (
    choice_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id         INTEGER NOT NULL REFERENCES scene(scene_id) ON DELETE CASCADE,
    text             TEXT NOT NULL,
    check_type       TEXT NOT NULL DEFAULT 'none'
                     CHECK (check_type IN ('hp','mp','luck','none')),
    dc_override      INTEGER,
    required_item_id INTEGER REFERENCES item(item_id),
    set_flag_key     TEXT,
    set_flag_value   TEXT,
    display_order    INTEGER NOT NULL DEFAULT 0
);

-- Исходы выбора (Ф11–Ф12)
CREATE TABLE IF NOT EXISTS choice_outcome (
    outcome_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    choice_id       INTEGER NOT NULL REFERENCES choice(choice_id) ON DELETE CASCADE,
    result_type     TEXT NOT NULL
                    CHECK (result_type IN ('success','partial','fail',
                                           'crit_success','crit_fail')),
    next_scene_id   INTEGER REFERENCES scene(scene_id),
    hp_delta        INTEGER NOT NULL DEFAULT 0,
    mp_delta        INTEGER NOT NULL DEFAULT 0,
    luck_delta      INTEGER NOT NULL DEFAULT 0,
    grant_item_id   INTEGER REFERENCES item(item_id),
    set_flag_key    TEXT,
    set_flag_value  TEXT,
    start_combat_id INTEGER REFERENCES combat(combat_id),
    ending_code     TEXT,
    UNIQUE (choice_id, result_type)
);

-- Сохранение игры (Ф30–Ф31)
CREATE TABLE IF NOT EXISTS save (
    save_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id          INTEGER NOT NULL REFERENCES hero(hero_id),
    name             TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 20),
    hp               INTEGER NOT NULL CHECK (hp >= 0),
    mp               INTEGER NOT NULL CHECK (mp >= 0),
    luck             INTEGER NOT NULL CHECK (luck >= 0),
    current_scene_id INTEGER REFERENCES scene(scene_id),
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Флаги сюжета (Ф23)
CREATE TABLE IF NOT EXISTS save_flag (
    save_flag_id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id      INTEGER NOT NULL REFERENCES save(save_id) ON DELETE CASCADE,
    flag_key     TEXT NOT NULL,
    flag_value   TEXT NOT NULL,
    UNIQUE (save_id, flag_key)
);

-- Инвентарь сохранения (Ф18–Ф19)
CREATE TABLE IF NOT EXISTS inventory (
    inventory_id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id      INTEGER NOT NULL REFERENCES save(save_id) ON DELETE CASCADE,
    item_id      INTEGER NOT NULL REFERENCES item(item_id),
    quantity     INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
    UNIQUE (save_id, item_id)
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_choice_scene   ON choice(scene_id);
CREATE INDEX IF NOT EXISTS idx_outcome_choice ON choice_outcome(choice_id);
CREATE INDEX IF NOT EXISTS idx_outcome_next   ON choice_outcome(next_scene_id);
CREATE INDEX IF NOT EXISTS idx_flag_save      ON save_flag(save_id);
CREATE INDEX IF NOT EXISTS idx_inventory_save ON inventory(save_id);
CREATE INDEX IF NOT EXISTS idx_combat_enemy   ON combat(enemy_id);
"""


# ============================================================
# 2. ПОДКЛЮЧЕНИЕ И БАЗОВЫЕ ОПЕРАЦИИ
# ============================================================

@contextmanager
def get_conn():
    """Контекстный менеджер подключения к SQLite."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Создать все таблицы, если их нет."""
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)


def fetch_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """Вернуть одну строку как dict или None."""
    with get_conn() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def fetch_all(sql: str, params: tuple = ()) -> list[dict]:
    """Вернуть все строки как список dict."""
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def execute(sql: str, params: tuple = ()) -> int:
    """Выполнить INSERT/UPDATE/DELETE, вернуть id последней вставки."""
    with get_conn() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid or 0


# ============================================================
# 3. РЕПОЗИТОРИИ ПО СУЩНОСТЯМ ER-ДИАГРАММЫ
# ============================================================

# ---------- HERO (Ф2) ----------

def get_all_heroes() -> list[dict]:
    """Все доступные герои."""
    return fetch_all("SELECT * FROM hero ORDER BY hero_id")


def get_hero(hero_id: int) -> Optional[dict]:
    """Герой по id."""
    return fetch_one("SELECT * FROM hero WHERE hero_id = ?", (hero_id,))


# ---------- ITEM (Ф18–Ф20) ----------

def get_all_items() -> list[dict]:
    """Все предметы справочника."""
    return fetch_all("SELECT * FROM item ORDER BY item_id")


def get_item(item_id: int) -> Optional[dict]:
    """Предмет по id."""
    return fetch_one("SELECT * FROM item WHERE item_id = ?", (item_id,))


# ---------- SCENE / CHOICE / OUTCOME (Ф21–Ф22) ----------

def get_scene(scene_id: int) -> Optional[dict]:
    """Сцена по id."""
    return fetch_one("SELECT * FROM scene WHERE scene_id = ?", (scene_id,))


def get_start_scene() -> Optional[dict]:
    """Первая сцена кампании (глава 1, не концовка)."""
    return fetch_one(
        "SELECT * FROM scene WHERE chapter_no = 1 AND is_ending = 0 "
        "ORDER BY scene_id LIMIT 1"
    )


def get_choices(scene_id: int) -> list[dict]:
    """Выборы на сцене."""
    return fetch_all(
        "SELECT * FROM choice WHERE scene_id = ? ORDER BY display_order, choice_id",
        (scene_id,),
    )


def get_outcome(choice_id: int, result_type: str) -> Optional[dict]:
    """Исход выбора по типу результата (success/partial/fail/crit_*)."""
    return fetch_one(
        "SELECT * FROM choice_outcome WHERE choice_id = ? AND result_type = ?",
        (choice_id, result_type),
    )


def get_ending_scene(ending_code: str) -> Optional[dict]:
    """Сцена-концовка по коду (Ф24)."""
    return fetch_one(
        "SELECT * FROM scene WHERE ending_code = ?", (ending_code,)
    )


# ---------- COMBAT / ENEMY (Ф14–Ф16) ----------

def get_combat(combat_id: int) -> Optional[dict]:
    """Данные боя вместе с противником."""
    return fetch_one(
        """
        SELECT c.*, e.name AS enemy_name, e.hp AS enemy_hp, e.mp AS enemy_mp,
               e.defense_dc, e.attack_mod, e.damage_min, e.damage_max, e.ai_behavior
        FROM combat c
        JOIN enemy e ON e.enemy_id = c.enemy_id
        WHERE c.combat_id = ?
        """,
        (combat_id,),
    )


def get_enemy(enemy_id: int) -> Optional[dict]:
    """Противник по id."""
    return fetch_one("SELECT * FROM enemy WHERE enemy_id = ?", (enemy_id,))


# ---------- SAVE (Ф30–Ф31) ----------

def create_save(hero_id: int, name: str, hp: int, mp: int, luck: int,
                current_scene_id: Optional[int] = None) -> int:
    """Создать новое сохранение, вернуть save_id."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO save (hero_id, name, hp, mp, luck, current_scene_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (hero_id, name, hp, mp, luck, current_scene_id),
        )
        return cur.lastrowid


def get_save(save_id: int) -> Optional[dict]:
    """Сохранение по id."""
    return fetch_one("SELECT * FROM save WHERE save_id = ?", (save_id,))


def get_latest_save() -> Optional[dict]:
    """Последнее сохранение для «Продолжить» (Ф31)."""
    return fetch_one("SELECT * FROM save ORDER BY updated_at DESC LIMIT 1")


def update_save_stats(save_id: int, hp: int, mp: int, luck: int) -> None:
    """Обновить HP/MP/LUCK сохранения."""
    execute(
        "UPDATE save SET hp=?, mp=?, luck=?, updated_at=CURRENT_TIMESTAMP "
        "WHERE save_id=?",
        (hp, mp, luck, save_id),
    )


def update_save_scene(save_id: int, scene_id: int) -> None:
    """Обновить текущую сцену сохранения."""
    execute(
        "UPDATE save SET current_scene_id=?, updated_at=CURRENT_TIMESTAMP "
        "WHERE save_id=?",
        (scene_id, save_id),
    )


def delete_save(save_id: int) -> None:
    """Удалить сохранение (каскадно удалятся флаги и инвентарь)."""
    execute("DELETE FROM save WHERE save_id = ?", (save_id,))


# ---------- SAVE_FLAG (Ф23) ----------

def set_flag(save_id: int, key: str, value: str) -> None:
    """Установить/обновить флаг сюжета."""
    execute(
        """
        INSERT INTO save_flag (save_id, flag_key, flag_value)
        VALUES (?, ?, ?)
        ON CONFLICT (save_id, flag_key)
        DO UPDATE SET flag_value = excluded.flag_value
        """,
        (save_id, key, value),
    )


def get_flag(save_id: int, key: str) -> Optional[str]:
    """Значение флага или None."""
    row = fetch_one(
        "SELECT flag_value FROM save_flag WHERE save_id=? AND flag_key=?",
        (save_id, key),
    )
    return row["flag_value"] if row else None


def get_all_flags(save_id: int) -> dict[str, str]:
    """Все флаги сохранения как словарь."""
    rows = fetch_all(
        "SELECT flag_key, flag_value FROM save_flag WHERE save_id=?",
        (save_id,),
    )
    return {r["flag_key"]: r["flag_value"] for r in rows}


# ---------- INVENTORY (Ф18–Ф19) ----------

def add_item(save_id: int, item_id: int, quantity: int = 1) -> None:
    """Добавить предмет в инвентарь (суммирует количество)."""
    execute(
        """
        INSERT INTO inventory (save_id, item_id, quantity)
        VALUES (?, ?, ?)
        ON CONFLICT (save_id, item_id)
        DO UPDATE SET quantity = inventory.quantity + excluded.quantity
        """,
        (save_id, item_id, quantity),
    )


def remove_item(save_id: int, item_id: int, quantity: int = 1) -> None:
    """Убрать предмет; при quantity <= 0 строка удаляется."""
    execute(
        "UPDATE inventory SET quantity = quantity - ? "
        "WHERE save_id=? AND item_id=?",
        (quantity, save_id, item_id),
    )
    execute(
        "DELETE FROM inventory WHERE save_id=? AND item_id=? AND quantity<=0",
        (save_id, item_id),
    )


def get_inventory(save_id: int) -> list[dict]:
    """Инвентарь сохранения с полными данными предметов."""
    return fetch_all(
        """
        SELECT i.inventory_id, i.item_id, i.quantity,
               it.name, it.item_type, it.effect_hp, it.effect_mp,
               it.effect_luck, it.is_key_item
        FROM inventory i
        JOIN item it ON it.item_id = i.item_id
        WHERE i.save_id = ?
        ORDER BY it.name
        """,
        (save_id,),
    )


def has_item(save_id: int, item_id: int) -> bool:
    """Есть ли предмет в инвентаре (количество > 0)."""
    row = fetch_one(
        "SELECT 1 AS x FROM inventory WHERE save_id=? AND item_id=? AND quantity>0",
        (save_id, item_id),
    )
    return row is not None


# ============================================================
# 4. НАЧАЛЬНОЕ НАПОЛНЕНИЕ СПРАВОЧНИКОВ
# ============================================================

HEROES = [
    ("Биоволк",        "Существо из лаборатории, крепкое и выносливое", 3, 0, 0),
    ("Бабка",          "Знает заговоры и травы, сильна в магии",       1, 3, 0),
    ("Петух",          "Задиристый боец, полагается на удачу",         1, 0, 3),
    ("Вредная девочка","Мелкая, но проказливая: ловка и хитра",        0, 2, 2),
]

ITEMS = [
    ("Зелье лечения",   "potion",  3, 0, 0, 0),
    ("Зелье маны",      "potion",  0, 3, 0, 0),
    ("Письмо старосты", "key",     0, 0, 0, 1),
    ("Ключ от подвала", "key",     0, 0, 0, 1),
    ("Факел",           "utility", 0, 0, 0, 0),
    ("Верёвка",         "utility", 0, 0, 0, 0),
]

ENEMIES = [
    ("Крыса-мутант",  6, 0, 11, 1, 1, 3, "aggressive"),
    ("Скелет-страж", 10, 0, 14, 2, 2, 4, "defensive"),
    ("Леший",        14, 4, 16, 3, 3, 6, "mixed"),
]

# Демо-сцена + ветвление (для проверки связей)
SCENES = [
    (1, "Начало пути", "Вы просыпаетесь в лаборатории. Выход рядом.", 12, 0, None),
    (2, "Тёмный коридор", "Коридор разветвляется. Слышен шорох.", 14, 0, None),
    (3, "Побег", "Вы выбрались наружу. Свобода!", None, 1, "escape"),
    (4, "Логово крыс", "Стая крыс преграждает путь.", 13, 0, None),
]

CHOICES = [
    # (scene_id, text, check_type, dc_override, required_item_id,
    #  set_flag_key, set_flag_value, display_order)
    (1, "Осмотреться (LUCK)",   "luck", 12, None, "looked_around", "yes", 1),
    (1, "Бежать к выходу (HP)", "hp",   13, None, "ran_early",     "yes", 2),
    (2, "Пойти на шорох",       "luck", 14, None, None, None, 1),
    (2, "Красться тихо",        "luck", 15, None, None, None, 2),
]

OUTCOMES = [
    # (choice_id, result_type, next_scene_id, hp_delta, mp_delta, luck_delta,
    #  grant_item_id, set_flag_key, set_flag_value, start_combat_id, ending_code)
    (1, "success", 2, 0, 0, 0, None, None, None, None, None),
    (1, "partial", 2, -1, 0, 0, None, None, None, None, None),
    (1, "fail",    4, -2, 0, 0, None, None, None, None, None),
    (2, "success", 3, 0, 0, 0, None, None, None, None, None),
    (2, "fail",    4, -3, 0, 0, None, None, None, None, None),
    (3, "success", 4, 0, 0, 0, None, None, None, None, None),
    (4, "success", 3, 0, 0, 0, None, None, None, None, None),
]


def seed_reference_data() -> None:
    """Заполнить справочники, если таблицы пусты."""
    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM hero").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO hero (name, description, bonus_hp, bonus_mp, bonus_luck) "
                "VALUES (?, ?, ?, ?, ?)",
                HEROES,
            )
        if conn.execute("SELECT COUNT(*) FROM item").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO item (name, item_type, effect_hp, effect_mp, "
                "effect_luck, is_key_item) VALUES (?, ?, ?, ?, ?, ?)",
                ITEMS,
            )
        if conn.execute("SELECT COUNT(*) FROM enemy").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO enemy (name, hp, mp, defense_dc, attack_mod, "
                "damage_min, damage_max, ai_behavior) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ENEMIES,
            )
        if conn.execute("SELECT COUNT(*) FROM scene").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO scene (chapter_no, title, description, dc, "
                "is_ending, ending_code) VALUES (?, ?, ?, ?, ?, ?)",
                SCENES,
            )
        if conn.execute("SELECT COUNT(*) FROM choice").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO choice (scene_id, text, check_type, dc_override, "
                "required_item_id, set_flag_key, set_flag_value, display_order) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                CHOICES,
            )
        if conn.execute("SELECT COUNT(*) FROM choice_outcome").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO choice_outcome (choice_id, result_type, next_scene_id, "
                "hp_delta, mp_delta, luck_delta, grant_item_id, set_flag_key, "
                "set_flag_value, start_combat_id, ending_code) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                OUTCOMES,
            )


def init_database() -> None:
    """Инициализировать БД: схема + справочники. Вызывать при старте игры."""
    init_db()
    seed_reference_data()


# ============================================================
# 5. ДЕМОНСТРАЦИЯ (запуск файла напрямую)
# ============================================================

def _demo() -> None:
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    init_database()

    print("=== Герои ===")
    for h in get_all_heroes():
        print(f"  #{h['hero_id']} {h['name']} "
              f"(HP+{h['bonus_hp']} MP+{h['bonus_mp']} LUCK+{h['bonus_luck']})")

    print("\n=== Сцены ===")
    for s in fetch_all("SELECT * FROM scene ORDER BY scene_id"):
        ending = f" [КОНЦОВКА: {s['ending_code']}]" if s["ending_code"] else ""
        print(f"  #{s['scene_id']} гл.{s['chapter_no']}: {s['title']}{ending}")

    start = get_start_scene()
    print(f"\nСтартовая сцена: #{start['scene_id']} — {start['title']}")

    print("\n=== Выборы на стартовой сцене ===")
    for c in get_choices(start["scene_id"]):
        print(f"  #{c['choice_id']} {c['text']} (проверка: {c['check_type']}, "
              f"DC={c['dc_override']})")

    # Новая игра
    hero = get_all_heroes()[0]
    save_id = create_save(hero["hero_id"], "Тестер", 10, 5, 5,
                          current_scene_id=start["scene_id"])
    print(f"\nСоздано сохранение #{save_id}")

    # Инвентарь и флаги
    add_item(save_id, 1, 2)      # 2 зелья лечения
    add_item(save_id, 5, 1)      # факел
    set_flag(save_id, "intro_done", "yes")
    print("Инвентарь:", [(i["name"], i["quantity"]) for i in get_inventory(save_id)])
    print("Флаги:", get_all_flags(save_id))

    # Демонстрация ветвления: выбор #1, результат success -> сцена 2
    outcome = get_outcome(1, "success")
    if outcome:
        update_save_scene(save_id, outcome["next_scene_id"])
        update_save_stats(save_id,
                          10 + outcome["hp_delta"],
                          5 + outcome["mp_delta"],
                          5 + outcome["luck_delta"])
        if outcome["grant_item_id"]:
            add_item(save_id, outcome["grant_item_id"])
        if outcome["set_flag_key"]:
            set_flag(save_id, outcome["set_flag_key"], outcome["set_flag_value"])
    cur = get_save(save_id)
    print(f"После выбора: сцена #{cur['current_scene_id']}, "
          f"HP={cur['hp']}, MP={cur['mp']}, LUCK={cur['luck']}")

    # Проверка ограничения Ф1 (имя 1..20)
    try:
        create_save(hero["hero_id"], "x" * 25, 1, 1, 1)
        print("ОШИБКА: ограничение имени не сработало")
    except sqlite3.IntegrityError:
        print("CHECK длины имени работает (Ф1) ✓")

    # Проверка уникальности исхода
    print("Исходы выбора #1:",
          [o["result_type"] for o in fetch_all(
              "SELECT result_type FROM choice_outcome WHERE choice_id=1")])


if __name__ == "__main__":
    _demo()
