import os
import sys
import random
import logging
import uuid
from datetime import datetime, timedelta
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InlineQueryResultArticle, InlineQueryResultPhoto, InputTextMessageContent
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, InlineQueryHandler, filters, ContextTypes
from telegram.constants import ParseMode
from telegram.error import BadRequest

import database as db
import pokeapi_helper as api

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
BOT_OWNER_ID = os.getenv("BOT_OWNER_ID")
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram.ext.Application").setLevel(logging.INFO)
db.init_db()

# --- Tabella Vantaggi di Tipo ---
TYPE_ADVANTAGE = {
    "fire": ["grass", "bug", "ice", "steel"], "water": ["fire", "ground", "rock"],
    "grass": ["water", "ground", "rock"], "electric": ["water", "flying"],
    "ice": ["grass", "ground", "flying", "dragon"], "fighting": ["normal", "ice", "rock", "steel"],
    "poison": ["grass", "fairy"], "ground": ["fire", "electric", "poison", "rock", "steel"],
    "flying": ["grass", "fighting", "bug"], "psychic": ["fighting", "poison"],
    "bug": ["grass", "psychic", "dark"], "rock": ["fire", "ice", "flying", "bug"],
    "ghost": ["psychic", "ghost"], "dragon": ["dragon"], "steel": ["ice", "rock", "fairy"],
    "fairy": ["fighting", "dragon", "dark"]
}

# --- FUNZIONI DI SUPPORTO ---
def is_name_match(user_input, target_name):
    def normalize(s): return s.lower().replace("-", " ").replace(".", "").replace(" ", "").strip()
    n_i, n_t = normalize(user_input), normalize(target_name)
    return n_i in n_t or n_t in n_i

def is_bot_owner(user_id):
    return BOT_OWNER_ID and str(user_id) == BOT_OWNER_ID

def md_escape(value):
    text = str(value or "")
    for ch in ("_", "*", "`", "["):
        text = text.replace(ch, f"\\{ch}")
    return text

def get_catch_reward(pokemon):
    rarity = pokemon[5] if pokemon else "Comune"
    power = pokemon[7] if pokemon and pokemon[7] else 300
    reward = 15
    if "Misterioso" in rarity:
        reward = 250
    elif "Leggendario" in rarity:
        reward = 180
    elif power >= 600:
        reward = 90
    elif power >= 500:
        reward = 60
    elif power >= 420:
        reward = 35
    return reward

def pokemon_from_cache(row):
    if not row:
        return None
    return {
        "id": row[0],
        "name": row[1],
        "types": row[2].split("/") if row[2] else [],
        "region": row[3],
        "gen": row[4],
        "rarity": row[5],
        "sprite": row[6],
        "power": row[7],
        "species_id": row[8],
        "description": row[9] if len(row) > 9 else None,
        "color": row[10] if len(row) > 10 else None,
        "habitat": row[11] if len(row) > 11 else None,
        "shape": row[12] if len(row) > 12 else None,
        "capture_rate": row[13] if len(row) > 13 else None,
    }

def format_types(types):
    return ", ".join(api.TYPE_MAP.get(t, t.capitalize()) for t in types) if types else "Sconosciuto"

def compact_description(text, limit=180):
    if not text:
        return "Descrizione non ancora disponibile. Usa /pokemon per aggiornare la scheda."
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."

