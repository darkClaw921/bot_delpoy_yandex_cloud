from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, Message
from pathlib import Path
from loguru import logger
import json
import asyncio
from aiohttp import ClientOSError

from app.config import get_settings
from app.bot.handlers.states import DemoForm

router = Router(name="demo")


@router.message(Command("demo"))
async def cmd_demo(message: Message, state: FSMContext) -> None:
    """Команда для создания демо функции"""
    settings = get_settings()
    admins = settings.admins
    user_id = message.from_user.id
    
    if user_id not in admins:
        await message.answer("У вас нет доступа к этому боту, пожалуйста обратитесь к разработчику")
        return
    
    # Очищаем состояние от предыдущих данных
    await state.clear()
    
    # Инициализируем списки сообщений для удаления
    await state.update_data(bot_message_ids=[], user_message_ids=[])
    
    # Сохраняем ID сообщения пользователя
    await state.update_data(user_message_ids=[message.message_id])
    
    msg = await message.answer(
        "Создание демо функции 'demo' в Yandex Cloud.\n\n"
        "Пришлите ID папки в Yandex Cloud:\nПример: b1gn34v1dfaa1rmetcog"
    )
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.set_state(DemoForm.waiting_demo_folder_id)


@router.message(DemoForm.waiting_demo_folder_id)
async def waiting_demo_folder_id(message: Message, state: FSMContext) -> None:
    """Обработка folder_id для демо функции"""
    folder_id = message.text.strip()
    await state.update_data(demo_folder_id=folder_id)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    msg = await message.answer(
        "Пришлите файл authorized_key.json в формате JSON"
    )
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.set_state(DemoForm.waiting_demo_authorized_key)


