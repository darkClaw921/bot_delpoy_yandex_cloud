from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from pathlib import Path
from loguru import logger
import json
import asyncio
import re
from aiohttp import ClientOSError

from app.config import get_settings
from app.bot.handlers.states import UserForm

router = Router(name="create_billing")

# Стандартные ID полей
STANDARD_FIELD_IDS = {
    'billing_trydosatraty': 'UF_CRM_17_DURATION',
    'billing_trydosatraty_k_oplate': 'UF_CRM_17_DURATIONBILLABLE',
    'billing_id_event': 'UF_CRM_17_EVENT_ID',
    'billing_date_close': 'UF_CRM_17_DATE',
    'billing_title': 'TITLE'
}


async def deploy_function(message_or_callback: Message | CallbackQuery, state: FSMContext) -> None:
    """Общая функция для развертывания функции в Yandex Cloud"""
    # Получаем объект сообщения (может быть Message или CallbackQuery.message)
    if isinstance(message_or_callback, CallbackQuery):
        message = message_or_callback.message
    else:
        message = message_or_callback
    
    data = await state.get_data()
    
    progress_msg = await message.answer(
        "Сбор данных завершен. Начинаю развертывание функции в Yandex Cloud из репозитория GitHub..."
    )
    
    # Сохраняем ID сообщения о прогрессе
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(progress_msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    try:
        from app.services.yandex_cloud import YandexCloudService
        
        yc_service = YandexCloudService()
        folder_id = data.get('folder_id')
        authorized_key_path = data.get('authorized_key_path')
        
        result = await yc_service.create_function_from_repo(
            folder_id=folder_id,
            authorized_key_path=authorized_key_path,
            config_data=data
        )
        
        function_url = result.get('function_url', '')
        function_id = result.get('function_id', '')
        
        status_message = (
            f"✅ Функция успешно создана!\n\n"
            f"Название: create-billing\n"
            f"ID функции: {function_id}\n"
            f"Статус: {result.get('status', 'N/A')}\n\n"
            f"🔗 Ссылка на функцию:\n{function_url}\n\n"
            f"Функция публичная и доступна по ссылке выше."
        )

        info_message = f"""Теперь перейдите в битрикс24 и добавьте в настройки исходящего webhook (Разработчикам -> Другое -> Исходящий вебхук):
<b>URL:</b>
{function_url}
<b>Права:</b>
Обновление задачи (ONTASKUPDATE), Изменение события календаря (ONCALENDARENTRYUPDATE), Добавление события календаря (ONCALENDARENTRYADD)
"""
        # Отправка сообщения с retry логикой для обработки SSL ошибок
        max_retries = 3
        retry_delay = 1
        final_msg = None
        
        for attempt in range(max_retries):
            try:
                final_msg = await message.answer(status_message)
                final_msg_info = await message.answer(info_message, parse_mode='HTML')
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
                            f"✅ Функция создана!\nID: {function_id}\nСсылка: {function_url}"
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
        logger.error(f"Ошибка развертывания функции: {e}")
        
        # Отправка сообщения об ошибке с retry логикой
        error_message = (
            f"❌ Ошибка при развертывании функции:\n{str(e)}\n\n"
            "Попробуйте начать заново с команды /create_billing"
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


def format_field_name(text: str, remove_underscores: bool = False) -> str:
    """Форматирование имени поля для Bitrix24
    
    Args:
        text: Исходное имя поля (например, 'UF_CRM_17_EVENT_ID' или 'TITLE')
        remove_underscores: Если True, преобразует в camelCase с учетом специфики Bitrix24
    
    Returns:
        Отформатированное имя поля
    
    Примеры:
        - TITLE -> title
        - UF_AUTO_972568149274 -> ufAuto972568149274
        - UF_CRM_17_DURATION -> ufCrm17_duration
        - UF_CRM_17_DURATIONBILLABLE -> ufCrm17_durationbillable
        - UF_CRM_17_EVENT_ID -> ufCrm17EventId
        - UF_CRM_17_DATE -> ufCrm17Date
    """
    if not remove_underscores:
        # Приводим к верхнему регистру с подчеркиваниями
        return text.upper()
    
    text_upper = text.upper()
    
    # TITLE -> title
    if text_upper == 'TITLE':
        return 'title'
    
    # Обработка UF_ полей
    if not text_upper.startswith('UF_'):
        return text.lower()
    
    # UF_AUTO_... -> ufAuto...
    if text_upper.startswith('UF_AUTO_'):
        suffix = text_upper[8:].lower()  # Все после UF_AUTO_
        return f'ufAuto{suffix}'
    
    # UF_CRM_YY_... -> ufCrmYY...
    match_crm = re.match(r'^UF_CRM_(\d+)_(.+)$', text_upper)
    if match_crm:
        number = match_crm.group(1)  # Номер (например, 17)
        suffix = match_crm.group(2)  # Остаток после номера
        
        # UF_CRM_YY_DURATION -> ufCrmYY_duration
        if suffix == 'DURATION':
            return f'ufCrm{number}_duration'
        
        # UF_CRM_YY_DURATIONBILLABLE -> ufCrmYY_durationbillable
        if suffix == 'DURATIONBILLABLE':
            return f'ufCrm{number}_durationbillable'
        
        # UF_CRM_YY_EVENT_ID -> ufCrmYYEventId (camelCase)
        # UF_CRM_YY_DATE -> ufCrmYYDate (camelCase)
        # Преобразуем остальные поля в camelCase
        parts = suffix.split('_')
        camel_suffix = ''
        for part in parts:
            if part:
                camel_suffix += part.capitalize()
        
        return f'ufCrm{number}{camel_suffix}'
    
    # Для других UF_ полей: UF_XXX -> ufXxx (только первая буква после 'uf' заглавная)
    if text_upper.startswith('UF_'):
        suffix = text_upper[3:].lower().replace('_', '')
        if suffix:
            return f'uf{suffix[0].upper()}{suffix[1:]}'
        return 'uf'
    
    return text.lower()


@router.message(Command("create_billing"))
async def cmd_create_billing(message: Message, state: FSMContext) -> None:
    """Команда для создания функции создания биллинга"""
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

    msg1 = await message.answer((
        'Этот бот позволяет развернуть в Yandex Cloud новую функцию по созданию биллинга или обновить существующую.\n'
        'Для начала:\n'
        '   - создайте в облаке компании новую папку с именем заказчика сохраните ee шв\n'
        '   - в папке создайте сервисный аккаунт с ролью function.admin\n'
        '   - в сервисном аккаунте создайте авторизованный ключ (authorized_key) с шифрованием RSA_2048 и скачайте его в формате json\n'
        '\n'
        '   - на портале заказчика в битрикс24 создайте webhook с правами crm,task,tasks,event и сохраните его\n'
        '   - Также с портала вам понадобиться следующая информация: (если какихто полей нет то создайте их с необходимым типом)\n'
        '       - id смарт процессов Биллинги и Проекты \n'
        '       - id поля "Биллинги в задаче уже созданы? (Системное)" с типом (Да/Нет) в задаче \n'
        '       - id поля "Трудозатраты (час)" (Дробное число) в Биллинге\n'
        '       - id поля "Трудозатраты к оплате (час)" (Дробное число) в Биллинге\n'
        '       - id поля "Превязки биллинга к событию календаря" (Привязка к эдементам CRM -> события) в Биллинге\n'
        '       - id поля "Дата закрытия" (Дата/Время)\n'
    ))
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg1.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)

    # Сохранение кода партнера
    await state.set_state(UserForm.waiting_folder_id)
    
    msg2 = await message.answer(
        f"Пришлите id папки в Yandex Cloud\nПример: b1gn34v1dfaa1rmetcog",
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg2.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)


@router.message(UserForm.waiting_folder_id)
async def waiting_folder_id(message: Message, state: FSMContext) -> None:
    folder_id = message.text.strip() 
    await state.update_data(folder_id=folder_id)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)

    msg = await message.answer(
        f'Пришлите authorized_key файл в формате json'
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)

    await state.set_state(UserForm.waiting_authorized_key)