def format_pokemon_profile(details, owned_count=0, owners=None, compact=False):
    owners = owners or []
    owners_text = ", ".join(md_escape(o) for o in owners[:8]) if owners else "Nessuno"
    if len(owners) > 8:
        owners_text += f" +{len(owners)-8}"
    capture_rate = details.get("capture_rate")
    capture_text = f"`{capture_rate}/255`" if capture_rate is not None else "`?`"
    description = md_escape(compact_description(details.get("description"), 130 if compact else 260))
    return (
        f"📘 *{details['name'].upper()}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_{description}_\n\n"
        f"🆔 ID: `{details['id']}`\n"
        f"🧬 Tipo: `{format_types(details.get('types', []))}`\n"
        f"🌍 Origine: `{details.get('region')}` | `{details.get('gen')}`\n"
        f"⭐ Rarità: `{details.get('rarity')}`\n"
        f"⚔️ Potenza: `{details.get('power')}` | 🎯 Cattura: {capture_text}\n"
        f"🎨 Colore: `{details.get('color') or 'Sconosciuto'}`\n"
        f"🏞️ Habitat: `{details.get('habitat') or 'Sconosciuto'}`\n"
        f"🧩 Forma: `{details.get('shape') or 'Sconosciuta'}`\n"
        f"🎒 Nel tuo box: `x{owned_count}`\n"
        f"👥 Allenatori: {owners_text}\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

def format_owner_counts(owner_counts, limit=8):
    if not owner_counts:
        return "_Nessuno_"
    parts = []
    for name, qty in owner_counts[:limit]:
        parts.append(f"{md_escape(name or 'Allenatore')} `x{qty}`")
    if len(owner_counts) > limit:
        parts.append(f"+{len(owner_counts)-limit}")
    return ", ".join(parts)

def format_global_pokemon_profile(details, owner_counts, compact=False):
    description = md_escape(compact_description(details.get("description"), 130 if compact else 260))
    capture_rate = details.get("capture_rate")
    capture_text = f"`{capture_rate}/255`" if capture_rate is not None else "`?`"
    return (
        f"🌐 *{details['name'].upper()}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_{description}_\n\n"
        f"🆔 ID: `{details['id']}`\n"
        f"🧬 Tipo: `{format_types(details.get('types', []))}`\n"
        f"🌍 Origine: `{details.get('region')}` | `{details.get('gen')}`\n"
        f"⭐ Rarità: `{details.get('rarity')}`\n"
        f"⚔️ Potenza: `{details.get('power')}` | 🎯 Cattura: {capture_text}\n"
        f"👥 Allenatori: {format_owner_counts(owner_counts)}\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )

def format_user_pokedex_selection(details, owner_name, count):
    description = md_escape(compact_description(details.get("description"), 190))
    return (
        f"📖 *{details['name'].upper()}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"_{description}_\n\n"
        f"🆔 ID: `{details['id']}`\n"
        f"🧬 Tipo: `{format_types(details.get('types', []))}`\n"
        f"🌍 Origine: `{details.get('region')}` | `{details.get('gen')}`\n"
        f"⭐ Rarità: `{details.get('rarity')}`\n"
        f"⚔️ Potenza: `{details.get('power')}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 Dal Pokédex di *{md_escape(owner_name)}* • Quantità: `x{count}`"
    )

# --- TIMER SCADENZA ---
async def expire_spawn(context: ContextTypes.DEFAULT_TYPE):
    chat_id, msg_id = context.job.chat_id, context.job.data
    group = db.get_group(chat_id)
    if group[4]:
        db.update_group_spawn(chat_id, None, None, group[2])
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except:
            pass
        await context.bot.send_message(chat_id=chat_id, text="💨 Il Pokémon selvatico è scappato!")

async def expire_raid(context: ContextTypes.DEFAULT_TYPE):
    chat_id, msg_id = context.job.chat_id, context.job.data
    raid = db.get_active_raid(chat_id)
    if raid:
        db.close_raid(chat_id)
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except:
            pass
        await context.bot.send_message(chat_id=chat_id, text="🕒 *RAID FALLITO!*\nNon ci sono stati abbastanza partecipanti in tempo. Il Boss è fuggito!", parse_mode=ParseMode.MARKDOWN)

# --- COMANDI BASE ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    db.get_user(user.id, user.username, user.first_name)
    if update.effective_chat.type != 'private':
        db.register_user_in_group(user.id, update.effective_chat.id)
        msg = await update.message.reply_text(
            "🌟 È tempo di catturare qualche Pokémon!\n"
            "Fai /help per maggiori informazioni!"
        )
        db.add_bot_message(update.effective_chat.id, msg.message_id)
    else:
        await update.message.reply_text(f"👋 Ciao {user.first_name}! Aggiungimi a un gruppo per giocare!")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "📖 *COMANDI DEL POKÉMON BOT*\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🎮 *GIOCO*\n"
        "• /catch [nome] - Cattura il Pokémon spawnato\n"
        "• /spawn - Genera un Pokémon selvatico\n"
        "• /daily - Ricompensa giornaliera\n"
        "• /quiz - Quiz rapido per monete\n"
        "• /gym [nome] - Sfida la palestra\n"
        "• /raid - Stato Raid attivo\n"
        "• /joinraid [nome] - Partecipa al Raid\n"
        "• /cancelraid (/stopraid) - Annulla il Raid\n\n"
        "👥 *TEAM (CLAN)*\n"
        "• /createteam [nome] - Crea il tuo Clan\n"
        "• /jointeam [nome] - Entra in un Clan\n"
        "• /team - Info Clan e membri\n"
        "• /leaveteam - Abbandona il Clan\n"
        "• /renameteam [nome] - Rinomina Clan (Leader)\n"
        "• /kick - Espelli membro (rispondi al msg)\n\n"
        "📊 *COLLEZIONE E SOCIAL*\n"
        "• /pokedex - La tua collezione\n"
        "• /pokemon [nome/ID] - Scheda Pokémon\n"
        "• /fav [nome] - Imposta preferito\n"
        "• /top - Classifiche (Global/Locale)\n\n"
        "💰 *ECONOMIA*\n"
        "• /wallet - Controlla monete\n"
        "• /shop - Negozio\n"
        "• /pay [quantità] - Invia monete (rispondi)\n"
        "• /gift [nome] - Regala Pokémon (rispondi)\n\n"
        "⚙️ *ADMIN*\n"
        "• /setspawn /setraid /reset /restart\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 _Puoi usare `.` al posto di `/`_"
    )
    msg = await update.message.reply_text(help_text, parse_mode=ParseMode.MARKDOWN)
    if update.effective_chat.type != 'private':
        db.add_bot_message(update.effective_chat.id, msg.message_id)

async def wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    u = db.get_user(u_id)
    inv = db.get_user_inventory(u_id)
    team = db.get_user_team(u_id)
    
    total_pokemon = sum(p[2] for p in inv)
    team_name = team[1] if team else "_Nessuno_"
    role = "👑 Leader" if team and team[2] == u_id else "👥 Membro" if team else ""
    catch_streak = u[9] if len(u) > 9 and u[9] else 0

    text = (
        f"🏦 *PORTAFOGLIO DI {u[4].upper()}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🪙 *Monete:* `{u[2]}`\n"
        f"👾 *Pokémon posseduti:* `{total_pokemon}`\n"
        f"🔥 *Serie catture:* `{catch_streak}`\n"
        f"🏰 *Team:* `{team_name}` {role}\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )
    
    msg = await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    db.add_bot_message(update.effective_chat.id, msg.message_id)

async def daily(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    u = db.get_user(u_id, update.effective_user.username, update.effective_user.first_name)
    now = datetime.now()
    if len(u) > 8 and u[8]:
        next_daily = datetime.fromisoformat(u[8]) + timedelta(hours=20)
        if now < next_daily:
            wait = next_daily - now
            msg = await update.message.reply_text(f"⏳ Bonus già ritirato. Torna tra {wait.seconds // 3600}h {(wait.seconds // 60) % 60}m.")
            db.add_bot_message(update.effective_chat.id, msg.message_id)
            return

    inv_count = sum(p[2] for p in db.get_user_inventory(u_id))
    team_bonus = 50 if db.get_user_team(u_id) else 0
    reward = 200 + min(inv_count * 2, 200) + team_bonus
    db.update_coins(u_id, reward)
    db.update_last_daily(u_id, now.isoformat())
    msg = await update.message.reply_text(
        f"🎁 *BONUS GIORNALIERO*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🪙 Hai ricevuto `{reward}` monete!\n"
        f"👾 Bonus collezione: `{min(inv_count * 2, 200)}`\n"
        f"🏰 Bonus team: `{team_bonus}`\n"
        f"━━━━━━━━━━━━━━━━━━━━",
        parse_mode=ParseMode.MARKDOWN
    )
    db.add_bot_message(update.effective_chat.id, msg.message_id)

async def fav(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Specifica il nome o l'ID del Pokémon! Es: `/fav pikachu`", parse_mode=ParseMode.MARKDOWN)
        return
    u_id = update.effective_user.id
    owned = db.get_user_pokemon(u_id, " ".join(context.args))
    if owned:
        db.set_favorite(u_id, owned[0])
        await update.message.reply_text(f"🌟 {api.format_pokemon_name(owned[1])} impostato come preferito!")
    else:
        await update.message.reply_text("Non possiedi quel Pokémon.")

async def restart_bot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if BOT_OWNER_ID:
        if not is_bot_owner(update.effective_user.id):
            await update.message.reply_text("🚫 Solo il proprietario del bot può riavviarlo.")
            return
    elif chat.type == 'private':
        await update.message.reply_text("🚫 Riavvio disabilitato: configura BOT_OWNER_ID nel file .env.")
        return
    else:
        member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
        if member.status not in ['administrator', 'creator']:
            await update.message.reply_text("🚫 Solo gli amministratori possono riavviare il bot.")
            return
    await update.message.reply_text("🔄 Riavvio del bot in corso...")
    os.execv(sys.executable, [sys.executable] + sys.argv)

# --- AMMINISTRAZIONE ---
async def set_spawn(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == 'private': return
    member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
    if member.status in ['administrator', 'creator']:
        if not context.args:
            await update.message.reply_text("Usa: `/setspawn [numero]` (da 10 a 1000)")
            return
        try:
            val = int(context.args[0])
            if 10 <= val <= 1000:
                db.update_group_settings(chat.id, spawn=val)
                await update.message.reply_text(f"✅ Soglia: {val} messaggi.")
            else:
                await update.message.reply_text("❌ Inserisci un valore tra 10 e 1000.")
        except:
            await update.message.reply_text("❌ Inserisci un numero valido.")

async def set_raid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == 'private': return
    member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
    if member.status in ['administrator', 'creator']:
        if not context.args:
            await update.message.reply_text("Usa: `/setraid [giorni]` (da 1 a 7)")
            return
        try:
            val = int(context.args[0])
            if 1 <= val <= 7:
                db.update_group_settings(chat.id, raid_days=val)
                await update.message.reply_text(f"✅ Raid auto: ogni {val} giorni.")
            else:
                await update.message.reply_text("❌ Inserisci un valore tra 1 e 7.")
        except:
            await update.message.reply_text("❌ Inserisci un numero valido.")

async def set_raid_spawn_cooldown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == 'private': return
    member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
    if member.status in ['administrator', 'creator']:
        if not context.args:
            await update.message.reply_text("Usa: `/setraidspawn [ore]` (es: 24)")
            return
        try:
            val = int(context.args[0])
            if val >= 0:
                db.update_group_settings(chat.id, manual_cooldown=val)
                await update.message.reply_text(f"✅ Cooldown /spawnraid: {val} ore.")
        except:
            await update.message.reply_text("❌ Inserisci un numero valido.")

async def spawn_raid_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    c_id = update.effective_chat.id
    if update.effective_chat.type == 'private':
        await update.message.reply_text("❌ Questo comando funziona solo nei gruppi.")
        return
    
    try:
        member = await context.bot.get_chat_member(c_id, update.effective_user.id)
        if member.status not in ['administrator', 'creator']:
            await update.message.reply_text("🚫 Solo gli amministratori possono evocare un Raid.")
            return
    except:
        pass

    group = db.get_group(c_id)
    now = datetime.now()
    
    # Controllo cooldown
    last_manual_str = group[8]
    cooldown_hours = group[7]
    last_manual = datetime.fromisoformat(last_manual_str) if last_manual_str else datetime.min
    
    if now < last_manual + timedelta(hours=cooldown_hours):
        rem = (last_manual + timedelta(hours=cooldown_hours)) - now
        msg = await update.message.reply_text(f"⏳ Raid già spawnato! Riprova tra {rem.seconds // 3600}h {(rem.seconds // 60) % 60}m.")
        db.add_bot_message(c_id, msg.message_id)
        return
        
    if db.get_active_raid(c_id):
        msg = await update.message.reply_text("⚠️ C'è già un Raid attivo!")
        db.add_bot_message(c_id, msg.message_id)
        return

    boss = api.get_raid_boss()
    if not boss:
        await update.message.reply_text("❌ Errore nel recupero del Boss. Riprova.")
        return

    db.create_raid(c_id, boss["id"], boss["name"], boss["hp"], update.effective_user.id)
    db.update_last_manual_raid(c_id, now.isoformat())
    
    msg = await context.bot.send_photo(
        chat_id=c_id,
        photo=boss["sprite"],
        caption=f"🚨 *RAID EVOCATO!*\nBoss: {boss['name']}!\nIl Boss scapperà tra 3 minuti! (Minimo 5 partecipanti), usa /joinraid [[nome/ID]] per partecipare.",
        parse_mode=ParseMode.MARKDOWN
    )
    db.add_bot_message(c_id, msg.message_id)
    context.job_queue.run_once(expire_raid, 180, chat_id=c_id, data=msg.message_id)

async def cancelraid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    c_id = update.effective_chat.id
    u_id = update.effective_user.id
    if update.effective_chat.type == 'private': return
    
    raid = db.get_active_raid(c_id)
    if not raid:
        if update.message:
            await update.message.reply_text("❌ Nessun Raid attivo da annullare.")
        return

    # Solo chi ha avviato il raid (o un admin se il creatore è ignoto) può annullarlo
    is_admin = False
    try:
        member = await context.bot.get_chat_member(c_id, u_id)
        is_admin = member.status in ['administrator', 'creator']
    except: pass

    if raid[7] and raid[7] != u_id and not is_admin:
        if update.message:
            await update.message.reply_text("🚫 Solo chi ha avviato il Raid può annullarlo.")
        elif update.callback_query:
            await update.callback_query.answer("🚫 Solo chi ha avviato il Raid può annullarlo.", show_alert=True)
        return

    db.close_raid(c_id)
    text = "🛑 *RAID ANNULLATO!* Il Boss è fuggito."
    if update.message:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)

async def reset_group(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == 'private':
        await update.message.reply_text("❌ Questo comando funziona solo nei gruppi.")
        return
    
    try:
        member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
        if member.status not in ['administrator', 'creator']:
            await update.message.reply_text("🚫 Solo gli amministratori possono usare questo comando.")
            return
            
        # Recupera e cancella tutti i messaggi salvati del bot
        msg_ids = db.get_and_clear_messages(chat.id)
        count = 0
        for mid in msg_ids:
            try:
                await context.bot.delete_message(chat_id=chat.id, message_id=mid)
                count += 1
            except:
                pass
        
        db.reset_group_activity(chat.id)
        await update.message.reply_text(f"🧹 Reset completato! {count} messaggi rimossi e attività del gruppo pulita.")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Errore durante il reset: {e}")

# --- ECONOMIA ---
async def pay(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.reply_to_message:
        msg = await update.message.reply_text("Rispondi a un messaggio con `/pay [quantità]`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    if not context.args:
        msg = await update.message.reply_text("Specifica la quantità! Es: `/pay 100`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    try:
        amt = int(context.args[0])
        f_id = update.effective_user.id
        t_id = update.message.reply_to_message.from_user.id
        if f_id == t_id:
            msg = await update.message.reply_text("Non puoi inviare monete a te stesso.")
            db.add_bot_message(update.effective_chat.id, msg.message_id)
            return
        if amt <= 0:
            msg = await update.message.reply_text("Inserisci una quantità valida.")
            db.add_bot_message(update.effective_chat.id, msg.message_id)
            return
        u = db.get_user(f_id)
        if u[2] >= amt:
            kb = [[
                InlineKeyboardButton("Conferma", callback_data=f"pay_confirm:{f_id}:{t_id}:{amt}"),
                InlineKeyboardButton("Annulla", callback_data="pay_cancel")
            ]]
            msg = await update.message.reply_text(f"Inviare {amt} monete?", reply_markup=InlineKeyboardMarkup(kb))
            db.add_bot_message(update.effective_chat.id, msg.message_id)
        else:
            msg = await update.message.reply_text("Fondi insufficienti.")
            db.add_bot_message(update.effective_chat.id, msg.message_id)
    except:
        msg = await update.message.reply_text("Inserisci un numero valido.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)

async def pay_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.data == "pay_cancel":
        await query.message.delete()
        return
    _, f_id, t_id, amt = query.data.split(":")
    f_id, t_id, amt = int(f_id), int(t_id), int(amt)
    if query.from_user.id != f_id:
        await query.answer("Non puoi confermare questa transazione!", show_alert=True)
        return
    u = db.get_user(f_id)
    if u[2] >= amt:
        db.update_coins(f_id, -amt)
        db.update_coins(t_id, amt)
        try:
            await query.edit_message_text(f"✅ Trasferite {amt} monete!")
        except BadRequest as e:
            if "Message is not modified" not in str(e):
                raise e
    else:
        await query.answer("Fondi insufficienti!", show_alert=True)

async def gift(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.reply_to_message:
        msg = await update.message.reply_text("Rispondi a un messaggio con `/gift [nome/ID]`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    if not context.args:
        msg = await update.message.reply_text("Specifica il Pokémon! Es: `/gift pikachu` o `/gift 25`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    f_id = update.effective_user.id
    t_id = update.message.reply_to_message.from_user.id
    if f_id == t_id:
        msg = await update.message.reply_text("Non puoi regalare Pokémon a te stesso.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    pk = db.get_user_pokemon(f_id, " ".join(context.args))
    if pk:
        kb = [[
            InlineKeyboardButton("Conferma", callback_data=f"gift_confirm:{f_id}:{t_id}:{pk[0]}"),
            InlineKeyboardButton("Annulla", callback_data="gift_cancel")
        ]]
        msg = await update.message.reply_text(
            f"Regalare {api.format_pokemon_name(pk[1])} (ID: {pk[0]})?",
            reply_markup=InlineKeyboardMarkup(kb)
        )
        db.add_bot_message(update.effective_chat.id, msg.message_id)
    else:
        msg = await update.message.reply_text("Non possiedi quel Pokémon.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)

async def gift_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.data == "gift_cancel":
        await query.message.delete()
        return
    _, f_id, t_id, p_id = query.data.split(":")
    f_id, t_id, p_id = int(f_id), int(t_id), int(p_id)
    if query.from_user.id != f_id:
        await query.answer("Non puoi confermare questo regalo!", show_alert=True)
        return
    if db.transfer_pokemon(f_id, t_id, p_id):
        try:
            await query.edit_message_text("✅ Pokémon regalato con successo!")
        except BadRequest as e:
            if "Message is not modified" not in str(e):
                raise e
    else:
        await query.answer("Errore nel trasferimento!", show_alert=True)

# --- TEAM MIGLIORATO ---
async def createteam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("📛 Usa: `/createteam NomeTeam`", parse_mode=ParseMode.MARKDOWN)
        return
    name = " ".join(context.args)
    u_id = update.effective_user.id
    if db.get_user_team(u_id):
        await update.message.reply_text("❌ Sei già in un team.")
        return
    t_id = db.create_team(u_id, name)
    if t_id:
        await update.message.reply_text(
            f"🏰 *TEAM CREATO*\n"
            f"━━━━━━━━━━━━━━\n"
            f"📛 Nome: *{name}*\n"
            f"👑 Leader: {update.effective_user.first_name}\n"
            f"👥 Membri: 1\n"
            f"━━━━━━━━━━━━━━\n"
            f"Usa `/jointeam {name}` per invitare altri!",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        await update.message.reply_text("❌ Nome già esistente.")

async def jointeam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("🔎 Usa: `/jointeam NomeTeam`", parse_mode=ParseMode.MARKDOWN)
        return
    name = " ".join(context.args)
    u_id = update.effective_user.id
    if db.get_user_team(u_id):
        await update.message.reply_text("❌ Sei già in un team.")
        return
    if db.join_team(u_id, name):
        await update.message.reply_text(
            f"🤝 *ENTRATO NEL TEAM*\n"
            f"━━━━━━━━━━━━━━\n"
            f"🏰 {name}\n"
            f"━━━━━━━━━━━━━━",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        await update.message.reply_text("❌ Team non trovato o sei già in un team.")

async def leaveteam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    team = db.get_user_team(u_id)
    if not team:
        await update.message.reply_text("❌ Non sei in un team.")
        return
    if team[2] == u_id:
        await update.message.reply_text(
            "👑 Sei il Leader!\n"
            "Non puoi uscire dal team.\n"
            "⚠️ (Sistema scioglimento non ancora disponibile)"
        )
        return
    db.leave_team(u_id)
    await update.message.reply_text(f"🚪 Hai lasciato il team *{team[1]}*.", parse_mode=ParseMode.MARKDOWN)

async def renameteam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("✏️ Usa: `/renameteam NuovoNome`")
        return
    new_name = " ".join(context.args)
    u_id = update.effective_user.id
    if db.rename_team(u_id, new_name):
        await update.message.reply_text(f"📝 Team rinominato in *{new_name}*!", parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text("❌ Solo il Leader può farlo o nome già esistente.")

async def team(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    team = db.get_user_team(u_id)
    if not team:
        await update.message.reply_text("❌ Non sei in un team.")
        return
    members = db.get_team_members(team[0])
    leader_name = team[3] if team[3] else "Sconosciuto"
    text = (
        f"🏰 *TEAM: {team[1].upper()}*\n"
        f"━━━━━━━━━━━━━━\n"
        f"👑 Leader: `{leader_name}`\n"
        f"👥 Membri: `{len(members)}`\n"
        f"━━━━━━━━━━━━━━\n"
    )
    for m in members[:15]:
        text += f"• {m[1]}\n"
    if len(members) > 15:
        text += f"\n... e altri {len(members)-15}"
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

async def kick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.reply_to_message:
        await update.message.reply_text("Rispondi al messaggio dell'utente da espellere.")
        return
    leader_id = update.effective_user.id
    target_id = update.message.reply_to_message.from_user.id
    if db.kick_member(leader_id, target_id):
        await update.message.reply_text("🚫 Utente espulso dal team.")
    else:
        await update.message.reply_text("❌ Solo il Leader può espellere.")

# --- PALESTRA ---
# --- GYM ---
GYM_TRAINERS = [
    {"name": "Brock", "type": "rock", "difficulty": 0.82, "badge": "Sasso"},
    {"name": "Misty", "type": "water", "difficulty": 0.90, "badge": "Cascata"},
    {"name": "Lt. Surge", "type": "electric", "difficulty": 0.96, "badge": "Tuono"},
    {"name": "Erika", "type": "grass", "difficulty": 1.02, "badge": "Arcobaleno"},
    {"name": "Sabrina", "type": "psychic", "difficulty": 1.10, "badge": "Palude"},
    {"name": "Blaine", "type": "fire", "difficulty": 1.18, "badge": "Vulcano"},
    {"name": "Giovanni", "type": "ground", "difficulty": 1.28, "badge": "Terra"},
    {"name": "Cynthia", "type": "dragon", "difficulty": 1.42, "badge": "Campione"},
]

def type_label(t):
    return api.TYPE_MAP.get(t, t.capitalize())

def get_type_matchup_multiplier(my_types, opp_types):
    multiplier = 1.0
    for my_type in my_types:
        for opp_type in opp_types:
            if opp_type in TYPE_ADVANTAGE.get(my_type, []):
                multiplier += 0.18
            if my_type in TYPE_ADVANTAGE.get(opp_type, []):
                multiplier -= 0.12
    return max(0.65, min(1.45, multiplier))

def get_cached_or_fetch_pokemon(pokemon_id):
    cached = pokemon_from_cache(db.get_pokemon_from_cache(pokemon_id))
    if cached and cached.get("power") and cached.get("types"):
        return cached
    details = api.get_pokemon_details(pokemon_id)
    if details:
        db.save_pokemon_to_cache(details)
    return details

async def gym(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    user = db.get_user(u_id, update.effective_user.username, update.effective_user.first_name)
    now = datetime.now()
    if user[5] and now < datetime.fromisoformat(user[5]) + timedelta(hours=5):
        wait = datetime.fromisoformat(user[5]) + timedelta(hours=5) - now
        msg = await update.message.reply_text(f"⏳ La palestra è in pausa. Riprova tra {wait.seconds // 3600}h {(wait.seconds // 60) % 60}m.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return

    inv = db.get_user_inventory(u_id)
    if not inv:
        msg = await update.message.reply_text("🎒 Il tuo box è vuoto. Cattura almeno un Pokémon prima di sfidare una palestra.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return

    trainer = random.choice(GYM_TRAINERS)
    candidates = [p for p in api.all_pokemon_list if p["id"] <= 493]
    typed_candidates = []
    for p in candidates:
        cached = pokemon_from_cache(db.get_pokemon_from_cache(p["id"]))
        if cached and trainer["type"] in cached.get("types", []):
            typed_candidates.append(p)
    boss_seed = random.choice(typed_candidates or candidates)
    boss = get_cached_or_fetch_pokemon(boss_seed["id"])
    if not boss:
        msg = await update.message.reply_text("❌ La palestra non è disponibile adesso. Riprova tra poco.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return

    boss_power = int(boss["power"] * trainer["difficulty"])
    
    context.user_data["gym_challenge"] = {
        "trainer": trainer,
        "pokemon": boss,
        "boss_power": boss_power,
        "created_at": now.isoformat()
    }

    choices = []
    for p_id, p_name, count, s_id in inv:
        details = get_cached_or_fetch_pokemon(p_id)
        power = details["power"] if details else 100
        choices.append((power, p_id, p_name, count, details))
    choices.sort(reverse=True, key=lambda item: item[0])

    kb = []
    for power, p_id, p_name, count, details in choices[:8]:
        types = "/".join(type_label(t) for t in details.get("types", [])) if details else "?"
        label = f"{api.format_pokemon_name(p_name)} x{count} • {power} • {types}"
        kb.append([InlineKeyboardButton(label[:64], callback_data=f"gym_fight:{p_id}")])
    kb.append([InlineKeyboardButton("❌ Ritirati", callback_data="gym_close")])

    boss_types = ", ".join(type_label(t) for t in boss["types"])
    reward_preview = int(80 + boss_power * 0.22)
    
    text = (
        f"🏟️ *SFIDA PALESTRA: {trainer['badge'].upper()}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 Capopalestra: *{trainer['name']}*\n"
        f"🧬 Specialità: `{type_label(trainer['type'])}`\n"
        f"🛡️ Avversario: *{boss['name']}*\n"
        f"🔹 Tipo: `{boss_types}`\n"
        f"⚔️ Potenza stimata: `{boss_power}`\n"
        f"🪙 Premio base: `{reward_preview}`\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Scegli uno dei tuoi Pokémon migliori:"
    )
    msg = await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
    db.add_bot_message(update.effective_chat.id, msg.message_id)

async def gym_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.data == "gym_close":
        await query.message.delete()
        return
        
    _, p_id = query.data.split(":")
    challenge = context.user_data.get("gym_challenge")
    if not challenge:
        await query.answer("Sfida scaduta!")
        return

    owned = db.get_user_pokemon(query.from_user.id, p_id)
    if not owned:
        await query.answer("Non possiedi più questo Pokémon.", show_alert=True)
        return

    my_p = get_cached_or_fetch_pokemon(int(p_id))
    if not my_p:
        await query.answer("Dati Pokémon non disponibili. Riprova.", show_alert=True)
        return

    trainer = challenge["trainer"]
    boss = challenge["pokemon"]
    boss_power = challenge["boss_power"]
    matchup = get_type_matchup_multiplier(my_p["types"], boss["types"])
    roll = random.uniform(0.88, 1.18)
    team_bonus = 1.08 if db.get_user_team(query.from_user.id) else 1.0
    final_power = int(my_p["power"] * matchup * roll * team_bonus)
    win = final_power >= boss_power

    db.update_last_gym(query.from_user.id, datetime.now().isoformat())

    matchup_text = "Vantaggio" if matchup > 1.05 else "Svantaggio" if matchup < 0.95 else "Neutro"
    if win:
        reward = int(80 + boss_power * 0.22 + max(0, boss_power - my_p["power"]) * 0.12)
        if trainer["difficulty"] >= 1.25:
            reward += 40
        if db.get_user_team(query.from_user.id):
            reward = int(reward * 1.1)
        db.update_coins(query.from_user.id, reward)
        res = (
            f"🏆 *VITTORIA IN PALESTRA!*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*{my_p['name']}* ha sconfitto *{boss['name']}*.\n\n"
            f"⚔️ Tua forza: `{final_power}`\n"
            f"🛡️ Forza avversaria: `{boss_power}`\n"
            f"🧬 Matchup: `{matchup_text}` x`{matchup:.2f}`\n"
            f"🎖️ Medaglia: `{trainer['badge']}`\n"
            f"🪙 Premio: `{reward}` monete\n"
            f"━━━━━━━━━━━━━━━━━━━━"
        )
    else:
        consolation = random.randint(12, 28)
        db.update_coins(query.from_user.id, consolation)
        res = (
            f"💥 *SCONFITTA IN PALESTRA*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"*{boss['name']}* di {trainer['name']} ha resistito.\n\n"
            f"⚔️ Tua forza: `{final_power}`\n"
            f"🛡️ Forza avversaria: `{boss_power}`\n"
            f"🧬 Matchup: `{matchup_text}` x`{matchup:.2f}`\n"
            f"🪙 Consolazione: `{consolation}` monete\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Prova con un Pokémon che abbia vantaggio di tipo."
        )
        
    context.user_data.pop("gym_challenge", None)
    try:
        await query.edit_message_text(res, parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise

# --- QUIZ ---
async def quiz(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u_id = update.effective_user.id
    u = db.get_user(u_id)
    now = datetime.now()
    if u[3] and now < datetime.fromisoformat(u[3]) + timedelta(minutes=30):
        wait = datetime.fromisoformat(u[3]) + timedelta(minutes=30) - now
        msg = await update.message.reply_text(f"⏳ Prossimo quiz tra {wait.seconds // 60}m {wait.seconds % 60}s.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
    q = api.get_trivia_question()
    if q:
        kb = [[InlineKeyboardButton(o, callback_data=f"quiz:{o}:{q['correct_answer']}")] for o in q["options"]]
        msg = await update.message.reply_text(
            f"{q['question']}",
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode=ParseMode.MARKDOWN
        )
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        db.update_last_trivia(u_id, now.isoformat())

async def quiz_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, sel, corr = query.data.split(":")
    if sel == corr:
        db.update_coins(query.from_user.id, 50)
        try:
            await query.edit_message_text("✅ Esatto! +50 monete")
        except BadRequest as e:
            if "Message is not modified" not in str(e):
                raise e
    else:
        try:
            await query.edit_message_text(f"❌ Sbagliato! Era {corr}.")
        except BadRequest as e:
            if "Message is not modified" not in str(e):
                raise e

# --- SHOP ---
async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [
        [InlineKeyboardButton("📦 Pacchetto Base (100 🪙)", callback_data="buy:base")],
        [InlineKeyboardButton("💎 Pacchetto Raro (500 🪙)", callback_data="buy:rare")],
        [InlineKeyboardButton("✨ Pacchetto Legend (2000 🪙)", callback_data="buy:legend")],
        [InlineKeyboardButton("🔙 Chiudi", callback_data="buy:close")]
    ]
    text = (
        "🛍️ *POKÉSHOP*\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Scegli un pacchetto per espandere la tua collezione!\n\n"
        "📦 *Base*: 1 Pokémon comune\n"
        "💎 *Raro*: 1 Pokémon raro\n"
        "✨ *Legend*: 1 Pokémon leggendario\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )
    if update.message:
        msg = await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
    else:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def buy_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    u_id = query.from_user.id
    u = db.get_user(u_id)
    data = query.data.split(":")
    action = data[1]

    if action == "close":
        await query.message.delete()
        return

    prices = {"base": 100, "rare": 500, "legend": 2000}
    rarities = {"base": "Comune", "rare": "🌟", "legend": "Leggendario"}
    if action not in prices:
        await query.answer("Pacchetto non valido.", show_alert=True)
        return
    
    if u[2] < prices[action]:
        await query.answer("❌ Monete insufficienti!", show_alert=True)
        return

    pool = db.get_pokemon_by_rarity(rarities[action], limit=5)
    p = random.choice(pool) if pool else (1, "Bulbasaur", 1)
    db.update_coins(u_id, -prices[action])
    db.add_pokemon(u_id, p[0], p[1], p[2])
    
    await query.message.edit_text(
        f"🎁 *ACQUISTO RIUSCITO!*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Hai trovato: *{api.format_pokemon_name(p[1])}*!\n"
        f"━━━━━━━━━━━━━━━━━━━━",
        parse_mode=ParseMode.MARKDOWN
    )

# --- RAID ---
async def raid_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    raid = db.get_active_raid(update.effective_chat.id)
    pts = db.get_raid_participants(update.effective_chat.id)
    if raid:
        percentage = (raid[3] / raid[4]) * 100
        hp_bar = get_progress_bar(percentage)
        text = (
            f"🔴 *ALLERTA RAID!* 🔴\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👾 Boss: *{raid[2]}*\n"
            f"❤️ HP: `{hp_bar}` `{raid[3]}/{raid[4]}`\n"
            f"👥 Squadra: `{len(pts)}/5` Allenatori\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Usa /joinraid [Pokémon] per unirti!\n"
            f"Puoi anche annullare il raid qui sotto."
        )
        kb = [[InlineKeyboardButton("🛑 Annulla Raid", callback_data="raid_cancel")]]
        msg = await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
    else:
        msg = await update.message.reply_text("🌕 Nessun Raid attivo. Tutto è tranquillo nel gruppo.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)

async def joinraid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    c_id = update.effective_chat.id
    u_id = update.effective_user.id
    raid = db.get_active_raid(c_id)
    if not raid:
        msg = await update.message.reply_text("Nessun Raid attivo.")
        db.add_bot_message(c_id, msg.message_id)
        return
    if not context.args:
        msg = await update.message.reply_text("Specifica il tuo Pokémon! Es: `/joinraid pikachu`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(c_id, msg.message_id)
        return
    
    owned = db.get_user_pokemon(u_id, " ".join(context.args))
    if raid and owned:
        p_d = api.get_pokemon_details(owned[0])
        if not p_d:
            msg = await update.message.reply_text("❌ Non riesco a recuperare i dati del tuo Pokémon. Riprova tra poco.")
            db.add_bot_message(c_id, msg.message_id)
            return
        db.join_raid(c_id, u_id, owned[0], owned[1], p_d["power"])
        pts = db.get_raid_participants(c_id)
        msg = await update.message.reply_text(f"✅ Unito! ({len(pts)}/5)")
        db.add_bot_message(c_id, msg.message_id)
        if len(pts) >= 5:
            await start_raid_battle(update, context, raid, pts)
    elif not owned:
        msg = await update.message.reply_text("Non hai questo Pokémon!")
        db.add_bot_message(c_id, msg.message_id)

async def start_raid_battle(update, context, raid, pts):
    total_p = sum(p[4] for p in pts)
    c_id = update.effective_chat.id
    if total_p * random.uniform(0.8, 1.2) >= raid[3]:
        rew = random.randint(500, 1000)
        for p in pts:
            u_id = p[1]
            db.update_coins(u_id, rew)
            u_i = db.get_user(u_id)
            u_n = u_i[4] if u_i and u_i[4] else f"Allenatore {u_id}"
            if random.random() < 0.50:
                # Pulisce il nome dal formato [Boss: Nome!] per l'aggiunta in inventario
                clean_name = raid[2].replace("[Boss: ", "").replace("!]", "")
                db.add_pokemon(u_id, raid[1], clean_name)
                await context.bot.send_message(chat_id=c_id, text=f"🌟 {u_n} ha catturato {clean_name}!")
        await context.bot.send_message(chat_id=c_id, text=f"🏆 Il Boss {raid[2]} è stato sconfitto!")
    else:
        await context.bot.send_message(chat_id=c_id, text="💀 *SCONFITTA!*")
    db.close_raid(c_id)

# --- SPAWN ---
spawn_counters = {}

async def spawn_pokemon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    now = datetime.now()
    group = db.get_group(chat_id)
    if group[4]:
        await update.message.reply_text("⚠️ C'è già un Pokémon!")
        return
    if chat_id not in spawn_counters:
        spawn_counters[chat_id] = []
    spawn_counters[chat_id] = [t for t in spawn_counters[chat_id] if now < t + timedelta(minutes=5)]
    if len(spawn_counters[chat_id]) >= 5:
        await update.message.reply_text("⚠️ Limite raggiunto!")
        return
    p = api.get_random_pokemon()
    if p:
        db.save_pokemon_to_cache(p)
        db.update_group_spawn(chat_id, p["id"], p["name"], group[2])
        context.chat_data["spawn_type"] = "coins"
        context.chat_data["spawn_reward"] = get_catch_reward(db.get_pokemon_from_cache(p["id"]))
        msg = await context.bot.send_photo(
            chat_id=chat_id,
            photo=p["sprite"],
            caption=f"❓ *CHI È QUESTO POKÉMON?*\n\nFai /catch per indovinare e guadagnare {context.chat_data['spawn_reward']}🪙!",
            parse_mode=ParseMode.MARKDOWN
        )
        spawn_counters[chat_id].append(now)
        context.job_queue.run_once(expire_spawn, 60, chat_id=chat_id, data=msg.message_id)
    else:
        await update.message.reply_text("❌ Non riesco a recuperare un Pokémon adesso. Riprova tra poco.")

# --- POKEDEX E CLASSIFICHE ---
# --- CLASSIFICHE ---
def get_podium_text(data, title, user_id=None):
    # Estetica migliorata con bordi più puliti e icone
    header = f"🏆 *{title.upper()}*"
    divider = "━━━━━━━━━━━━━━━━━━━━"
    text = f"{header}\n{divider}\n"

    if not data:
        return text + "_Nessun dato disponibile._\n" + divider

    emojis = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    user_rank = None

    # Per il nome utente se non siamo in classifica
    u_data = db.get_user(user_id) if user_id else None
    u_name = u_data[4] if u_data else None

    for i, (name, val) in enumerate(data[:10]):
        rank_icon = emojis[i] if i < 10 else f"`#{i+1}`"
        display_name = name if name else "Allenatore"

        # Evidenzia l'utente corrente
        if u_name and display_name == u_name:
            user_rank = i + 1
            name_str = f"*{display_name}* (Tu)"
        else:
            name_str = display_name

        text += f"{rank_icon} {name_str} • `{val}`\n"

    text += divider + "\n"
    if user_rank:
        text += f"📍 *Tua Posizione:* `#{user_rank}`"
    else:
        text += f"📍 *Non sei in classifica.*"

    return text

async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [
        [InlineKeyboardButton("💰 Monete", callback_data="top_menu:coins")],
        [InlineKeyboardButton("👾 Pokémon", callback_data="top_menu:poke")],
        [InlineKeyboardButton("🏰 Team", callback_data="top_menu:team")]
    ]
    text = (
        "🏆 *CLASSIFICHE GLOBALI E LOCALI*\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Scegli una categoria per visualizzare i migliori allenatori!"
    )

    if update.message:
        msg = await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
    else:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def leaderboard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data.split(":")
    action = data[0]

    await query.answer()

    if action == "top_back":
        await leaderboard(update, context)
        return

    # Se l'azione è top_menu, impostiamo lo scope di default a 'global'
    # Se è top_view, usiamo lo scope fornito
    category = data[1]
    scope = data[2] if action == "top_view" else "global"
    chat_id = update.effective_chat.id if scope == "local" else None

    if category == "team":
        data_list = db.get_team_leaderboard("poke")
        title = "🏰 TOP TEAM (POKÉMON)"
    else:
        data_list = db.get_leaderboard(chat_id, category)
        scope_str = "LOCALE" if scope == "local" else "GLOBALE"
        cat_str = "RICCHI" if category == "coins" else "COLLEZIONISTI"
        title = f"TOP 10 {cat_str} ({scope_str})"

    text = get_podium_text(data_list, title, query.from_user.id)

    # Pulsanti per cambiare scope al volo o tornare indietro
    kb = [
        [
            InlineKeyboardButton("📍 Locale", callback_data=f"top_view:{category}:local"),
            InlineKeyboardButton("🌎 Globale", callback_data=f"top_view:{category}:global")
        ],
        [InlineKeyboardButton("🔙 Menu Categorie", callback_data="top_back")]
    ]

    try:
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        if "Message is not modified" not in str(e):
            raise e

async def pokedex(update: Update, context: ContextTypes.DEFAULT_TYPE):
    inv = db.get_user_inventory(update.effective_user.id)
    await send_pokedex_page(update, inv, update.effective_user.id, 0)

async def pokemon_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        u = db.get_user(update.effective_user.id)
        if u and len(u) > 6 and u[6]:
            query = str(u[6])
        else:
            msg = await update.message.reply_text("Usa: `/pokemon pikachu` oppure imposta un preferito con `/fav pikachu`.", parse_mode=ParseMode.MARKDOWN)
            db.add_bot_message(update.effective_chat.id, msg.message_id)
            return
    else:
        query = " ".join(context.args).lower()

    cached = db.get_pokemon_from_cache(int(query)) if query.isdigit() else None
    details = None
    if cached:
        details = pokemon_from_cache(cached)
        if not details.get("description"):
            fresh = api.get_pokemon_details(details["id"])
            if fresh:
                db.save_pokemon_to_cache(fresh)
                details = fresh
    else:
        details = api.get_pokemon_details(query.replace(" ", "-"))
        if details:
            db.save_pokemon_to_cache(details)

    if not details:
        msg = await update.message.reply_text("❌ Pokémon non trovato o PokeAPI non disponibile.")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return

    owned_count = 0
    for p_id, p_name, count, s_id in db.get_user_inventory(update.effective_user.id):
        if p_id == details["id"]:
            owned_count = count
            break

    owners = db.get_pokemon_owners(details["id"])
    text = format_pokemon_profile(details, owned_count, owners)
    if details["sprite"]:
        msg = await update.message.reply_photo(photo=details["sprite"], caption=text, parse_mode=ParseMode.MARKDOWN)
    else:
        msg = await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
    db.add_bot_message(update.effective_chat.id, msg.message_id)

def get_progress_bar(percentage):
    filled = int(percentage // 10)
    bar = "█" * filled + "░" * (10 - filled)
    return f"|{bar}|"

async def edit_pokedex_message(query, text, keyboard):
    markup = InlineKeyboardMarkup(keyboard)
    try:
        if query.message.photo:
            await query.edit_message_caption(caption=text, reply_markup=markup, parse_mode=ParseMode.MARKDOWN)
        else:
            await query.edit_message_text(text, reply_markup=markup, parse_mode=ParseMode.MARKDOWN)
    except BadRequest as e:
        msg = str(e)
        if "Message is not modified" in msg:
            return
        if query.message.photo:
            await query.message.reply_text(text, reply_markup=markup, parse_mode=ParseMode.MARKDOWN)
        else:
            raise

async def send_pokedex_page(update_or_query, inventory, user_id, page):
    s_idx = page * 10
    items = inventory[s_idx:s_idx+10]
    t_p = (len(inventory)-1)//10+1 if inventory else 1
    u_i = db.get_user(user_id)
    u_n_raw = u_i[4] if u_i and u_i[4] else f"Allenatore {user_id}"
    u_n = md_escape(u_n_raw)
    fav_id = u_i[6]
    pokedex_code = u_i[10] if len(u_i) > 10 else user_id
    
    unique_species = len(set(p[3] for p in inventory))
    perc = min(100, round((unique_species / 1025) * 100, 1))
    
    header = f"✨ *POKÉDEX DI {u_n.upper()}* ✨\n"
    progress = f"📊 *Progresso:* `{get_progress_bar(perc)}` {perc}%\n"
    stats = f"🔎 *Codice:* `{pokedex_code}`\n📑 *Specie:* `{unique_species}/1025` | 📄 *Pagina:* `{page+1}/{t_p}`\n"
    divider = "━━━━━━━━━━━━━━━━━━━━\n"
    
    text = header + progress + stats + divider
    
    if not items:
        text += "\n_Il tuo Pokédex è ancora vuoto..._\n_Vai a caccia nei gruppi!_"
    else:
        for p_id, p_name, count, s_id in items:
            name = api.format_pokemon_name(p_name)
            prefix = f"🆔 `{p_id:03d}`" if p_id < 10000 else "🔹 ` --- `"
            cached = pokemon_from_cache(db.get_pokemon_from_cache(p_id))
            if cached:
                primary_type = api.TYPE_MAP.get(cached["types"][0], cached["types"][0].capitalize()) if cached["types"] else "?"
                rarity = cached["rarity"].replace(" ✨", "").replace(" 🌟", "")
                text += f"{prefix} *{name}* — `x{count}`\n"
                text += f"   `{primary_type}` • `{rarity}` • ⚔️ `{cached['power']}`\n"
            else:
                text += f"{prefix} *{name}* — `x{count}`\n"
    
    text += "\n" + divider
    
    kb = [
        [
            InlineKeyboardButton("⬅️ Indietro", callback_data=f"pk:nav:{user_id}:{page-1}") if page > 0 else InlineKeyboardButton("⏹️", callback_data="none"),
            InlineKeyboardButton("➡️ Avanti", callback_data=f"pk:nav:{user_id}:{page+1}") if page < t_p-1 else InlineKeyboardButton("⏹️", callback_data="none")
        ],
        [
            InlineKeyboardButton("[🌐 Inline]", switch_inline_query_current_chat=str(pokedex_code)),
            InlineKeyboardButton("🗑️ Chiudi", callback_data="pk:close")
        ]
    ]
    if fav_id:
        p_d = db.get_pokemon_from_cache(fav_id)
        if not p_d or not p_d[7]: # Se manca la potenza o non è in cache
            d_api = api.get_pokemon_details(fav_id)
            db.save_pokemon_to_cache(d_api)
            p_d = db.get_pokemon_from_cache(fav_id)
        
        if p_d:
            img = p_d[6]
            if isinstance(update_or_query, Update):
                await update_or_query.message.reply_photo(photo=img, caption=text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
            else:
                await edit_pokedex_message(update_or_query, text, kb)
        else:
            # Fallback se non si riesce a caricare il preferito
            if isinstance(update_or_query, Update):
                await update_or_query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
            else:
                await edit_pokedex_message(update_or_query, text, kb)
    else:
        if isinstance(update_or_query, Update):
            await update_or_query.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)
        else:
            await edit_pokedex_message(update_or_query, text, kb)

async def pokedex_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.data == "pk:close":
        await query.message.delete()
        return
    if query.data.startswith("pk:nav"):
        _, _, uid, pg = query.data.split(":")
        inv = db.get_user_inventory(int(uid))
        await send_pokedex_page(query, inv, int(uid), int(pg))
    await query.answer()

# --- INLINE E MESSAGE COUNTER ---
async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q_obj = update.inline_query
    q = q_obj.query.strip().lower()
    results = []
    
    # 1. Pokedex Personale (Barra vuota)
    if not q:
        inv = db.get_user_inventory(q_obj.from_user.id)
        owner_name = q_obj.from_user.first_name or "Allenatore"
        for p_id, p_name, count, s_id in inv[:25]:
            p_d = db.get_pokemon_from_cache(p_id)
            if p_d:
                name = api.format_pokemon_name(p_name)
                details = pokemon_from_cache(p_d)
                img = details["sprite"] or f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{p_id}.png"
                cap = format_user_pokedex_selection(details, owner_name, count)
                results.append(InlineQueryResultPhoto(
                    id=str(uuid.uuid4()), photo_url=img, thumbnail_url=img,
                    title=f"{name} - {owner_name} x{count}", caption=cap, parse_mode=ParseMode.MARKDOWN
                ))
    
    # 2. Ricerca Pokédex tramite codice riconoscimento
    elif q.isdigit() and db.get_user_by_pokedex_code(q):
        u_i = db.get_user_by_pokedex_code(q)
        target_uid = u_i[0]
        u_n = u_i[4] if u_i and u_i[4] else f"Allenatore {target_uid}"
        inv = db.get_user_inventory(target_uid)
        for p_id, p_name, count, s_id in inv[:25]:
            name = api.format_pokemon_name(p_name)
            cached = pokemon_from_cache(db.get_pokemon_from_cache(p_id))
            if not cached:
                fresh = api.get_pokemon_details(p_id)
                if fresh:
                    db.save_pokemon_to_cache(fresh)
                    cached = fresh
            img = cached["sprite"] if cached and cached["sprite"] else f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{p_id}.png"
            if cached:
                cap = format_user_pokedex_selection(cached, u_n, count)
            else:
                cap = (
                    f"📖 *POKÉDEX DI {u_n.upper()}*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"🛡️ *{name}* — `x{count}`\n"
                    f"🆔 ID: `{p_id}`\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"📌 Dal Pokédex di *{u_n}* • Quantità: `x{count}`"
                )
            results.append(InlineQueryResultPhoto(
                id=str(uuid.uuid4()), photo_url=img, thumbnail_url=img,
                title=f"{name} - {u_n} x{count}", caption=cap, parse_mode=ParseMode.MARKDOWN
            ))

    # 3. Ricerca Globale (Nome o ID corto)
    else:
        matches = [p for p in api.all_pokemon_list if q in p["name"].lower() or q == str(p["id"])]
        for p in matches[:25]:
            p_id = p["id"]
            name = api.format_pokemon_name(p["name"])
            cached = pokemon_from_cache(db.get_pokemon_from_cache(p_id))
            if not cached and (q == str(p_id) or q == p["name"].lower()):
                fresh = api.get_pokemon_details(p_id)
                if fresh:
                    db.save_pokemon_to_cache(fresh)
                    cached = fresh
            img = cached["sprite"] if cached and cached.get("sprite") else f"https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{p_id}.png"
            
            owner_counts = db.get_pokemon_owner_counts(p_id)
            if cached:
                cap = format_global_pokemon_profile(cached, owner_counts, compact=True)
            else:
                id_str = f"🆔 ID: `{p_id:03d}`\n" if p_id < 10000 else ""
                cap = (
                    f"🛡️ *{name.upper()}*\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"{id_str}"
                    f"_Scheda estesa non ancora in cache._\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"👥 *Allenatori:* {format_owner_counts(owner_counts)}"
                )
            results.append(InlineQueryResultPhoto(
                id=str(uuid.uuid4()), photo_url=img, thumbnail_url=img,
                title=f"{name} - Globale", caption=cap, parse_mode=ParseMode.MARKDOWN
            ))

    await q_obj.answer(results, cache_time=1, is_personal=True)

async def message_counter(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text
    if not text: return
    
    # Se è un comando col punto, lo gestiamo manualmente
    if text.startswith('.'):
        await handle_dot_commands(update, context)
        return
    
    # Ignora i comandi normali con / per il conteggio
    if text.startswith('/'): return

    if update.effective_chat.type in ['group', 'supergroup']:
        user = update.effective_user
        c_id = update.effective_chat.id
        db.get_user(user.id, user.username, user.first_name)
        db.register_user_in_group(user.id, c_id)
        db.increment_message_count(c_id)
        group = db.get_group(c_id)
        
        if group[1] + 1 >= group[2] and not group[4]:
            p = api.get_random_pokemon()
            if not p:
                logger.warning("Spawn automatico saltato: PokeAPI non disponibile.")
                return
            db.save_pokemon_to_cache(p)
            db.update_group_spawn(c_id, p["id"], p["name"], group[2])
            msg = await context.bot.send_photo(
                chat_id=c_id,
                photo=p["sprite"],
                caption="❓ *CHI È QUESTO POKÉMON?*\n\nCatturalo subito con /catch! Più è raro, più monete vale.",
                parse_mode=ParseMode.MARKDOWN
            )
            db.add_bot_message(c_id, msg.message_id) # Salviamo per reset
            context.job_queue.run_once(expire_spawn, 60, chat_id=c_id, data=msg.message_id)

async def handle_dot_commands(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.effective_message.text
    if not text or not text.startswith('.'): return
    
    parts = text[1:].split()
    if not parts: return
    cmd_name = parts[0].lower()
    args = parts[1:]
    
    handlers = {
        "start": start, "help": help_command, "wallet": wallet, "pay": pay,
        "fav": fav, "restart": restart_bot, "gift": gift, "quiz": quiz,
        "catch": catch, "shop": shop, "gym": gym, "top": leaderboard,
        "daily": daily, "pokemon": pokemon_info, "pokedex": pokedex,
        "raid": raid_info, "joinraid": joinraid, 
        "cancelraid": cancelraid, "stopraid": cancelraid, "spawnraid": spawn_raid_manual,
        "spawn": spawn_pokemon, "setspawn": set_spawn, "setraid": set_raid,
        "reset": reset_group
    }
    
    if cmd_name in handlers:
        context.args = args
        await handlers[cmd_name](update, context)

async def catch(update: Update, context: ContextTypes.DEFAULT_TYPE):
    group = db.get_group(update.effective_chat.id)
    target = group[4]
    
    if not target:
        msg = await update.message.reply_text("⚠️ Non c'è nessun Pokémon da catturare in questo momento!")
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return

    if not context.args:
        msg = await update.message.reply_text("Specifica il nome del Pokémon! Es: `/catch pikachu`", parse_mode=ParseMode.MARKDOWN)
        db.add_bot_message(update.effective_chat.id, msg.message_id)
        return
        
    u_i = " ".join(context.args).lower()
    if is_name_match(u_i, target):
        if context.chat_data.get("spawn_type") == "coins":
            reward = context.chat_data.get("spawn_reward", 15)
            if db.get_user_team(update.effective_user.id):
                reward = int(reward * 1.1)
            db.update_coins(update.effective_user.id, reward)
            streak = db.increment_catch_streak(update.effective_user.id)
            if streak % 5 == 0:
                db.update_coins(update.effective_user.id, 25)
                reward_text = f"{reward} monete + bonus streak 25"
            else:
                reward_text = f"{reward} monete"
            msg = await update.message.reply_text(f"💰 {update.effective_user.first_name} ha indovinato e guadagnato {reward_text}! Serie catture: {streak}.")
            db.add_bot_message(update.effective_chat.id, msg.message_id)
            context.chat_data["spawn_type"] = None
            context.chat_data["spawn_reward"] = None
        else:
            db.add_pokemon(update.effective_user.id, group[3], group[4])
            p_info = db.get_pokemon_from_cache(group[3])
            reward = get_catch_reward(p_info)
            if db.get_user_team(update.effective_user.id):
                reward = int(reward * 1.1)
            streak = db.increment_catch_streak(update.effective_user.id)
            if streak % 5 == 0:
                reward += 25
                streak_text = " + bonus serie"
            else:
                streak_text = ""
            db.update_coins(update.effective_user.id, reward)
            msg = await update.message.reply_text(
                f"🎉 {update.effective_user.first_name} ha catturato {api.format_pokemon_name(group[4])}!\n"
                f"🪙 Ricompensa: {reward}{streak_text} | Serie: {streak}"
            )
            db.add_bot_message(update.effective_chat.id, msg.message_id)
        db.update_group_spawn(update.effective_chat.id, None, None, group[2])

async def raid_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await cancelraid(update, context)

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    if context.error:
        logger.error(
            "Errore durante la gestione update",
            exc_info=(type(context.error), context.error, context.error.__traceback__)
        )
    if isinstance(update, Update) and update.effective_message:
        try:
            msg = await update.effective_message.reply_text("⚠️ Si è verificato un errore. Riprova tra poco.")
            if update.effective_chat:
                db.add_bot_message(update.effective_chat.id, msg.message_id)
        except Exception:
            logger.exception("Impossibile inviare messaggio di errore all'utente")

if __name__ == '__main__':
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN non configurato. Crea un file .env con BOT_TOKEN=...")
    api.load_all_pokemon()
    if not api.all_pokemon_list:
        logger.warning("Lista Pokemon non caricata: alcune funzioni online potrebbero non funzionare.")
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("wallet", wallet))
    app.add_handler(CommandHandler("daily", daily))
    app.add_handler(CommandHandler("pay", pay))
    app.add_handler(CommandHandler("fav", fav))
    app.add_handler(CommandHandler("restart", restart_bot))
    app.add_handler(CommandHandler("gift", gift))
    app.add_handler(CommandHandler("quiz", quiz))
    app.add_handler(CommandHandler("catch", catch))
    app.add_handler(CommandHandler("shop", shop))
    app.add_handler(CommandHandler("gym", gym))
    app.add_handler(CommandHandler("createteam", createteam))
    app.add_handler(CommandHandler("jointeam", jointeam))
    app.add_handler(CommandHandler("leaveteam", leaveteam))
    app.add_handler(CommandHandler("renameteam", renameteam))
    app.add_handler(CommandHandler("team", team))
    app.add_handler(CommandHandler("kick", kick))
    app.add_handler(CommandHandler("top", leaderboard))
    app.add_handler(CommandHandler("pokemon", pokemon_info))
    app.add_handler(CommandHandler("pokedex", pokedex))
    app.add_handler(CommandHandler("raid", raid_info))
    app.add_handler(CommandHandler("joinraid", joinraid))
    app.add_handler(CommandHandler("cancelraid", cancelraid))
    app.add_handler(CommandHandler("stopraid", cancelraid))
    app.add_handler(CommandHandler("spawn", spawn_pokemon))
    app.add_handler(CommandHandler("spawnraid", spawn_raid_manual))
    app.add_handler(CommandHandler("setspawn", set_spawn))
    app.add_handler(CommandHandler("setraid", set_raid))
    app.add_handler(CommandHandler("setraidspawn", set_raid_spawn_cooldown))
    app.add_handler(CommandHandler("reset", reset_group))
    app.add_handler(InlineQueryHandler(inline_query))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_counter))
    app.add_handler(CallbackQueryHandler(quiz_callback, pattern="^quiz:"))
    app.add_handler(CallbackQueryHandler(leaderboard_callback, pattern="^top_"))
    app.add_handler(CallbackQueryHandler(pokedex_callback, pattern="^pk:"))
    app.add_handler(CallbackQueryHandler(buy_callback, pattern="^buy:"))
    app.add_handler(CallbackQueryHandler(pay_callback, pattern="^pay_"))
    app.add_handler(CallbackQueryHandler(gift_callback, pattern="^gift_"))
    app.add_handler(CallbackQueryHandler(gym_callback, pattern="^gym_"))
    app.add_handler(CallbackQueryHandler(raid_cancel_callback, pattern="^raid_cancel$"))
    app.add_error_handler(error_handler)
    app.run_polling()