@router.message(DemoForm.waiting_demo_authorized_key, F.document)
async def waiting_demo_authorized_key_file(message: Message, state: FSMContext) -> None:
    """Обработка файла authorized_key для демо функции"""
    if not message.document:
        await message.answer("Пожалуйста, отправьте файл в формате JSON")
        return
    
    file_info = await message.bot.get_file(message.document.file_id)
    file_path = Path(f"temp/demo_{message.document.file_id}.json")
    file_path.parent.mkdir(exist_ok=True)
    
    await message.bot.download_file(file_info.file_path, str(file_path))
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            json.load(f)
        
        # Сохраняем ID сообщения пользователя с файлом
        data = await state.get_data()
        user_message_ids = data.get('user_message_ids', [])
        user_message_ids.append(message.message_id)
        await state.update_data(user_message_ids=user_message_ids)
        
        folder_id = data.get('demo_folder_id')
        
        # Отправляем файл пользователю
        file_msg = None
        try:
            key_file = FSInputFile(file_path)
            file_msg = await message.answer_document(key_file, caption="Ваш файл authorized_key.json")
            # Сохраняем ID сообщения с файлом
            data = await state.get_data()
            bot_message_ids = data.get('bot_message_ids', [])
            bot_message_ids.append(file_msg.message_id)
            await state.update_data(bot_message_ids=bot_message_ids)
        except Exception as e:
            logger.error(f"Ошибка отправки файла: {e}")
        
        # Создаем демо функцию
        progress_msg = await message.answer("Создаю демо функцию 'demo' в Yandex Cloud...")
        # Сохраняем ID сообщения о прогрессе
        data = await state.get_data()
        bot_message_ids = data.get('bot_message_ids', [])
        bot_message_ids.append(progress_msg.message_id)
        await state.update_data(bot_message_ids=bot_message_ids)
        
        try:
            from app.services.yandex_cloud import YandexCloudService
            
            yc_service = YandexCloudService()
            result = await yc_service.create_demo_function(folder_id, str(file_path))
            
            function_url = result.get('function_url', '')
            function_id = result.get('function_id', '')
            
            status_message = (
                f"✅ Демо функция успешно создана!\n\n"
                f"Название: demo\n"
                f"ID функции: {function_id}\n"
                f"Статус: {result.get('status', 'N/A')}\n\n"
                f"🔗 Ссылка на функцию:\n{function_url}\n\n"
                f"Функция публичная и доступна по ссылке выше."
            )
            
            # Отправка сообщения с retry логикой для обработки SSL ошибок
            max_retries = 3
            retry_delay = 1
            final_msg = None
            
            for attempt in range(max_retries):
                try:
                    final_msg = await message.answer(status_message)
                    break
                except (ClientOSError, Exception) as e:
                    if attempt < max_retries - 1:
                        logger.warning(f"Ошибка отправки сообщения (попытка {attempt + 1}/{max_retries}): {e}. Повтор через {retry_delay} сек...")
                        await asyncio.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        logger.error(f"Не удалось отправить сообщение после {max_retries} попыток: {e}")
                        # Пытаемся отправить упрощенное сообщение
                        try:
                            final_msg = await message.answer(
                                f"✅ Демо функция создана!\nID: {function_id}\nСсылка: {function_url}"
                            )
                        except Exception as send_error:
                            logger.error(f"Не удалось отправить даже упрощенное сообщение: {send_error}")
            
            # Удаляем все сообщения бота кроме последнего
            data = await state.get_data()
            bot_message_ids = data.get('bot_message_ids', [])
            
            for msg_id in bot_message_ids:
                try:
                    await message.bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
                except Exception as e:
                    logger.warning(f"Не удалось удалить сообщение бота {msg_id}: {e}")
            
            # Удаляем все сообщения пользователя
            user_message_ids = data.get('user_message_ids', [])
            for msg_id in user_message_ids:
                try:
                    await message.bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
                except Exception as e:
                    logger.warning(f"Не удалось удалить сообщение пользователя {msg_id}: {e}")
            
            await state.clear()
            
        except Exception as e:
            logger.error(f"Ошибка создания демо функции: {e}")
            
            # Отправка сообщения об ошибке с retry логикой
            error_message = (
                f"❌ Ошибка при создании демо функции:\n{str(e)}\n\n"
                "Проверьте правильность folder_id и authorized_key.json"
            )
            
            max_retries = 3
            retry_delay = 1
            
            for attempt in range(max_retries):
                try:
                    await message.answer(error_message)
                    break
                except (ClientOSError, Exception) as send_error:
                    if attempt < max_retries - 1:
                        logger.warning(f"Ошибка отправки сообщения об ошибке (попытка {attempt + 1}/{max_retries}): {send_error}. Повтор через {retry_delay} сек...")
                        await asyncio.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        logger.error(f"Не удалось отправить сообщение об ошибке после {max_retries} попыток: {send_error}")
            
            await state.clear()
            
    except json.JSONDecodeError:
        await message.answer("Ошибка: файл не является валидным JSON. Попробуйте снова.")
        file_path.unlink(missing_ok=True)
    except Exception as e:
        logger.error(f"Ошибка обработки файла: {e}")
        await message.answer("Ошибка при обработке файла. Попробуйте снова.")
        file_path.unlink(missing_ok=True)


