import os
import json
from pathlib import Path
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = int((os.getenv("ADMIN_CHAT_ID", "0").strip() or "0"))
OWNER_ID = int((os.getenv("OWNER_ID", "0").strip() or "0"))

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is empty")
if not ADMIN_CHAT_ID:
    raise RuntimeError("ADMIN_CHAT_ID is empty/0")
if not OWNER_ID:
    raise RuntimeError("OWNER_ID is empty/0")

STATE_FILE = Path("bridge_state.json")


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def get_programmer_id() -> Optional[int]:
    state = load_state()
    pid = state.get("programmer_id")
    return int(pid) if pid else None


def set_programmer_id(pid: Optional[int]) -> None:
    state = load_state()
    state["programmer_id"] = pid
    save_state(state)


def is_owner(user_id: int) -> bool:
    return user_id == OWNER_ID


bot = Bot(
    BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()


async def safe_copy(src_msg: Message, target_chat_id: int) -> None:
    """
    Copies any message (text/media/etc). If copy fails, uses forward.
    """
    try:
        await src_msg.copy_to(chat_id=target_chat_id)
    except Exception:
        await bot.forward_message(
            chat_id=target_chat_id,
            from_chat_id=src_msg.chat.id,
            message_id=src_msg.message_id
        )


# ---------------- OWNER: назначение программиста пересылкой ----------------

@dp.message(F.chat.type == "private", F.from_user.id == OWNER_ID, F.text == "/who")
async def owner_who(msg: Message):
    pid = get_programmer_id()
    if not pid:
        await msg.answer(
            "Программист сейчас <b>не назначен</b>.\n\n"
            "Назначение (вариант B):\n"
            "➡️ просто <b>перешли мне</b> (боту) любое сообщение от программиста."
        )
        return
    await msg.answer(f"Текущий программист: <code>{pid}</code>")


@dp.message(F.chat.type == "private", F.from_user.id == OWNER_ID, F.text == "/unsetprog")
async def owner_unset(msg: Message):
    set_programmer_id(None)
    await msg.answer("✅ Программист снят. Назначить нового можно пересылкой его сообщения.")


@dp.message(F.chat.type == "private", F.from_user.id == OWNER_ID)
async def owner_forward_assign(msg: Message):
    """
    Вариант B: владелец пересылает боту сообщение от программиста -> бот назначает.
    Важно: если у пользователя включена защита пересылок, forward_from может быть пустым.
    """
    if not msg.forward_from:
        await msg.answer(
            "Ты владелец ✅\n\n"
            "Команды:\n"
            "• <code>/who</code> — кто назначен\n"
            "• <code>/unsetprog</code> — снять программиста\n\n"
            "Назначение (вариант B):\n"
            "➡️ <b>перешли мне</b> любое сообщение от нужного программиста — назначу автоматически.\n\n"
            "⚠️ Если пересылка защищена (forward_from пустой) — скажи, добавлю назначение через одноразовый код."
        )
        return

    pid = msg.forward_from.id
    set_programmer_id(pid)
    await msg.answer(f"✅ Назначил программиста. ID: <code>{pid}</code>")


# ---------------- PROGRAMMER -> ADMIN CHAT (анонимно) ----------------

@dp.message(F.chat.type == "private")
async def from_programmer(msg: Message):
    # владелец в личке не должен дублироваться в админ-чат
    if msg.from_user and is_owner(msg.from_user.id):
        return

    pid = get_programmer_id()
    if not pid:
        await msg.answer("Доступ пока не активирован. Владелец должен назначить программиста.")
        return

    if msg.from_user and msg.from_user.id != pid:
        await msg.answer("Ты сейчас не назначен программистом. Доступ закрыт.")
        return

    # ✅ В админ-чат уходит только "чистое" сообщение без любых подписей
    await safe_copy(msg, ADMIN_CHAT_ID)

    # ✅ НИКАКИХ "Отправлено" программисту (как ты просил)
    # (ничего не отвечаем)


# ---------------- ADMIN CHAT -> PROGRAMMER (от ЛЮБОГО участника, всё дублируем) ----------------

@dp.message(F.chat.id == ADMIN_CHAT_ID)
async def from_admin_chat(msg: Message):
    pid = get_programmer_id()
    if not pid:
        return

    # ❗️Важно: не пересылать обратно сообщения, которые отправил сам бот в админ-чат,
    # иначе будет "эхо" (бот скопировал -> бот же поймал -> отправил программисту).
    if msg.from_user and msg.from_user.is_bot:
        return

    # ✅ Любой участник админ-чата (не только из списка) — его сообщения уходят программисту
    await safe_copy(msg, pid)


# ---------------- START ----------------

@dp.message(F.text == "/start")
async def start(msg: Message):
    if msg.from_user and is_owner(msg.from_user.id):
        await msg.answer(
            "Ты владелец ✅\n\n"
            "Назначение программиста (вариант B):\n"
            "➡️ перешли мне любое сообщение от программиста — назначу автоматически.\n\n"
            "Команды:\n"
            "• <code>/who</code>\n"
            "• <code>/unsetprog</code>"
        )
        return

    await msg.answer("Привет 👋 Пиши сюда — я передам сообщение в админский чат.")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
