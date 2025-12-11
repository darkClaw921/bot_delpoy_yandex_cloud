from __future__ import annotations

from aiogram import F, Router, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message
from pathlib import Path
from loguru import logger
import json

from app.config import get_settings




router = Router(name="user_bot")



class UserForm(StatesGroup):
    waiting_folder_id = State()
    waiting_authorized_key = State()
    # waiting_description_func = State()

    
    waiting_webhook_portal = State() # webhook от портала битрикса с правами crm,task,tasks,event
    waiting_project_item_id = State() # id смарт процесса проекты
    waiting_billing_item_id = State() # id смарт процесса биллинги

    #поля в задаче
    waiting_check_nave_update_task = State() # поле биллинги в задаче уже созданы? (Системное) (да/нет)
    
    #поля в биллинге
    waiting_billing_id_even = State() # поле превязки биллинга к событию календаря (Привязка к эдементам CRM -> события)
    waiting_billing_trydosatraty = State() # поле билиинг Трудозатраты (час) (дробное число)
    waiting_billing_trydosatraty_k_oplate = State() # поле билиинг Трудозатраты к оплате (час) (дробное число)

    waiting_billing_date_close = State() # поле дата закрытия биллинга (Дата/Время)
    waiting_billing_title = State() # наименование биллинга 
    # waiting_ = State()
    

class DemoForm(StatesGroup):
    """Состояния для команды /demo"""
    waiting_demo_folder_id = State()
    waiting_demo_authorized_key = State()

   


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    settings = get_settings()
    admins=settings.admins
    user_id = message.from_user.id
    if user_id not in admins:
        await message.answer("У вас нет доступа к этому боту, пожалйста обратитесть к разработчику")
        return


    await message.answer((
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
        # '       - id поля \n'
        # '       - \n'
    )
    )
    

    # Сохранение кода партнера
    await state.set_state(UserForm.waiting_folder_id)
    # await state.update_data(partner_code=partner_code)
    
    #TODO добавть возможность пользователю саммому саздать нужную папку через бота
    await message.answer(
        f"Пришлите id папки в Yandex Cloud\nПример: b1gn34v1dfaa1rmetcog",
    )


@router.message(UserForm.waiting_folder_id)
async def waiting_folder_id(message: Message, state: FSMContext) -> None:
    folder_id = message.text.strip() 
    await state.update_data(folder_id=folder_id)

    await message.answer(
        f'Пришлите authorized_key файл в формате json'
    )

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
        await message.answer(
            'Пришлите Webhook из битрикс24\nПример: https://portal.bitrix24.ru/rest/1/askjdhlaksd'
        )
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
        await message.answer(
                'Пришлите Webhook из битрикс24\nПример: https://portal.bitrix24.ru/rest/1/askjdhlaksd'
        )
        await state.set_state(UserForm.waiting_webhook_portal)
    except json.JSONDecodeError:
        await message.answer("Ошибка: текст не является валидным JSON. Отправьте файл или валидный JSON.")

