# Архитектура проекта bot_deploy_yandex_cloud

## Описание проекта

Telegram-бот для развертывания функций в Yandex Cloud, которые автоматически создают биллинги в Bitrix24 на основе задач.

## Структура проекта

### Корневые файлы

- **main.py** - Точка входа приложения. Инициализирует бота, диспетчер и базу данных, запускает polling.

### app/

Основной пакет приложения.

#### app/bot/

Модуль для работы с Telegram ботом.

- **__init__.py** - Создание экземпляров бота и диспетчера. Регистрация роутера и middleware.
- **keyboards.py** - Клавиатуры для бота (основная, inline, документы, согласие).
- **handlers/** - Пакет с обработчиками команд бота:
  - **__init__.py** - Главный роутер, объединяющий все обработчики команд
  - **states.py** - FSM состояния для команд:
    - `UserForm` - Состояния для команды create_billing (waiting_folder_id, waiting_authorized_key, waiting_webhook_portal, waiting_project_item_id, waiting_billing_item_id, waiting_check_nave_update_task, waiting_billing_trydosatraty, waiting_billing_trydosatraty_k_oplate, waiting_billing_id_even, waiting_billing_date_close, waiting_billing_title)
    - `DemoForm` - Состояния для команды demo (waiting_demo_folder_id, waiting_demo_authorized_key)
  - **common_handler.py** - Обработчики стандартных команд:
    - `cmd_start` - Команда /start, приветствие и список доступных команд
    - `cmd_help` - Команда /help, подробная справка по всем командам бота
  - **create_billing_handler.py** - Обработчики команды /create_billing:
    - `cmd_create_billing` - Команда /create_billing, инициализация процесса развертывания функции создания биллинга
    - `waiting_folder_id` - Обработка ID папки в Yandex Cloud
    - `waiting_authorized_key_file` - Обработка файла authorized_key в формате JSON
    - `waiting_authorized_key` - Обработка текстового ввода authorized_key (JSON как текст)
    - `waiting_webhook_portal` - Обработка Webhook из Bitrix24
    - `waiting_project_item_id` - Обработка ID смарт-процесса "Проекты"
    - `waiting_billing_item_id` - Обработка ID смарт-процесса "Биллинги"
    - `waiting_check_nave_update_task` - Обработка ID поля "Биллинги в задаче уже созданы?"
    - `waiting_billing_trydosatraty` - Обработка ID поля "Трудозатраты (час)"
    - `waiting_billing_trydosatraty_k_oplate` - Обработка ID поля "Трудозатраты к оплате (час)"
    - `waiting_billing_id_even` - Обработка ID поля "Привязки биллинга к событию календаря"
    - `waiting_billing_date_close` - Обработка ID поля "Дата закрытия биллинга"
    - `waiting_billing_title` - Финальный обработчик, запускает создание функции через API из репозитория, удаляет все сообщения кроме последнего с информацией о функции
  - **demo_handler.py** - Обработчики команды /demo:
    - `cmd_demo` - Команда /demo, создание демо функции "demo" с выводом hello world
    - `waiting_demo_folder_id` - Обработка ID папки в Yandex Cloud для демо функции
    - `waiting_demo_authorized_key_file` - Обработка файла authorized_key для демо функции
    - `waiting_demo_authorized_key_text` - Обработка текстового ввода authorized_key для демо функции

#### app/config/

Модуль конфигурации.

- **config.py** - Настройки приложения:
  - `Settings` - dataclass с настройками (bot_token, admins, cloud_id)
  - `get_settings()` - Функция для получения настроек из переменных окружения

#### app/db/

Модуль работы с базой данных.

- **database.py** - Класс Database для работы с SQLite базой данных (сохранение запросов пользователей).

#### app/middlewares/

Middleware для обработки запросов.

- **database.py** - Middleware для внедрения экземпляра Database в обработчики.

#### app/services/

Сервисы для работы с внешними системами.

- **models.py** - Модели данных (пустой файл).
- **github_service.py** - Сервис для работы с GitHub репозиториями:
  - `GitHubService` - Класс для работы с GitHub:
    - `clone_repository()` - Клонирование репозитория из GitHub
    - `update_terraform_config()` - Обновление terraform конфигурации с данными пользователя
- **yandex_cloud.py** - Сервис для работы с Yandex Cloud Functions API:
  - `YandexCloudService` - Класс для развертывания функций:
    - `_get_iam_token()` - Получение IAM токена из authorized key через JWT
    - `_create_function_package()` - Создание zip архива с кодом функции
    - `_generate_function_code()` - Генерация Python кода функции для создания биллинга
    - `_setup_terraform_config()` - Настройка terraform конфигурации с данными пользователя
    - `_run_shell_script()` - Выполнение shell скриптов (setup_apro.sh, deploy_all.sh)
    - `_run_terraform_deploy()` - Выполнение terraform развертывания
    - `deploy_function_from_repo()` - Развертывание функции из GitHub репозитория через terraform
    - `deploy_function()` - Развертывание функции в Yandex Cloud через terraform (использует код из репозитория)
    - `create_demo_function()` - Создание демо функции "demo" через API с выводом hello world, делает функцию публичной и возвращает ссылку
    - `create_function_from_repo()` - Создание функции из репозитория через API, берет файлы из папки create_billing, обновляет .env с данными пользователя, создает функцию через API, делает публичной и возвращает ссылку

#### app/utils/

Вспомогательные утилиты.

- **validators.py** - Валидаторы для проверки данных (имена, телефоны).
- **workBitrix24.py** - Работа с Bitrix24 API:
  - `BitrixNotConfiguredError` - Исключение при отсутствии конфигурации
  - `BitrixService` - Класс для работы с Bitrix24:
    - `find_partner_by_code()` - Поиск партнера по коду
    - `create_lead()` - Создание лида в Bitrix24
  - `get_bitrix_service()` - Получение экземпляра BitrixService
  - `create_lead()` - Функция-обертка для создания лида

#### app/logger.py

Настройка логирования через loguru.

## Поток работы

### Команда /create_billing

1. Пользователь запускает процесс командой `/create_billing`
2. Бот проверяет права доступа (список админов)
3. Бот собирает данные через FSM состояния:
   - ID папки в Yandex Cloud
   - Ключ авторизации (JSON файл)
   - Webhook из Bitrix24
   - ID смарт-процессов и полей
4. После сбора всех данных запускается создание функции через API:
   - Клонирование репозитория GitHub (https://github.com/darkClaw921/create_billing_for_bitrix24)
   - Поиск папки create_billing в репозитории
   - Обновление .env файла в папке create_billing с данными пользователя
   - Создание zip архива из папки create_billing
   - Создание функции через Yandex Cloud Functions API
   - Создание версии функции с кодом из zip архива
   - Установка публичного доступа к функции
5. Пользователь получает результат создания функции (ID, ссылку) и все сообщения из диалога удаляются кроме последнего с информацией о функции

### Команда /demo

1. Пользователь запускает процесс командой `/demo`
2. Бот проверяет права доступа (список админов)
3. Бот собирает данные через FSM состояния:
   - ID папки в Yandex Cloud
   - Ключ авторизации (JSON файл)
4. После сбора данных запускается создание демо функции через API:
   - Создание функции "demo" через Yandex Cloud Functions API
   - Генерация кода функции с выводом hello world
   - Создание версии функции с кодом
   - Установка публичного доступа к функции
5. Пользователь получает результат создания функции (ID, ссылку) и все сообщения из диалога удаляются кроме последнего с информацией о функции

## Развертываемая функция

Функция развертывается из репозитория GitHub (https://github.com/darkClaw921/create_billing_for_bitrix24) и выполняет следующее:
- Обрабатывает события создания задач в Bitrix24
- Проверяет, созданы ли уже биллинги для задачи
- Создает биллинг на основе данных задачи
- Обновляет задачу, отмечая что биллинги созданы

Код функции настраивается с данными пользователя (webhook, ID полей, ID смарт-процессов) перед развертыванием.

## Зависимости

- aiogram - Фреймворк для Telegram ботов
- fast-bitrix24 - Клиент для работы с Bitrix24 API
- loguru - Логирование
- aiohttp - Асинхронные HTTP запросы
- python-dotenv - Загрузка переменных окружения
- gitpython - Работа с Git репозиториями для клонирования кода из GitHub
- pyjwt - Работа с JWT токенами для получения IAM токена из authorized key
- cryptography - Работа с криптографическими ключами для подписи JWT токенов

