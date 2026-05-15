import sqlite3
import os
import random
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'pokemon.db')

# ---------------- INIT ----------------
def init_db():
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()

    # Tabella Utenti
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        coins INTEGER DEFAULT 100,
        last_trivia TIMESTAMP,
        first_name TEXT,
        last_gym TIMESTAMP,
        favorite_id INTEGER,
        team_id INTEGER,
        last_daily TIMESTAMP,
        catch_streak INTEGER DEFAULT 0,
        pokedex_code INTEGER
    )''')

    # Tabella Team
    cursor.execute('''CREATE TABLE IF NOT EXISTS teams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE,
        leader_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    # Tabella Gruppi
    cursor.execute('''CREATE TABLE IF NOT EXISTS groups (
        chat_id INTEGER PRIMARY KEY,
        message_count INTEGER DEFAULT 0,
        spawn_threshold INTEGER DEFAULT 50,
        current_pokemon_id INTEGER,
        current_pokemon_name TEXT,
        last_raid TIMESTAMP,
        raid_frequency_days INTEGER DEFAULT 7,
        manual_raid_cooldown INTEGER DEFAULT 24,
        last_manual_raid TIMESTAMP
    )''')

    # Tabella Inventario
    cursor.execute('''CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        pokemon_id INTEGER,
        pokemon_name TEXT,
        species_id INTEGER
    )''')

    # Tabella relazione utenti/gruppi per classifiche locali
    cursor.execute('''CREATE TABLE IF NOT EXISTS user_groups (
        user_id INTEGER,
        chat_id INTEGER,
        PRIMARY KEY (user_id, chat_id)
    )''')
    
    # Tabella Cache Pokemon
    cursor.execute('''CREATE TABLE IF NOT EXISTS pokemon_cache (
        id INTEGER PRIMARY KEY, 
        name TEXT, 
        types TEXT, 
        region TEXT, 
        gen TEXT, 
        rarity TEXT, 
        sprite_url TEXT, 
        power INTEGER, 
        species_id INTEGER,
        description TEXT,
        color TEXT,
        habitat TEXT,
        shape TEXT,
        capture_rate INTEGER
    )''')

    # Tabella Raid
    cursor.execute('''CREATE TABLE IF NOT EXISTS raids (
        chat_id INTEGER PRIMARY KEY,
        pokemon_id INTEGER,
        pokemon_name TEXT,
        hp INTEGER,
        max_hp INTEGER,
        status TEXT DEFAULT 'open',
        creator_id INTEGER
    )''')

    # Tabella Partecipanti Raid
    cursor.execute('''CREATE TABLE IF NOT EXISTS raid_participants (
        chat_id INTEGER,
        user_id INTEGER,
        pokemon_id INTEGER,
        pokemon_name TEXT,
        power INTEGER,
        PRIMARY KEY (chat_id, user_id)
    )''')

    # Tabella Messaggi Bot (per reset totale)
    cursor.execute('''CREATE TABLE IF NOT EXISTS bot_messages (
        chat_id INTEGER, 
        message_id INTEGER
    )''')

    # Migrazione: Aggiunta colonne se mancanti
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN favorite_id INTEGER")
    except: pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN team_id INTEGER")
    except: pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN last_daily TIMESTAMP")
    except: pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN catch_streak INTEGER DEFAULT 0")
    except: pass
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN pokedex_code INTEGER")
    except: pass
    try:
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_pokedex_code ON users(pokedex_code)")
    except: pass
    try:
        cursor.execute("ALTER TABLE pokemon_cache ADD COLUMN description TEXT")
    except: pass
    try:
        cursor.execute("ALTER TABLE pokemon_cache ADD COLUMN color TEXT")
    except: pass
    try:
        cursor.execute("ALTER TABLE pokemon_cache ADD COLUMN habitat TEXT")
    except: pass
    try:
        cursor.execute("ALTER TABLE pokemon_cache ADD COLUMN shape TEXT")
    except: pass
    try:
        cursor.execute("ALTER TABLE pokemon_cache ADD COLUMN capture_rate INTEGER")
    except: pass
    try:
        cursor.execute("ALTER TABLE raids ADD COLUMN current_hp INTEGER")
    except: pass
    try:
        cursor.execute("ALTER TABLE raids ADD COLUMN creator_id INTEGER")
    except: pass

    conn.commit(); conn.close()