@router.message(UserForm.waiting_authorized_key, F.document)
async def waiting_authorized_key_file(message: Message, state: FSMContext) -> None:
    """Обработка файла authorized_key в формате JSON"""
    if not message.document:
        await message.answer("Пожалуйста, отправьте файл в формате JSON")
        return
    
    file_info = await message.bot.get_file(message.document.file_id)
    file_path = Path(f"temp/{message.document.file_id}.json")
    file_path.parent.mkdir(exist_ok=True)
    
    await message.bot.download_file(file_info.file_path, str(file_path))
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            json.load(f)
        
        await state.update_data(authorized_key_path=str(file_path))
        
        # Сохраняем ID сообщения пользователя
        data = await state.get_data()
        user_message_ids = data.get('user_message_ids', [])
        user_message_ids.append(message.message_id)
        await state.update_data(user_message_ids=user_message_ids)
        
        msg = await message.answer(
            'Пришлите Webhook из битрикс24\nПример: https://portal.bitrix24.ru/rest/1/askjdhlaksd'
        )
        
        # Сохраняем ID сообщения бота
        data = await state.get_data()
        bot_message_ids = data.get('bot_message_ids', [])
        bot_message_ids.append(msg.message_id)
        await state.update_data(bot_message_ids=bot_message_ids)
        
        await state.set_state(UserForm.waiting_webhook_portal)
    except json.JSONDecodeError:
        await message.answer("Ошибка: файл не является валидным JSON. Попробуйте снова.")
        file_path.unlink(missing_ok=True)
    except Exception as e:
        logger.error(f"Ошибка обработки файла: {e}")
        await message.answer("Ошибка при обработке файла. Попробуйте снова.")
        file_path.unlink(missing_ok=True)


