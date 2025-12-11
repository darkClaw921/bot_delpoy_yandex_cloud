# Bot Deploy Yandex Cloud

Telegram-бот для развертывания функций в Yandex Cloud из репозиториев GitHub

# Установка

1. Склонируйте репозиторий

```bash
git clone https://github.com/darkClaw921/bot-delpoy-yandex-cloud.git
cd bot-delpoy-yandex-cloud
```

2. .env.example -> .env
```bash
cp .env.example .env
```

3. Запустите бот
```bash
uv run deploy_bot_main.py
```
или через сервис управления systemd
```bash
bash <(curl -sSL https://raw.githubusercontent.com/darkClaw921/services-create-curl/master/service.sh) <(echo)
```


## Как добавить новую команду для создания функции

Для добавления новой команды необходимо выполнить следующие шаги:

### 1. Создать класс состояний FSM

Откройте файл `app/bot/handlers/states.py` и добавьте новый класс состояний:

```python
class NewFunctionForm(StatesGroup):
    """Состояния для команды /new_function"""
    waiting_folder_id = State()
    waiting_authorized_key = State()
    waiting_custom_field_1 = State()  # Пример: дополнительные поля
    waiting_custom_field_2 = State()  # Пример: дополнительные поля
```

### 2. Создать файл обработчика

Создайте новый файл `app/bot/handlers/new_function_handler.py` со следующей структурой:

```python
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from pathlib import Path
from loguru import logger
import json
import asyncio
from aiohttp import ClientOSError

from app.config import get_settings
from app.bot.handlers.states import NewFunctionForm

router = Router(name="new_function")


@router.message(Command("new_function"))
async def cmd_new_function(message: Message, state: FSMContext) -> None:
    """Команда для создания новой функции"""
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
        "Создание новой функции в Yandex Cloud.\n\n"
        "Пришлите ID папки в Yandex Cloud:\nПример: b1gn34v1dfaa1rmetcog"
    )
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.set_state(NewFunctionForm.waiting_folder_id)


@router.message(NewFunctionForm.waiting_folder_id)
async def waiting_folder_id(message: Message, state: FSMContext) -> None:
    """Обработка folder_id"""
    folder_id = message.text.strip()
    await state.update_data(folder_id=folder_id)
    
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
    
    await state.set_state(NewFunctionForm.waiting_authorized_key)


@router.message(NewFunctionForm.waiting_authorized_key, F.document)
async def waiting_authorized_key_file(message: Message, state: FSMContext) -> None:
    """Обработка файла authorized_key"""
    if not message.document:
        await message.answer("Пожалуйста, отправьте файл в формате JSON")
        return
    
    file_info = await message.bot.get_file(message.document.file_id)
    file_path = Path(f"temp/new_function_{message.document.file_id}.json")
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
        
        # Здесь можно добавить дополнительные шаги для сбора данных
        # Например:
        # msg = await message.answer("Пришлите дополнительное поле")
        # await state.set_state(NewFunctionForm.waiting_custom_field_1)
        
        # Или сразу перейти к созданию функции
        await create_new_function(message, state, file_path)
        
    except json.JSONDecodeError:
        await message.answer("Ошибка: файл не является валидным JSON. Попробуйте снова.")
        file_path.unlink(missing_ok=True)
    except Exception as e:
        logger.error(f"Ошибка обработки файла: {e}")
        await message.answer("Ошибка при обработке файла. Попробуйте снова.")
        file_path.unlink(missing_ok=True)


@router.message(NewFunctionForm.waiting_authorized_key)
async def waiting_authorized_key_text(message: Message, state: FSMContext) -> None:
    """Обработка текстового ввода authorized_key"""
    text = message.text.strip()
    
    try:
        json.loads(text)
        file_path = Path(f"temp/new_function_{message.from_user.id}_authorized_key.json")
        file_path.parent.mkdir(exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(text)
        
        await state.update_data(authorized_key_path=str(file_path))
        
        # Сохраняем ID сообщения пользователя
        data = await state.get_data()
        user_message_ids = data.get('user_message_ids', [])
        user_message_ids.append(message.message_id)
        await state.update_data(user_message_ids=user_message_ids)
        
        await create_new_function(message, state, file_path)
        
    except json.JSONDecodeError:
        await message.answer("Ошибка: текст не является валидным JSON. Отправьте файл или валидный JSON.")


async def create_new_function(message: Message, state: FSMContext, authorized_key_path: Path) -> None:
    """Создание новой функции"""
    data = await state.get_data()
    
    progress_msg = await message.answer(
        "Сбор данных завершен. Начинаю создание функции в Yandex Cloud..."
    )
    
    # Сохраняем ID сообщения о прогрессе
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(progress_msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    try:
        from app.services.yandex_cloud import YandexCloudService
        
        yc_service = YandexCloudService()
        folder_id = data.get('folder_id')
        
        # Вызовите нужный метод YandexCloudService для создания функции
        # Например:
        # result = await yc_service.create_demo_function(folder_id, str(authorized_key_path))
        # или
        # result = await yc_service.create_function_from_repo(
        #     folder_id=folder_id,
        #     authorized_key_path=str(authorized_key_path),
        #     config_data=data
        # )
        
        function_url = result.get('function_url', '')
        function_id = result.get('function_id', '')
        
        status_message = (
            f"✅ Функция успешно создана!\n\n"
            f"Название: new-function\n"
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
        logger.error(f"Ошибка создания функции: {e}")
        
        # Отправка сообщения об ошибке с retry логикой
        error_message = (
            f"❌ Ошибка при создании функции:\n{str(e)}\n\n"
            "Попробуйте начать заново с команды /new_function"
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
```