@router.message(UserForm.waiting_webhook_portal)
async def waiting_webhook_portal(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    

    await message.answer(
        f'Пришлите id смарт процесса проекты\nПример: 1077'
    )
    
    await state.update_data(webhook_portal=text)

    await state.set_state(UserForm.waiting_project_item_id)

    
@router.message(UserForm.waiting_project_item_id)
async def waiting_project_item_id(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    

    await message.answer(
        f'Пришлите id смарт процесса Биллинги\nПример: 1077'
    )
    
    await state.update_data(project_item_id=text)

    await state.set_state(UserForm.waiting_billing_item_id)

@router.message(UserForm.waiting_billing_item_id)
async def waiting_billing_item_id(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    

    await message.answer(
        f'Пришлите id поля "Биллинги в задаче уже созданы? (Системное)" с типом (Да/Нет) в задаче\nНапример UF_AUTO_100305192656'
    )
    
    await state.update_data(billing_item_id=text)

    await state.set_state(UserForm.waiting_check_nave_update_task)

    
@router.message(UserForm.waiting_check_nave_update_task)
async def waiting_check_nave_update_task(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    lower_text = text.lower()
    spl = lower_text.split('_')
    if len(spl) >= 3:
        formatted_text = f"{spl[0]}_{spl[1][0].upper()}{spl[1][1:]}_{spl[2]}"
    else:
        formatted_text = text
    
    await message.answer(
        f'Пришлите id поля "Трудозатраты (час)" (Дробное число) в Биллинге\nНапример UF_CRM_100305192656'
    )
    
    await state.update_data(
        check_nave_update_task_up=text,
        check_nave_update_task_lower=formatted_text
        )

    await state.set_state(UserForm.waiting_billing_trydosatraty)
    
@router.message(UserForm.waiting_billing_trydosatraty)
async def waiting_billing_trydosatraty(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    lower_text = text.lower()
    spl = lower_text.split('_')
    if len(spl) >= 3:
        formatted_text = f"{spl[0]}_{spl[1][0].upper()}{spl[1][1:]}_{spl[2]}"
    else:
        formatted_text = text
    
    await message.answer(
        f'Пришлите id поля "Трудозатраты к оплате (час)" (Дробное число) в Биллинге\nНапример UF_CRM_100305192656'
    )
    
    await state.update_data(
        billing_trydosatraty_up=text,
        billing_trydosatraty_lower=formatted_text
    )

    await state.set_state(UserForm.waiting_billing_trydosatraty_k_oplate)


@router.message(UserForm.waiting_billing_trydosatraty_k_oplate)
async def waiting_billing_trydosatraty_k_oplate(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    lower_text = text.lower()
    spl = lower_text.split('_')
    if len(spl) >= 3:
        formatted_text = f"{spl[0]}_{spl[1][0].upper()}{spl[1][1:]}_{spl[2]}"
    else:
        formatted_text = text
    
    await message.answer(
        f'Пришлите id поля "Привязки биллинга к событию календаря" (Привязка к элементам CRM -> события) в Биллинге\nНапример UF_CRM_100305192656'
    )
    
    await state.update_data(
        billing_trydosatraty_k_oplate_up=text,
        billing_trydosatraty_k_oplate_lower=formatted_text
    )

    await state.set_state(UserForm.waiting_billing_id_even)


@router.message(UserForm.waiting_billing_id_even)
async def waiting_billing_id_even(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    lower_text = text.lower()
    spl = lower_text.split('_')
    if len(spl) >= 3:
        formatted_text = f"{spl[0]}_{spl[1][0].upper()}{spl[1][1:]}_{spl[2]}"
    else:
        formatted_text = text
    
    await message.answer(
        f'Пришлите id поля "Дата закрытия биллинга" (Дата/Время) в Биллинге\nНапример UF_CRM_100305192656'
    )
    
    await state.update_data(
        billing_id_even_up=text,
        billing_id_even_lower=formatted_text
    )

    await state.set_state(UserForm.waiting_billing_date_close)


@router.message(UserForm.waiting_billing_date_close)
async def waiting_billing_date_close(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    lower_text = text.lower()
    spl = lower_text.split('_')
    if len(spl) >= 3:
        formatted_text = f"{spl[0]}_{spl[1][0].upper()}{spl[1][1:]}_{spl[2]}"
    else:
        formatted_text = text
    
    await message.answer(
        f'Пришлите id поля "Наименование биллинга" в Биллинге\nНапример UF_CRM_100305192656'
    )
    
    await state.update_data(
        billing_date_close_up=text,
        billing_date_close_lower=formatted_text
    )

    await state.set_state(UserForm.waiting_billing_title)


@router.message(UserForm.waiting_billing_title)
async def waiting_billing_title(message: Message, state: FSMContext) -> None:
    text = message.text.strip() 
    
    await state.update_data(billing_title_field_id=text)
    
    data = await state.get_data()
    
    await message.answer(
        "Сбор данных завершен. Начинаю развертывание функции в Yandex Cloud из репозитория GitHub..."
    )
    
    try:
        from app.services.yandex_cloud import YandexCloudService
        
        yc_service = YandexCloudService()
        result = await yc_service.deploy_function(data)
        
        status_message = (
            f"✅ Функция успешно развернута!\n\n"
            f"ID функции: {result.get('function_id', 'N/A')}\n"
            f"Статус: {result.get('status', 'N/A')}"
        )
        
        if result.get('terraform_output'):
            status_message += f"\n\nРазвертывание выполнено через Terraform."
        
        await message.answer(status_message)
        
        await state.clear()
    except Exception as e:
        logger.error(f"Ошибка развертывания функции: {e}")
        await message.answer(
            f"❌ Ошибка при развертывании функции:\n{str(e)}\n\n"
            "Попробуйте начать заново с команды /start"
        )
        await state.clear()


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
            
            final_msg = await message.answer(status_message)
            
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
            await message.answer(
                f"❌ Ошибка при создании демо функции:\n{str(e)}\n\n"
                "Проверьте правильность folder_id и authorized_key.json"
            )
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
            
            final_msg = await message.answer(status_message)
            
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
            await message.answer(
                f"❌ Ошибка при создании демо функции:\n{str(e)}\n\n"
                "Проверьте правильность folder_id и authorized_key.json"
            )
            await state.clear()
            
    except json.JSONDecodeError:
        await message.answer("Ошибка: текст не является валидным JSON. Отправьте файл или валидный JSON.")