@router.message(UserForm.waiting_authorized_key)
async def waiting_authorized_key(message: Message, state: FSMContext) -> None:
    """Обработка текстового ввода authorized_key (JSON как текст)"""
    text = message.text.strip() 
    
    try:
        json.loads(text)
        file_path = Path(f"temp/{message.from_user.id}_authorized_key.json")
        file_path.parent.mkdir(exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(text)
        
        await state.update_data(authorized_key_path=str(file_path))
        
        # Сохраняем ID сообщения пользователя
        data = await state.get_data()
        user_message_ids = data.get('user_message_ids', [])
        user_message_ids.append(message.message_id)
        await state.update_data(user_message_ids=user_message_ids)
        
        msg = await message.answer(
                'Пришлите Webhook из битрикс24 с правами crm,task,tasks,calendar\nПример: https://portal.bitrix24.ru/rest/1/askjdhlaksd '
        )
        
        # Сохраняем ID сообщения бота
        data = await state.get_data()
        bot_message_ids = data.get('bot_message_ids', [])
        bot_message_ids.append(msg.message_id)
        await state.update_data(bot_message_ids=bot_message_ids)
        
        await state.set_state(UserForm.waiting_webhook_portal)
    except json.JSONDecodeError:
        await message.answer("Ошибка: текст не является валидным JSON. Отправьте файл или валидный JSON.")

@router.message(UserForm.waiting_webhook_portal)
async def waiting_webhook_portal(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)

    msg = await message.answer(
        f'Пришлите id смарт процесса проекты\nПример: 1077'
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(webhook_portal=text)

    await state.set_state(UserForm.waiting_project_item_id)

    
@router.message(UserForm.waiting_project_item_id)
async def waiting_project_item_id(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)

    msg = await message.answer(
        f'Пришлите id смарт процесса Биллинги\nПример: 1077'
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(project_item_id=text)

    await state.set_state(UserForm.waiting_billing_item_id)

@router.message(UserForm.waiting_billing_item_id)
async def waiting_billing_item_id(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)

    msg = await message.answer(
        f'Пришлите id поля "Биллинги в задаче уже созданы? (Системное)" с типом (Да/Нет) в задаче\nНапример UF_AUTO_100305192656'
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(billing_item_id=text)

    await state.set_state(UserForm.waiting_check_nave_update_task)

    
@router.message(UserForm.waiting_check_nave_update_task)
async def waiting_check_nave_update_task(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Сохраняем верхний регистр с подчеркиваниями
    check_have_update_up_task = format_field_name(text, remove_underscores=False)
    # Сохраняем нижний регистр без подчеркиваний
    check_have_update_lower_task = format_field_name(text, remove_underscores=True)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_trydosatraty']}",
            callback_data="use_standard_billing_trydosatraty"
        )]
    ])
    
    await message.answer(
        f'Пришлите id поля "Трудозатраты (час)" (Дробное число) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    await state.update_data(
        check_have_update_up_task=check_have_update_up_task,
        check_have_update_lower_task=check_have_update_lower_task
    )

    await state.set_state(UserForm.waiting_billing_trydosatraty)
    
@router.message(UserForm.waiting_billing_trydosatraty)
async def waiting_billing_trydosatraty(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Форматируем без подчеркиваний в нижнем регистре
    billing_trydosatraty_formatted = format_field_name(text, remove_underscores=True)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_trydosatraty_k_oplate']}",
            callback_data="use_standard_billing_trydosatraty_k_oplate"
        )]
    ])
    
    msg = await message.answer(
        f'Пришлите id поля "Трудозатраты к оплате (час)" (Дробное число) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_trydosatraty=billing_trydosatraty_formatted
    )

    await state.set_state(UserForm.waiting_billing_trydosatraty_k_oplate)