@router.message(DemoForm.waiting_demo_authorized_key)
async def waiting_demo_authorized_key_text(message: Message, state: FSMContext) -> None:
    """Обработка текстового ввода authorized_key для демо функции"""
    text = message.text.strip()
    
    try:
        json.loads(text)
        file_path = Path(f"temp/demo_{message.from_user.id}_authorized_key.json")
        file_path.parent.mkdir(exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(text)
        
        # Сохраняем ID сообщения пользователя
        data = await state.get_data()
        user_message_ids = data.get('user_message_ids', [])
        user_message_ids.append(message.message_id)
        await state.update_data(user_message_ids=user_message_ids)
        
        folder_id = data.get('demo_folder_id')
        
        # Отправляем файл пользователю
        file_msg = None
        try:
            # key_file = FSInputFile(file_path)
            # file_msg = await message.answer_document(key_file, caption="Ваш файл authorized_key.json")
            # Сохраняем ID сообщения с файлом
            data = await state.get_data()
            bot_message_ids = data.get('bot_message_ids', [])
            bot_message_ids.append(file_msg.message_id)
            await state.update_data(bot_message_ids=bot_message_ids)
        except Exception as e:
            logger.error(f"Ошибка отправки файла: {e}")
        
        # Создаем демо функцию
        progress_msg = await message.answer("Создаю демо функцию 'demo' в Yandex Cloud...")
        # Сохраняем ID сообщения о прогрессе
        data = await state.get_data()
        bot_message_ids = data.get('bot_message_ids', [])
        bot_message_ids.append(progress_msg.message_id)
        await state.update_data(bot_message_ids=bot_message_ids)
        
        try:
            from app.services.yandex_cloud import YandexCloudService
            
            yc_service = YandexCloudService()
            result = await yc_service.create_demo_function(folder_id, str(file_path))
            
            function_url = result.get('function_url', '')
            function_id = result.get('function_id', '')
            
            status_message = (
                f"✅ Демо функция успешно создана!\n\n"
                f"Название: demo\n"
                f"ID функции: {function_id}\n"
                f"Статус: {result.get('status', 'N/A')}\n\n"
                f"🔗 Ссылка на функцию:\n{function_url}\n\n"
                f"Функция публичная и доступна по ссылке выше."
            )

            # Отправка сообщения с retry логикой для обработки SSL ошибок
            max_retries = 3
            retry_delay = 1
            final_msg = None
            
            for attempt in range(max_retries):
                try:
                    final_msg = await message.answer(status_message)
                    break
                except (ClientOSError, Exception) as e:
                    if attempt < max_retries - 1:
                        logger.warning(f"Ошибка отправки сообщения (попытка {attempt + 1}/{max_retries}): {e}. Повтор через {retry_delay} сек...")
                        await asyncio.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        logger.error(f"Не удалось отправить сообщение после {max_retries} попыток: {e}")
                        # Пытаемся отправить упрощенное сообщение
                        try:
                            final_msg = await message.answer(
                                f"✅ Демо функция создана!\nID: {function_id}\nСсылка: {function_url}"
                            )
                        except Exception as send_error:
                            logger.error(f"Не удалось отправить даже упрощенное сообщение: {send_error}")
            
            # Удаляем все сообщения бота кроме последнего
            data = await state.get_data()
            bot_message_ids = data.get('bot_message_ids', [])
            
            for msg_id in bot_message_ids:
                try:
                    await message.bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
                except Exception as e:
                    logger.warning(f"Не удалось удалить сообщение бота {msg_id}: {e}")
            
            # Удаляем все сообщения пользователя
            user_message_ids = data.get('user_message_ids', [])
            for msg_id in user_message_ids:
                try:
                    await message.bot.delete_message(chat_id=message.chat.id, message_id=msg_id)
                except Exception as e:
                    logger.warning(f"Не удалось удалить сообщение пользователя {msg_id}: {e}")
            
            await state.clear()
            
        except Exception as e:
            logger.error(f"Ошибка создания демо функции: {e}")
            
            # Отправка сообщения об ошибке с retry логикой
            error_message = (
                f"❌ Ошибка при создании демо функции:\n{str(e)}\n\n"
                "Проверьте правильность folder_id и authorized_key.json"
            )
            
            max_retries = 3
            retry_delay = 1
            
            for attempt in range(max_retries):
                try:
                    await message.answer(error_message)
                    break
                except (ClientOSError, Exception) as send_error:
                    if attempt < max_retries - 1:
                        logger.warning(f"Ошибка отправки сообщения об ошибке (попытка {attempt + 1}/{max_retries}): {send_error}. Повтор через {retry_delay} сек...")
                        await asyncio.sleep(retry_delay)
                        retry_delay *= 2
                    else:
                        logger.error(f"Не удалось отправить сообщение об ошибке после {max_retries} попыток: {send_error}")
            
            await state.clear()
            
    except json.JSONDecodeError:
        await message.answer("Ошибка: текст не является валидным JSON. Отправьте файл или валидный JSON.")