### 3. Зарегистрировать роутер

Откройте файл `app/bot/handlers/__init__.py` и добавьте импорт и регистрацию нового роутера:

```python
from aiogram import Router

from app.bot.handlers.create_billing_handler import router as create_billing_router
from app.bot.handlers.demo_handler import router as demo_router
from app.bot.handlers.new_function_handler import router as new_function_router

# Создаем главный роутер и включаем все подроутеры
router = Router(name="main_router")
router.include_router(create_billing_router)
router.include_router(demo_router)
router.include_router(new_function_router)
```

### 4. Добавить обработчики дополнительных состояний (опционально)

Если ваша команда требует сбора дополнительных данных, добавьте обработчики для каждого состояния:

```python
@router.message(NewFunctionForm.waiting_custom_field_1)
async def waiting_custom_field_1(message: Message, state: FSMContext) -> None:
    """Обработка дополнительного поля 1"""
    text = message.text.strip()
    await state.update_data(custom_field_1=text)
    
    # Сохраняем ID сообщения пользователя
    data = await state.get_data()
    user_message_ids = data.get('user_message_ids', [])
    user_message_ids.append(message.message_id)
    await state.update_data(user_message_ids=user_message_ids)
    
    msg = await message.answer("Пришлите дополнительное поле 2")
    
    # Сохраняем ID сообщения бота
    data = await state.get_data()
    bot_message_ids = data.get('bot_message_ids', [])
    bot_message_ids.append(msg.message_id)
    await state.update_data(bot_message_ids=bot_message_ids)
    
    await state.set_state(NewFunctionForm.waiting_custom_field_2)
```

### 5. Реализовать метод создания функции в YandexCloudService (если нужно)

Если для новой команды требуется новый способ создания функции, добавьте метод в `app/services/yandex_cloud.py`:

```python
async def create_new_function(self, folder_id: str, authorized_key_path: str, **kwargs) -> dict:
    """Создание новой функции через API"""
    # Реализация создания функции
    # ...
    return {
        'function_id': function_id,
        'function_url': function_url,
        'status': 'ACTIVE'
    }
```

## Важные моменты

1. **Проверка прав доступа**: Всегда проверяйте, что пользователь находится в списке админов перед выполнением команды.

2. **Управление состоянием**: Используйте `state.clear()` для очистки состояния и `state.update_data()` для сохранения данных между шагами.

3. **Управление сообщениями**: Сохраняйте ID всех сообщений бота и пользователя для последующего удаления.

4. **Обработка ошибок**: Всегда используйте try-except блоки и retry логику для отправки сообщений.

5. **Валидация данных**: Проверяйте корректность введенных данных (например, валидность JSON файлов).

6. **Retry логика**: Используйте retry логику с экспоненциальной задержкой для обработки временных SSL ошибок при отправке сообщений.

7. **Логирование**: Используйте `logger` для записи важных событий и ошибок.

## Примеры существующих команд

- `/create_billing` - создание функции для автоматического создания биллингов в Bitrix24
- `/demo` - создание простой демо функции с выводом "hello world"

## Структура проекта

```
app/
├── bot/
│   ├── handlers/
│   │   ├── __init__.py          # Регистрация всех роутеров
│   │   ├── states.py             # FSM состояния для всех команд
│   │   ├── create_billing_handler.py
│   │   ├── demo_handler.py
│   │   └── new_function_handler.py  # Ваш новый обработчик
│   └── ...
└── services/
    └── yandex_cloud.py           # Методы для работы с Yandex Cloud API
```