@router.message(UserForm.waiting_billing_trydosatraty_k_oplate)
async def waiting_billing_trydosatraty_k_oplate(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Форматируем без подчеркиваний в нижнем регистре
    billing_trydosatraty_k_oplate_formatted = format_field_name(text, remove_underscores=True)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_id_event']}",
            callback_data="use_standard_billing_id_event"
        )]
    ])
    
    msg = await message.answer(
        f'Пришлите id поля "Привязки биллинга к событию календаря" (Привязка к элементам CRM -> события) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_trydosatraty_k_oplate=billing_trydosatraty_k_oplate_formatted
    )

    await state.set_state(UserForm.waiting_billing_id_even)


@router.message(UserForm.waiting_billing_id_even)
async def waiting_billing_id_even(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Форматируем без подчеркиваний в нижнем регистре
    billing_id_event_formatted = format_field_name(text, remove_underscores=True)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_date_close']}",
            callback_data="use_standard_billing_date_close"
        )]
    ])
    
    msg = await message.answer(
        f'Пришлите id поля "Дата закрытия биллинга" (Дата/Время) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_id_event=billing_id_event_formatted
    )

    await state.set_state(UserForm.waiting_billing_date_close)


@router.message(UserForm.waiting_billing_date_close)
async def waiting_billing_date_close(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Форматируем без подчеркиваний в нижнем регистре
    billing_date_close_formatted = format_field_name(text, remove_underscores=True)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_title']}",
            callback_data="use_standard_billing_title"
        )]
    ])
    
    msg = await message.answer(
        f'Пришлите id поля "Наименование биллинга" в Биллинге\nНапример UF_CRM_100305192656 или TITLE',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_date_close=billing_date_close_formatted
    )

    await state.set_state(UserForm.waiting_billing_title)


