import logging
import random
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler
)

# === НАСТРОЙКИ ===
BOT_TOKEN = "8253506911:AAETCHG7m9nMmvzlIvjZeSQLjVqZydffjsU"
FINAL_PASSWORD = "ЛИРА2025"

MAFIA_GAMES = {}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

ALL_NAMES = [
    "Ролик", "Чебурек", "Солнце", "Листья", "Горы", "Вита", "Ралик", "Козёл",
    "Пицца", "Ветер", "Туман", "Звезда", "Ручей", "Огонёк", "Пепел"
]


def create_game(user_id: int, force_win: bool = False):
    random.shuffle(ALL_NAMES)
    npc_names = ALL_NAMES[:5]
    all_players = ["Ты"] + npc_names

    if force_win:
        player_role = random.choice(["Шериф", "Доктор"])
        mafia_count = 1
        has_maniac = False
    else:
        player_role = random.choice(["Шериф", "Доктор", "Мафия", "Маньяк"])
        mafia_count = random.randint(1, 2)
        has_maniac = random.random() > 0.5

    npc_roles = ["Мирный"] * 5

    for i in range(min(mafia_count, len(npc_names))):
        npc_roles[i] = "Мафия"

    if has_maniac and not force_win:
        available = [i for i in range(len(npc_roles)) if npc_roles[i] == "Мирный"]
        if available:
            npc_roles[random.choice(available)] = "Маньяк"

    role_map = {"Ты": player_role}
    for i, name in enumerate(npc_names):
        role_map[name] = npc_roles[i]

    mafia_list = [p for p, r in role_map.items() if r == "Мафия"]
    maniac = next((p for p, r in role_map.items() if r == "Маньяк"), None)

    return {
        "role": player_role,
        "role_map": role_map,
        "initial_players": all_players[:],
        "alive": all_players[:],
        "night": 1,
        "mafia_list": mafia_list,
        "maniac": maniac,
        "mafia_killed": None,
        "maniac_killed": None,
        "doctor_saved": None,
        "sheriff_checked": None,
        "force_win": force_win,
    }


async def start_mafia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    game = create_game(user_id, force_win=False)
    MAFIA_GAMES[user_id] = {"game": game, "attempts": 1}
    await send_game_intro(update, game)
    await asyncio.sleep(2)
    await run_night(update, context, user_id)


async def send_game_intro(update: Update, game):
    await update.message.reply_text("🎭 *Добро пожаловать в город тайн...*", parse_mode="Markdown")
    await asyncio.sleep(2)
    await update.message.reply_text("🕯️ *Здесь каждый вечер кто-то исчезает...*", parse_mode="Markdown")
    await asyncio.sleep(2)

    role_msgs = {
        "Шериф": "🕵️ Ты — *ШЕРИФ*. Только ты можешь раскрыть мафию.",
        "Доктор": "⚕️ Ты — *ДОКТОР*. Только ты можешь спасти жизнь.",
        "Мафия": "🕶️ Ты — *МАФИЯ*. Ты и твои союзники решаете, кто умрёт.",
        "Маньяк": "🔪 Ты — *МАНИЯК*. Ты убиваешь в одиночку — без цели, без жалости."
    }

    await update.message.reply_text(role_msgs[game["role"]], parse_mode="Markdown")
    await asyncio.sleep(3)

    players = "\n".join([f"• {p}" for p in game["initial_players"]])
    await update.message.reply_text(f"👥 *Сегодня за столом:*\n{players}", parse_mode="Markdown")
    await asyncio.sleep(3)
    await update.message.reply_text("🌌 *Город засыпает... Ночь начинается.*", parse_mode="Markdown")
    await asyncio.sleep(2)