# ---------------- USER ----------------
def get_user(u_id, username=None, first_name=None):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (u_id,))
    u = cursor.fetchone()

    if not u:
        name = first_name or username or f"User {u_id}"
        cursor.execute('INSERT INTO users (user_id, username, first_name, coins) VALUES (?, ?, ?, 100)', (u_id, username, name))
        conn.commit()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (u_id,))
        u = cursor.fetchone()
    elif first_name and u[4] != first_name:
        cursor.execute('UPDATE users SET first_name = ? WHERE user_id = ?', (first_name, u_id))
        conn.commit()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (u_id,))
        u = cursor.fetchone()

    needs_pokedex_code = len(u) <= 10 or not u[10]
    if needs_pokedex_code:
        code = _assign_pokedex_code(cursor, u_id)
        conn.commit()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (u_id,))
        u = cursor.fetchone()

    conn.close()
    return u

def _assign_pokedex_code(cursor, user_id):
    for _ in range(50):
        code = random.randint(100000, 999999)
        try:
            cursor.execute('UPDATE users SET pokedex_code = ? WHERE user_id = ?', (code, user_id))
            return code
        except sqlite3.IntegrityError:
            continue
    code = 100000 + (abs(int(user_id)) % 900000)
    cursor.execute('UPDATE users SET pokedex_code = ? WHERE user_id = ?', (code, user_id))
    return code

def get_user_by_pokedex_code(code):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE pokedex_code = ?', (int(code),))
    u = cursor.fetchone()
    conn.close()
    return u

def update_coins(u, a):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET coins = coins + ? WHERE user_id = ?', (a, u))
    conn.commit(); conn.close()

def update_last_daily(u, ts):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET last_daily = ? WHERE user_id = ?', (ts, u))
    conn.commit(); conn.close()

def increment_catch_streak(u):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET catch_streak = COALESCE(catch_streak, 0) + 1 WHERE user_id = ?', (u,))
    conn.commit()
    cursor.execute('SELECT catch_streak FROM users WHERE user_id = ?', (u,))
    streak = cursor.fetchone()[0]
    conn.close()
    return streak