# Обработчики callback для стандартных ID полей
@router.callback_query(F.data == "use_standard_billing_trydosatraty")
async def use_standard_billing_trydosatraty(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка использования стандартного ID для поля Трудозатраты"""
    standard_id = STANDARD_FIELD_IDS['billing_trydosatraty']
    billing_trydosatraty_formatted = format_field_name(standard_id, remove_underscores=True)
    
    await callback.answer(f"Использован стандартный ID: {standard_id}")
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(callback.message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для следующего поля
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_trydosatraty_k_oplate']}",
            callback_data="use_standard_billing_trydosatraty_k_oplate"
        )]
    ])
    
    msg = await callback.message.answer(
        f'Пришлите id поля "Трудозатраты к оплате (час)" (Дробное число) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_trydosatraty=billing_trydosatraty_formatted
    )
    
    await state.set_state(UserForm.waiting_billing_trydosatraty_k_oplate)


@router.callback_query(F.data == "use_standard_billing_trydosatraty_k_oplate")
async def use_standard_billing_trydosatraty_k_oplate(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка использования стандартного ID для поля Трудозатраты к оплате"""
    standard_id = STANDARD_FIELD_IDS['billing_trydosatraty_k_oplate']
    billing_trydosatraty_k_oplate_formatted = format_field_name(standard_id, remove_underscores=True)
    
    await callback.answer(f"Использован стандартный ID: {standard_id}")
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(callback.message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для следующего поля
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_id_event']}",
            callback_data="use_standard_billing_id_event"
        )]
    ])
    
    msg = await callback.message.answer(
        f'Пришлите id поля "Привязки биллинга к событию календаря" (Привязка к элементам CRM -> события) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_trydosatraty_k_oplate=billing_trydosatraty_k_oplate_formatted
    )
    
    await state.set_state(UserForm.waiting_billing_id_even)


@router.callback_query(F.data == "use_standard_billing_id_event")
async def use_standard_billing_id_event(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка использования стандартного ID для поля Идентификатор события"""
    standard_id = STANDARD_FIELD_IDS['billing_id_event']
    billing_id_event_formatted = format_field_name(standard_id, remove_underscores=True)
    
    await callback.answer(f"Использован стандартный ID: {standard_id}")
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(callback.message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для следующего поля
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_date_close']}",
            callback_data="use_standard_billing_date_close"
        )]
    ])
    
    msg = await callback.message.answer(
        f'Пришлите id поля "Дата закрытия биллинга" (Дата/Время) в Биллинге\nНапример UF_CRM_100305192656',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_id_event=billing_id_event_formatted
    )
    
    await state.set_state(UserForm.waiting_billing_date_close)


@router.callback_query(F.data == "use_standard_billing_date_close")
async def use_standard_billing_date_close(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка использования стандартного ID для поля Дата закрытия"""
    standard_id = STANDARD_FIELD_IDS['billing_date_close']
    billing_date_close_formatted = format_field_name(standard_id, remove_underscores=True)
    
    await callback.answer(f"Использован стандартный ID: {standard_id}")
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(callback.message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    # Создаем инлайн-кнопку для стандартного ID
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"Использовать стандартный ID: {STANDARD_FIELD_IDS['billing_title']}",
            callback_data="use_standard_billing_title"
        )]
    ])
    
    msg = await callback.message.answer(
        f'Пришлите id поля "Наименование биллинга" в Биллинге\nНапример UF_CRM_100305192656 или TITLE',
        reply_markup=keyboard
    )
    
    # Сохраняем ID сообщения бота
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.update_data(
        billing_date_close=billing_date_close_formatted
    )
    
    await state.set_state(UserForm.waiting_billing_title)


@router.callback_query(F.data == "use_standard_billing_title")
async def use_standard_billing_title(callback: CallbackQuery, state: FSMContext) -> None:
    """Обработка использования стандартного ID для поля Наименование биллинга"""
    standard_id = STANDARD_FIELD_IDS['billing_title']
    # Для TITLE просто приводим к нижнему регистру
    billing_title_formatted = standard_id.lower()
    
    await callback.answer(f"Использован стандартный ID: {standard_id}")
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(callback.message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    await state.update_data(billing_title=billing_title_formatted)
    
    # Переходим к развертыванию функции
    await deploy_function(callback, state)


@router.message(UserForm.waiting_billing_title)
async def waiting_billing_title(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    # Приводим к нижнему регистру для billing_title
    billing_title_formatted = text.lower()
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    await state.update_data(billing_title=billing_title_formatted)
    
    # Переходим к развертыванию функции
    await deploy_function(message, state)
