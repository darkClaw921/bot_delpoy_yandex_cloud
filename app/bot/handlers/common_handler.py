from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

router = Router(name="common")


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    """Обработчик команды /start"""
    help_text = (
        "👋 Добро пожаловать в бот для развертывания функций в Yandex Cloud!\n\n"
        "📋 <b>Доступные команды:</b>\n\n"
        "• /help - Показать справку по командам\n"
        "• /create_billing - Создать функцию для автоматического создания биллингов в Bitrix24\n"
        "• /demo - Создать демо функцию с выводом 'hello world'\n\n"
        "Для начала работы используйте одну из команд выше."
    )
    await message.answer(help_text)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Обработчик команды /help"""
    help_text = (
        "📚 <b>Справка по командам бота</b>\n\n"
        "<b>Основные команды:</b>\n"
        "• /start - Начать работу с ботом\n"
        "• /help - Показать эту справку\n\n"
        "<b>Команды для создания функций:</b>\n"
        "• /create_billing - Создать функцию для автоматического создания биллингов в Bitrix24\n"
        "  Эта функция развертывается из GitHub репозитория и автоматически создает биллинги\n"
        "  на основе задач в Bitrix24.\n\n"
        "• /demo - Создать простую демо функцию 'demo' с выводом 'hello world'\n"
        "  Используется для тестирования развертывания функций в Yandex Cloud.\n\n"
        "<b>Требования:</b>\n"
        "• ID папки в Yandex Cloud\n"
        "• Файл authorized_key.json с ключом сервисного аккаунта\n"
        "• Для /create_billing также потребуются данные из Bitrix24 (webhook, ID полей и процессов)\n\n"
        "Для получения подробной информации используйте команду /create_billing или /demo."
    )
    await message.answer(help_text)