def set_favorite(user_id, p_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET favorite_id = ? WHERE user_id = ?', (p_id, user_id))
    conn.commit(); conn.close()

# ---------------- TEAM ----------------
def create_team(leader_id, name):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    try:
        cursor.execute('INSERT INTO teams (name, leader_id) VALUES (?, ?)', (name, leader_id))
        t_id = cursor.lastrowid
        cursor.execute('UPDATE users SET team_id = ? WHERE user_id = ?', (t_id, leader_id))
        conn.commit()
        return t_id
    except:
        return None
    finally:
        conn.close()

def join_team(user_id, team_name):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT id FROM teams WHERE LOWER(name) = LOWER(?)', (team_name,))
    t = cursor.fetchone()
    if not t:
        conn.close(); return False

    cursor.execute('SELECT team_id FROM users WHERE user_id = ?', (user_id,))
    curr_t = cursor.fetchone()
    if curr_t and curr_t[0]:
        conn.close(); return False

    cursor.execute('UPDATE users SET team_id = ? WHERE user_id = ?', (t[0], user_id))
    conn.commit(); conn.close(); return True

def leave_team(user_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET team_id = NULL WHERE user_id = ?', (user_id,))
    conn.commit(); conn.close()

def rename_team(leader_id, new_name):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    try:
        cursor.execute('UPDATE teams SET name = ? WHERE leader_id = ?', (new_name, leader_id))
        success = cursor.rowcount > 0
        conn.commit(); return success
    except:
        return False
    finally:
        conn.close()

def get_user_team(user_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('''
        SELECT t.id, t.name, t.leader_id, l.first_name
        FROM teams t
        JOIN users u ON u.team_id = t.id
        LEFT JOIN users l ON t.leader_id = l.user_id
        WHERE u.user_id = ?
    ''', (user_id,))
    res = cursor.fetchone()
    conn.close()
    return res

def get_team_members(team_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT user_id, first_name FROM users WHERE team_id = ?', (team_id,))
    res = cursor.fetchall()
    conn.close()
    return res

def kick_member(leader_id, target_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT id FROM teams WHERE leader_id = ?', (leader_id,))
    team = cursor.fetchone()
    if not team:
        conn.close(); return False
    team_id = team[0]
    cursor.execute('SELECT team_id FROM users WHERE user_id = ?', (target_id,))
    t = cursor.fetchone()
    if not t or t[0] != team_id or target_id == leader_id:
        conn.close(); return False
    cursor.execute('UPDATE users SET team_id = NULL WHERE user_id = ?', (target_id,))
    conn.commit(); conn.close(); return True

# ---------------- INVENTORY ----------------
def add_pokemon(u, p, n, s=None):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    if s is None:
        cursor.execute('SELECT species_id FROM pokemon_cache WHERE id = ?', (p,))
        r = cursor.fetchone(); s = r[0] if r else p
    cursor.execute('INSERT INTO inventory (user_id, pokemon_id, pokemon_name, species_id) VALUES (?, ?, ?, ?)', (u, p, n, s))
    conn.commit(); conn.close()

def get_user_inventory(u):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT pokemon_id, pokemon_name, COUNT(*), species_id FROM inventory WHERE user_id = ? GROUP BY pokemon_id, pokemon_name ORDER BY species_id ASC, pokemon_id ASC', (u,))
    r = cursor.fetchall(); conn.close(); return r

def transfer_pokemon(from_id, to_id, p_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT id, pokemon_name, species_id FROM inventory WHERE user_id = ? AND pokemon_id = ? LIMIT 1', (from_id, p_id))
    item = cursor.fetchone()
    if item:
        cursor.execute('DELETE FROM inventory WHERE id = ?', (item[0],))
        cursor.execute('INSERT INTO inventory (user_id, pokemon_id, pokemon_name, species_id) VALUES (?, ?, ?, ?)', (to_id, p_id, item[1], item[2]))
        conn.commit(); conn.close(); return True
    conn.close(); return False

def get_user_pokemon(user_id, q):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    if str(q).isdigit():
        cursor.execute('SELECT pokemon_id, pokemon_name FROM inventory WHERE user_id = ? AND pokemon_id = ? LIMIT 1', (user_id, int(q)))
    else:
        clean = q.lower().replace(".", "").replace("-", " ").strip()
        search_like = f"%{clean.replace(' ', '%')}%"
        cursor.execute('''SELECT pokemon_id, pokemon_name FROM inventory 
                          WHERE user_id = ? AND (LOWER(pokemon_name) LIKE ? OR pokemon_name LIKE ?) 
                          ORDER BY LENGTH(pokemon_name) ASC LIMIT 1''', (user_id, search_like, f"%{q}%"))
    res = cursor.fetchone(); conn.close(); return res

# ---------------- CACHE ----------------
def get_pokemon_from_cache(p_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM pokemon_cache WHERE id = ?', (p_id,))
    r = cursor.fetchone(); conn.close(); return r

def save_pokemon_to_cache(p):
    if not p or not isinstance(p, dict): return
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('''INSERT OR REPLACE INTO pokemon_cache
        (id, name, types, region, gen, rarity, sprite_url, power, species_id, description, color, habitat, shape, capture_rate)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            p["id"], p["name"], "/".join(p["types"]), p["region"], p["gen"],
            p["rarity"], p["sprite"], p["power"], p["species_id"],
            p.get("description"), p.get("color"), p.get("habitat"),
            p.get("shape"), p.get("capture_rate")
        ))
    conn.commit(); conn.close()

def get_pokemon_owners(p_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('''SELECT DISTINCT u.first_name FROM users u 
                      JOIN inventory i ON u.user_id = i.user_id 
                      WHERE i.pokemon_id = ?''', (p_id,))
    r = [r[0] for r in cursor.fetchall()]; conn.close(); return r

def get_pokemon_owner_counts(p_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('''SELECT u.first_name, COUNT(i.id) as qty
                      FROM users u
                      JOIN inventory i ON u.user_id = i.user_id
                      WHERE i.pokemon_id = ?
                      GROUP BY u.user_id, u.first_name
                      ORDER BY qty DESC, u.first_name ASC''', (p_id,))
    r = cursor.fetchall(); conn.close(); return r

def search_pokemon_cache(q):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM pokemon_cache WHERE name LIKE ? LIMIT 15', (f"%{q}%",))
    res = cursor.fetchall(); conn.close(); return res

def get_pokemon_by_rarity(r, limit=1):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT id, name, species_id FROM pokemon_cache WHERE rarity LIKE ? ORDER BY RANDOM() LIMIT ?', (f"%{r}%", limit))
    res = cursor.fetchall(); conn.close(); return res

# ---------------- GROUP ----------------
def get_group(c):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM groups WHERE chat_id = ?', (c,))
    g = cursor.fetchone()
    if not g:
        cursor.execute('INSERT INTO groups (chat_id, spawn_threshold, raid_frequency_days, manual_raid_cooldown) VALUES (?, 50, 7, 24)')
        conn.commit(); g = (c, 0, 50, None, None, None, 7, 24, None)
    conn.close(); return g

def increment_message_count(c):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE groups SET message_count = message_count + 1 WHERE chat_id = ?', (c,))
    conn.commit(); conn.close()

def update_group_spawn(c, p, n, t):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE groups SET current_pokemon_id = ?, current_pokemon_name = ?, message_count = 0, spawn_threshold = ? WHERE chat_id = ?', (p, n, t, c))
    conn.commit(); conn.close()

def update_group_settings(chat_id, spawn=None, raid_days=None, manual_cooldown=None):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    if spawn: cursor.execute('UPDATE groups SET spawn_threshold = ? WHERE chat_id = ?', (spawn, chat_id))
    if raid_days: cursor.execute('UPDATE groups SET raid_frequency_days = ? WHERE chat_id = ?', (raid_days, chat_id))
    if manual_cooldown is not None: cursor.execute('UPDATE groups SET manual_raid_cooldown = ? WHERE chat_id = ?', (manual_cooldown, chat_id))
    conn.commit(); conn.close()

def update_last_manual_raid(chat_id, ts):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE groups SET last_manual_raid = ? WHERE chat_id = ?', (ts, chat_id))
    conn.commit(); conn.close()

# ---------------- RAID ----------------
def get_active_raid(chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM raids WHERE chat_id = ? AND status = "open"', (chat_id,))
    r = cursor.fetchone(); conn.close(); return r

def create_raid(chat_id, p_id, name, hp, creator_id=None):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('INSERT OR REPLACE INTO raids (chat_id, pokemon_id, pokemon_name, hp, max_hp, status, creator_id) VALUES (?, ?, ?, ?, ?, "open", ?)', (chat_id, p_id, name, hp, hp, creator_id))
    conn.commit(); conn.close()

def join_raid(chat_id, user_id, p_id, p_name, power):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('INSERT OR REPLACE INTO raid_participants (chat_id, user_id, pokemon_id, pokemon_name, power) VALUES (?, ?, ?, ?, ?)', (chat_id, user_id, p_id, p_name, power))
    conn.commit(); conn.close()

def get_raid_participants(chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT * FROM raid_participants WHERE chat_id = ?', (chat_id,))
    r = cursor.fetchall(); conn.close(); return r

def close_raid(chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE raids SET status = "closed" WHERE chat_id = ?', (chat_id,))
    cursor.execute('DELETE FROM raid_participants WHERE chat_id = ?', (chat_id,))
    conn.commit(); conn.close()

def reset_group_activity(chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE groups SET current_pokemon_id = NULL, current_pokemon_name = NULL WHERE chat_id = ?', (chat_id,))
    cursor.execute('UPDATE raids SET status = "closed" WHERE chat_id = ?', (chat_id,))
    cursor.execute('DELETE FROM raid_participants WHERE chat_id = ?', (chat_id,))
    conn.commit(); conn.close()

# ---------------- MESSAGES ----------------
def add_bot_message(chat_id, msg_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('INSERT INTO bot_messages (chat_id, message_id) VALUES (?, ?)', (chat_id, msg_id))
    conn.commit(); conn.close()

def get_and_clear_messages(chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('SELECT message_id FROM bot_messages WHERE chat_id = ?', (chat_id,))
    msgs = [r[0] for r in cursor.fetchall()]
    cursor.execute('DELETE FROM bot_messages WHERE chat_id = ?', (chat_id,))
    conn.commit(); conn.close()
    return msgs

# ---------------- LEADERBOARD ----------------
def get_leaderboard(chat_id, sort_by="coins"):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    if chat_id:
        if sort_by == "coins":
            cursor.execute('''SELECT u.first_name, u.coins FROM users u 
                              JOIN user_groups ug ON u.user_id = ug.user_id 
                              WHERE ug.chat_id = ? ORDER BY u.coins DESC LIMIT 10''', (chat_id,))
        else:
            cursor.execute('''SELECT u.first_name, COUNT(i.id) as count FROM users u 
                              JOIN user_groups ug ON u.user_id = ug.user_id 
                              JOIN inventory i ON u.user_id = i.user_id 
                              WHERE ug.chat_id = ? GROUP BY u.user_id ORDER BY count DESC LIMIT 10''', (chat_id,))
    else:
        if sort_by == "coins":
            cursor.execute('SELECT first_name, coins FROM users ORDER BY coins DESC LIMIT 10')
        else:
            cursor.execute('''SELECT u.first_name, COUNT(i.id) as count FROM users u 
                              JOIN inventory i ON u.user_id = i.user_id 
                              GROUP BY u.user_id ORDER BY count DESC LIMIT 10''')
    res = cursor.fetchall(); conn.close(); return res

def get_team_leaderboard(sort_by="poke"):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    if sort_by == "poke":
        cursor.execute('''SELECT t.name, COUNT(i.id) as count FROM teams t 
                          JOIN users u ON t.id = u.team_id 
                          JOIN inventory i ON u.user_id = i.user_id 
                          GROUP BY t.id ORDER BY count DESC LIMIT 10''')
    else:
        cursor.execute('''SELECT t.name, SUM(u.coins) as total_coins FROM teams t 
                          JOIN users u ON t.id = u.team_id 
                          GROUP BY t.id ORDER BY total_coins DESC LIMIT 10''')
    res = cursor.fetchall(); conn.close(); return res

def register_user_in_group(user_id, chat_id):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('INSERT OR IGNORE INTO user_groups (user_id, chat_id) VALUES (?, ?)', (user_id, chat_id))
    conn.commit(); conn.close()

def update_last_trivia(u, ts):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET last_trivia = ? WHERE user_id = ?', (ts, u))
    conn.commit(); conn.close()

def update_last_gym(u, ts):
    conn = sqlite3.connect(DB_PATH); cursor = conn.cursor()
    cursor.execute('UPDATE users SET last_gym = ? WHERE user_id = ?', (ts, u))
    conn.commit(); conn.close()
