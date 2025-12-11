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
- **handlers.py** - Обработчики сообщений и callback-запросов. Содержит:
  - `UserForm` - FSM состояния для сбора данных о развертывании
  - `cmd_start` - Команда /start, инициализация процесса развертывания
  - `cmd_demo` - Команда /demo, создание демо функции "демо" с выводом hello world
  - Обработчики состояний для сбора данных:
    - `waiting_folder_id` - ID папки в Yandex Cloud
    - `waiting_authorized_key` - Ключ авторизации (файл или JSON текст)
    - `waiting_webhook_portal` - Webhook из Bitrix24
    - `waiting_project_item_id` - ID смарт-процесса "Проекты"
    - `waiting_billing_item_id` - ID смарт-процесса "Биллинги"
    - `waiting_check_nave_update_task` - ID поля "Биллинги в задаче уже созданы?"
    - `waiting_billing_trydosatraty` - ID поля "Трудозатраты (час)"
    - `waiting_billing_trydosatraty_k_oplate` - ID поля "Трудозатраты к оплате (час)"
    - `waiting_billing_id_even` - ID поля "Привязки биллинга к событию календаря"
    - `waiting_billing_date_close` - ID поля "Дата закрытия биллинга"
    - `waiting_billing_title` - ID поля "Наименование биллинга"
  - `waiting_billing_title` - Финальный обработчик, запускает развертывание функции
- **keyboards.py** - Клавиатуры для бота (основная, inline, документы, согласие).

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
    - `deploy_function_from_repo()` - Развертывание функции из GitHub репозитория
    - `deploy_function()` - Развертывание функции в Yandex Cloud (использует код из репозитория)
    - `create_demo_function()` - Создание демо функции "демо" через API с выводом hello world, делает функцию публичной и возвращает ссылку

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

1. Пользователь запускает бота командой `/start`
2. Бот проверяет права доступа (список админов)
3. Бот собирает данные через FSM состояния:
   - ID папки в Yandex Cloud
   - Ключ авторизации (JSON файл)
   - Webhook из Bitrix24
   - ID смарт-процессов и полей
4. После сбора всех данных запускается развертывание:
   - Клонирование репозитория GitHub (https://github.com/darkClaw921/create_billing_for_bitrix24)
   - Обновление terraform конфигурации с данными пользователя
   - Обновление кода функции с конфигурацией Bitrix24
   - Выполнение скрипта setup_apro.sh (если присутствует) для настройки terraform
   - Выполнение скрипта deploy_all.sh (если присутствует) или terraform apply для развертывания
5. Пользователь получает результат развертывания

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