async def run_night(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    game_data = MAFIA_GAMES.get(user_id)
    if not game_data:
        return

    game = game_data["game"]

    # Сброс действий перед новой ночью
    game["mafia_killed"] = None
    game["maniac_killed"] = None
    game["doctor_saved"] = None
    game["sheriff_checked"] = None

    if "Ты" not in game["alive"]:
        if game_data.get("attempts", 1) == 1:
            await update.message.reply_text("💀 *Ты пал... Но судьба дарит второй шанс!*", parse_mode="Markdown")
            await asyncio.sleep(2)
            new_game = create_game(user_id, force_win=True)
            MAFIA_GAMES[user_id] = {"game": new_game, "attempts": 2}
            await send_game_intro(update, new_game)
            await asyncio.sleep(2)
            await run_night(update, context, user_id)
        else:
            await end_game(update, context, user_id, "win")
        return

    alive_others = [p for p in game["alive"] if p != "Ты"]
    if not alive_others:
        await end_game(update, context, user_id, "win")
        return

    prompts = {
        "Мафия": "🕶️ *Мафия, кого убить?*",
        "Маньяк": "🔪 *Маньяк, чья очередь?*",
        "Шериф": "🕵️ *Шериф, кого проверить?*",
        "Доктор": "⚕️ *Доктор, кого спасти?*"
    }

    keyboard = [
        [InlineKeyboardButton(name, callback_data=f"mafia_choose_{name}")]
        for name in alive_others
    ]
    await update.message.reply_text(
        prompts[game["role"]],
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )


async def handle_mafia_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data

    if not data.startswith("mafia_choose_"):
        return

    target = data.split("mafia_choose_", 1)[1]
    game_data = MAFIA_GAMES.get(user_id)
    if not game_data:
        return

    game = game_data["game"]

    if target not in game["alive"]:
        await query.message.reply_text("❌ Эта цель уже мертва.", parse_mode="Markdown")
        await run_night(query, context, user_id)
        return

    role = game["role"]
    if role == "Мафия":
        game["mafia_killed"] = target
    elif role == "Маньяк":
        game["maniac_killed"] = target
    elif role == "Доктор":
        game["doctor_saved"] = target
    elif role == "Шериф":
        is_mafia = target in game["mafia_list"]
        res = "🔴 *МАФИЯ!*" if is_mafia else "🟢 *Мирный.*"
        await query.message.reply_text(f"🕵️ {target} — {res}", parse_mode="Markdown")
        await asyncio.sleep(2)

    await simulate_night(query, context, user_id)


async def simulate_night(query, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    game_data = MAFIA_GAMES.get(user_id)
    if not game_data:
        return

    game = game_data["game"]
    alive = game["alive"]

    alive_others = [p for p in alive if p != "Ты"]

    if game["role"] != "Мафия" and not game["mafia_killed"] and game["mafia_list"] and alive_others:
        game["mafia_killed"] = random.choice(alive_others)

    if game["role"] != "Маньяк" and game["maniac"] and not game["maniac_killed"] and alive_others:
        if random.random() > 0.3:
            game["maniac_killed"] = random.choice(alive_others)

    if game["role"] != "Доктор":
        game["doctor_saved"] = random.choice(alive)

    victims = set()
    if game["mafia_killed"]:
        victims.add(game["mafia_killed"])
    if game["maniac_killed"]:
        victims.add(game["maniac_killed"])

    saved = game["doctor_saved"]
    actual_victims = [v for v in victims if v != saved]

    for victim in actual_victims:
        if victim in alive:
            alive.remove(victim)

    await query.message.reply_text("🌤️ *Утро...*", parse_mode="Markdown")
    await asyncio.sleep(2)

    if actual_victims:
        victims_str = ", ".join(actual_victims)
        await query.message.reply_text(f"💀 Погибли: **{victims_str}**", parse_mode="Markdown")
    else:
        await query.message.reply_text("🕊️ Никто не умер этой ночью.", parse_mode="Markdown")

    await asyncio.sleep(2)

    if "Ты" not in game["alive"]:
        await run_night(query, context, user_id)
        return

    result = check_result(game)
    if result:
        await end_game(query, context, user_id, result)
    else:
        game["night"] += 1
        await query.message.reply_text(f"🌌 *НОЧЬ {game['night']}...*", parse_mode="Markdown")
        await asyncio.sleep(2)
        await run_night(query, context, user_id)


def check_result(game):
    alive = game["alive"]
    role_map = game["role_map"]

    civilians = [p for p in alive if role_map[p] not in ("Мафия", "Маньяк")]
    enemies = [p for p in alive if role_map[p] in ("Мафия", "Маньяк")]

    if not civilians:
        return "lose"
    if not enemies:
        return "win"
    if game["night"] >= 3:
        return "win"
    return None


async def end_game(update_or_query, context: ContextTypes.DEFAULT_TYPE, user_id: int, outcome: str):
    game_data = MAFIA_GAMES.get(user_id)
    if not game_data:
        return

    game = game_data["game"]
    attempts = game_data["attempts"]

    if hasattr(update_or_query, 'message'):
        message = update_or_query.message
    else:
        message = update_or_query

    if outcome == "win":
        if attempts == 1:
            msg = "🏆 *Ты победил с первой попытки!*\nТвоя интуиция — легенда!"
        else:
            msg = "🕊️ *На этот раз ты победил!*\nСудьба была на твоей стороне ❤️"
    else:
        msg = "🌑 *Мафия победила...*\nНо ты уже получил свой шанс — и победил!"

    await message.reply_text(msg, parse_mode="Markdown")
    await asyncio.sleep(2)

    roles = []
    for p in game["initial_players"]:
        r = game["role_map"][p]
        dead = " 💀" if p not in game["alive"] else ""
        roles.append(f"• {p}{dead} — *{r}*")
    await message.reply_text("📜 *Роли:*\n" + "\n".join(roles), parse_mode="Markdown")

    await asyncio.sleep(2)
    await message.reply_text(
        f"🔑 *Пароль:*\n`{FINAL_PASSWORD}`",
        parse_mode="Markdown"
    )

    MAFIA_GAMES.pop(user_id, None)


def main():
    application = Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start_mafia))
    application.add_handler(CallbackQueryHandler(handle_mafia_choice, pattern=r"^mafia_choose_"))
    logger.info("✅ Бот запущен! Напиши /mafia")
    application.run_polling()


if __name__ == "__main__":
    main()