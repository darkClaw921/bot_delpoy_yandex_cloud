from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any

import aiohttp
import jwt
from cryptography.hazmat.primitives import serialization
from loguru import logger

from app.services.github_service import GitHubService


class YandexCloudService:
    """Сервис для работы с Yandex Cloud Functions API"""
    
    # Размер памяти функции в мегабайтах (автоматически выравнивается по 128MB)
    FUNCTION_MEMORY_MB = 128
    
    def __init__(self) -> None:
        self.base_url = "https://serverless-functions.api.cloud.yandex.net"
        self.iam_url = "https://iam.api.cloud.yandex.net"
    
    @staticmethod
    def _get_memory_bytes(memory_mb: int) -> str:
        """Преобразует память из мегабайт в байты с выравниванием по 128MB
        
        Args:
            memory_mb: Размер памяти в мегабайтах
        
        Returns:
            Строка с размером памяти в байтах, выровненным по 128MB вверх
        """
        # Выравниваем по 128MB вверх (например, 300MB -> 384MB, 128MB -> 128MB)
        aligned_mb = ((memory_mb + 127) // 128) * 128
        # Преобразуем в байты
        memory_bytes = aligned_mb * 1024 * 1024
        return str(memory_bytes)
    
    async def _get_iam_token(self, authorized_key_path: str) -> str:
        """Получение IAM токена из authorized key файла через JWT"""
        with open(authorized_key_path, 'r', encoding='utf-8') as f:
            key_data = json.load(f)
        
        service_account_id = key_data.get('service_account_id')
        key_id = key_data.get('id')
        private_key = key_data.get('private_key')
        
        if not all([service_account_id, key_id, private_key]):
            raise ValueError("Неверный формат authorized key файла")
        
        # Удаляем префикс из private_key если есть
        private_key_clean = private_key
        if "PLEASE DO NOT REMOVE" in private_key:
            lines = private_key.split('\n')
            private_key_clean = '\n'.join([line for line in lines if 'PLEASE DO NOT REMOVE' not in line])
        
        # Загружаем приватный ключ
        try:
            private_key_obj = serialization.load_pem_private_key(
                private_key_clean.encode('utf-8'),
                password=None
            )
        except Exception as e:
            logger.error(f"Ошибка загрузки приватного ключа: {e}")
            raise ValueError(f"Не удалось загрузить приватный ключ: {e}")
        
        # Создаем JWT токен
        now = int(time.time())
        payload = {
            'iss': service_account_id,
            'sub': service_account_id,
            'aud': 'https://iam.api.cloud.yandex.net/iam/v1/tokens',
            'iat': now,
            'exp': now + 3600
        }
        
        jwt_token = jwt.encode(
            payload,
            private_key_obj,
            algorithm='PS256',
            headers={'kid': key_id}
        )
        
        # Обмениваем JWT на IAM токен
        async with aiohttp.ClientSession() as session:
            async with session.post(
                'https://iam.api.cloud.yandex.net/iam/v1/tokens',
                json={'jwt': jwt_token}
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"Ошибка получения IAM токена: {resp.status} - {error_text}")
                    raise RuntimeError(f"Не удалось получить IAM токен: {resp.status}")
                
                result = await resp.json()
                return result.get('iamToken', '')
    
    async def _create_function_package(
        self, 
        config_data: dict[str, Any],
        output_path: Path
    ) -> Path:
        """Создание zip архива с кодом функции"""
        function_code = self._generate_function_code(config_data)
        
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.writestr('index.py', function_code)
            zipf.writestr('requirements.txt', 'requests\n')
        
        return output_path
    
    def _generate_function_code(self, config_data: dict[str, Any]) -> str:
        """Генерация кода функции для создания биллинга"""
        return f'''import json
import requests
from typing import Any, Dict


def handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Обработчик события создания задачи в Bitrix24.
    Создает биллинг на основе данных из задачи.
    """
    try:
        webhook_url = "{config_data.get('webhook_portal')}"
        project_item_id = "{config_data.get('project_item_id')}"
        billing_item_id = "{config_data.get('billing_item_id')}"
        
        # Поля задачи
        check_nave_update_task_field = "{config_data.get('check_nave_update_task_lower', '')}"
        
        # Поля биллинга
        billing_trydosatraty_field = "{config_data.get('billing_trydosatraty_lower', '')}"
        billing_trydosatraty_k_oplate_field = "{config_data.get('billing_trydosatraty_k_oplate_lower', '')}"
        billing_id_even_field = "{config_data.get('billing_id_even_lower', '')}"
        billing_date_close_field = "{config_data.get('billing_date_close_lower', '')}"
        billing_title_field = "{config_data.get('billing_title_field_id', '')}"
        
        # Получение данных из события
        task_data = event.get('data', {{}})
        task_id = task_data.get('FIELDS_AFTER', {{}}).get('ID')
        
        if not task_id:
            return {{
                'statusCode': 400,
                'body': json.dumps({{'error': 'Task ID not found'}})
            }}
        
        # Проверка, созданы ли уже биллинги
        task_info = requests.get(
            f"{{webhook_url}}/tasks.task.get",
            params={{"taskId": task_id}}
        ).json()
        
        if task_info.get('result', {{}}).get('task', {{}}).get(check_nave_update_task_field) == 'Y':
            return {{
                'statusCode': 200,
                'body': json.dumps({{'message': 'Billing already created'}})
            }}
        
        # Получение данных задачи
        task_fields = task_info.get('result', {{}}).get('task', {{}})
        
        # Создание биллинга
        billing_fields = {{
            'TITLE': task_fields.get('TITLE', 'Биллинг'),
            billing_trydosatraty_field: task_fields.get('TIME_SPENT_IN_LOGS', 0),
            billing_trydosatraty_k_oplate_field: task_fields.get('TIME_SPENT_IN_LOGS', 0),
            billing_id_even_field: task_fields.get('UF_CRM_TASK_EVENT', ''),
            billing_date_close_field: task_fields.get('CLOSED_DATE', ''),
            billing_title_field: task_fields.get('TITLE', 'Биллинг')
        }}
        
        create_result = requests.post(
            f"{{webhook_url}}/crm.item.add",
            json={{
                'entityTypeId': billing_item_id,
                'fields': billing_fields
            }}
        ).json()
        
        billing_id = create_result.get('result', {{}}).get('item', {{}}).get('id')
        
        if billing_id:
            # Обновление задачи - отмечаем что биллинги созданы
            requests.post(
                f"{{webhook_url}}/tasks.task.update",
                json={{
                    'taskId': task_id,
                    'fields': {{
                        check_nave_update_task_field: 'Y'
                    }}
                }}
            )
        
        return {{
            'statusCode': 200,
            'body': json.dumps({{
                'success': True,
                'billing_id': billing_id
            }})
        }}
        
    except Exception as e:
        return {{
            'statusCode': 500,
            'body': json.dumps({{'error': str(e)}})
        }}
'''
    
    async def _setup_terraform_config(
        self,
        repo_path: Path,
        config_data: dict[str, Any]
    ) -> None:
        """Настройка terraform конфигурации с данными пользователя"""
        # Получаем cloud_id из конфигурации
        from app.config import get_settings
        settings = get_settings()
        cloud_id = settings.cloud_id
        
        folder_id = config_data.get('folder_id')
        authorized_key_path = config_data.get('authorized_key_path')
        
        # Копируем authorized_key.json в корень репозитория
        # (скрипт ожидает его как ../../authorized_key.json относительно terraform директорий)
        import shutil
        authorized_key_dest = repo_path / "authorized_key.json"
        shutil.copy2(authorized_key_path, authorized_key_dest)
        logger.info(f"Скопирован authorized_key.json в {authorized_key_dest}")
        
        # Обновляем скрипт setup_apro.sh с cloud_id и folder_id
        setup_script = repo_path / "setup_apro.sh"
        if setup_script.exists():
            content = setup_script.read_text(encoding='utf-8')
            # Заменяем пустые переменные cloud_id и folder_id
            content = content.replace('cloud_id=', f'cloud_id={cloud_id}')
            content = content.replace('folder_id=', f'folder_id={folder_id}')
            setup_script.write_text(content, encoding='utf-8')
            logger.info(f"Обновлен setup_apro.sh с cloud_id={cloud_id} и folder_id={folder_id}")
        
        # Обновляем код функции с данными пользователя
        # Ищем файлы Python в директории create_billing
        create_billing_dir = repo_path / "create_billing"
        if not create_billing_dir.exists():
            # Пробуем найти директорию с кодом функции
            python_dirs = [d for d in repo_path.iterdir() if d.is_dir() and (d / "handler.py").exists()]
            if python_dirs:
                create_billing_dir = python_dirs[0]
            else:
                logger.warning("Директория create_billing не найдена")
                return
        
        # Создаем .env файл с данными пользователя для функции
        env_file = create_billing_dir / ".env"
        env_content = f"""WEBHOOK={config_data.get('webhook_portal', '')}
# поле созданы ли биллинги? (да/нет)
CHECK_HAVE_UPDATE_UP_TASK={config_data.get('check_have_update_up_task', '')}
CHECK_HAVE_UPDATE_LOWER_TASK={config_data.get('check_have_update_lower_task', '')}
BILLING_ITEM_ID={config_data.get('billing_item_id', '')}
PROJECT_ITEM_ID={config_data.get('project_item_id', '')}


BILLING_ID_EVENT={config_data.get('billing_id_event', '')}
#поле Трудозатраты (час)

BILLING_TRYDOSATRATY={config_data.get('billing_trydosatraty', '')}
# #поле Трудозатраты к оплате (час)

BILLING_TRYDOSATRATY_K_OPLATE={config_data.get('billing_trydosatraty_k_oplate', '')}

BILLING_DATE_CLOSE={config_data.get('billing_date_close', '')}
BILLING_TITLE={config_data.get('billing_title', '')}
"""
        env_file.write_text(env_content, encoding='utf-8')
        logger.info(f"Создан .env файл в {env_file}")
    
    async def _run_shell_script(
        self,
        script_path: Path,
        repo_path: Path,
        config_data: dict[str, Any],
        check_return_code: bool = False
    ) -> tuple[str, str, int]:
        """Выполнение shell скрипта
        
        Returns:
            tuple[str, str, int]: (stdout, stderr, return_code)
        """
        authorized_key_path = config_data.get('authorized_key_path')
        
        # Устанавливаем переменные окружения
        import os
        env = os.environ.copy()
        env['YC_SERVICE_ACCOUNT_KEY_FILE'] = str(authorized_key_path)
        env['YC_FOLDER_ID'] = config_data.get('folder_id', '')
        
        # Добавляем переменные для Bitrix24 конфигурации
        env['WEBHOOK'] = config_data.get('webhook_portal', '')
        env['PROJECT_ITEM_ID'] = config_data.get('project_item_id', '')
        env['BILLING_ITEM_ID'] = config_data.get('billing_item_id', '')
        env['CHECK_HAVE_UPDATE_UP_TASK'] = config_data.get('check_have_update_up_task', '')
        env['CHECK_HAVE_UPDATE_LOWER_TASK'] = config_data.get('check_have_update_lower_task', '')
        env['BILLING_TRYDOSATRATY'] = config_data.get('billing_trydosatraty', '')
        env['BILLING_TRYDOSATRATY_K_OPLATE'] = config_data.get('billing_trydosatraty_k_oplate', '')
        env['BILLING_ID_EVENT'] = config_data.get('billing_id_event', '')
        env['BILLING_DATE_CLOSE'] = config_data.get('billing_date_close', '')
        env['BILLING_TITLE'] = config_data.get('billing_title', '')
        
        # Делаем скрипт исполняемым
        import stat
        script_path.chmod(stat.S_IRWXU | stat.S_IRGRP | stat.S_IROTH)
        
        # Используем абсолютный путь к скрипту и репозиторию
        script_abs_path = script_path.resolve()
        repo_abs_path = repo_path.resolve()
        
        # Выполняем скрипт через bash для лучшей совместимости
        # Используем абсолютный путь к скрипту и cwd
        process = await asyncio.create_subprocess_exec(
            'bash', str(script_abs_path),
            cwd=str(repo_abs_path),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        stdout_str = stdout.decode('utf-8', errors='ignore')
        stderr_str = stderr.decode('utf-8', errors='ignore')
        
        # Если код возврата не 0, логируем ошибку
        if process.returncode != 0:
            logger.error(f"Скрипт {script_path.name} завершился с кодом {process.returncode}")
            logger.error(f"Stdout: {stdout_str}")
            logger.error(f"Stderr: {stderr_str}")
        
        return stdout_str, stderr_str, process.returncode
    
    async def _run_terraform_deploy(
        self,
        repo_path: Path,
        config_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Выполнение terraform развертывания"""
        authorized_key_path = config_data.get('authorized_key_path')
        
        # Проверяем наличие скриптов setup_apro.sh и deploy_all.sh
        setup_script = repo_path / "setup_apro.sh"
        deploy_script = repo_path / "deploy_all.sh"
        
        # Если есть скрипт setup_apro.sh, выполняем его сначала
        if setup_script.exists():
            logger.info("Найден скрипт setup_apro.sh, выполняю...")
            setup_stdout, setup_stderr, setup_returncode = await self._run_shell_script(setup_script, repo_path, config_data)
            
            # Логируем вывод скрипта
            if setup_stdout:
                logger.info(f"Вывод setup_apro.sh:\n{setup_stdout}")
            if setup_stderr:
                logger.warning(f"Stderr setup_apro.sh:\n{setup_stderr}")
            
            # Проверяем код возврата
            if setup_returncode != 0:
                error_msg = (
                    f"Скрипт setup_apro.sh завершился с кодом {setup_returncode}.\n"
                    f"Stdout: {setup_stdout}\n"
                    f"Stderr: {setup_stderr}"
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            
            # Проверяем наличие terraform директории после выполнения setup
            terraform_dir = repo_path / "terraform"
            if not terraform_dir.exists():
                error_msg = (
                    f"Директория terraform не создана после выполнения setup_apro.sh.\n"
                    f"Убедитесь, что:\n"
                    f"1. В репозитории есть файлы handler.py\n"
                    f"2. Переменные cloud_id и folder_id заполнены в скрипте\n"
                    f"3. Скрипт выполнился без ошибок\n"
                    f"Stdout: {setup_stdout}\n"
                    f"Stderr: {setup_stderr}"
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            
            # Проверяем наличие terraform конфигураций
            terraform_configs = list(terraform_dir.glob("*/main.tf"))
            if not terraform_configs:
                error_msg = (
                    f"Terraform конфигурации не найдены после выполнения setup_apro.sh.\n"
                    f"Проверьте наличие handler.py файлов в репозитории.\n"
                    f"Найденные handler.py: {list(repo_path.rglob('handler.py'))}\n"
                    f"Stdout: {setup_stdout}\n"
                    f"Stderr: {setup_stderr}"
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            
            logger.info(f"setup_apro.sh выполнен успешно. Создано {len(terraform_configs)} terraform конфигураций")
        
        # Если есть скрипт deploy_all.sh, используем его
        if deploy_script.exists():
            logger.info("Найден скрипт deploy_all.sh, выполняю...")
            deploy_stdout, deploy_stderr, deploy_returncode = await self._run_shell_script(deploy_script, repo_path, config_data)
            
            # Проверяем код возврата
            if deploy_returncode != 0:
                error_msg = (
                    f"Скрипт deploy_all.sh завершился с кодом {deploy_returncode}.\n"
                    f"Stdout: {deploy_stdout}\n"
                    f"Stderr: {deploy_stderr}"
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            
            # Логируем вывод скрипта
            if deploy_stdout:
                logger.info(f"Вывод deploy_all.sh: {deploy_stdout[:1000]}")  # Первые 1000 символов
            if deploy_stderr:
                logger.warning(f"Stderr deploy_all.sh: {deploy_stderr[:1000]}")
            
            # Проверяем наличие ошибок в выводе
            if deploy_stderr and ("error" in deploy_stderr.lower() or "Error" in deploy_stderr):
                error_msg = f"Ошибка при выполнении deploy_all.sh: {deploy_stderr}"
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            
            logger.info("deploy_all.sh выполнен успешно")
            
            # Пытаемся извлечь ID функции из вывода terraform
            function_id = None
            if deploy_stdout:
                # Ищем паттерны типа "yandex_function.create-billing.id = ..."
                import re
                match = re.search(r'yandex_function\.([\w-]+)\.id\s*=\s*"([^"]+)"', deploy_stdout)
                if match:
                    function_id = match.group(2)
                    logger.info(f"Найден ID функции: {function_id}")
            
            return {
                'function_id': function_id or f'function-{config_data.get("folder_id")}',
                'status': 'ACTIVE',
                'terraform_output': deploy_stdout[:1000] if deploy_stdout else ''
            }
        
        # Иначе работаем напрямую с terraform
        env = os.environ.copy()
        env['YC_SERVICE_ACCOUNT_KEY_FILE'] = str(authorized_key_path)
        env['YC_FOLDER_ID'] = config_data.get('folder_id')
        
        # Выполняем terraform init
        logger.info("Выполняю terraform init...")
        init_process = await asyncio.create_subprocess_exec(
            'terraform', 'init',
            cwd=str(repo_path),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        init_stdout, init_stderr = await init_process.communicate()
        
        if init_process.returncode != 0:
            error_msg = init_stderr.decode('utf-8', errors='ignore')
            logger.error(f"Ошибка terraform init: {error_msg}")
            raise RuntimeError(f"Ошибка инициализации terraform: {error_msg}")
        
        logger.info("terraform init выполнен успешно")
        
        # Выполняем terraform apply
        logger.info("Выполняю terraform apply...")
        apply_process = await asyncio.create_subprocess_exec(
            'terraform', 'apply', '-auto-approve',
            cwd=str(repo_path),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        apply_stdout, apply_stderr = await apply_process.communicate()
        
        if apply_process.returncode != 0:
            error_msg = apply_stderr.decode('utf-8', errors='ignore')
            logger.error(f"Ошибка terraform apply: {error_msg}")
            raise RuntimeError(f"Ошибка развертывания terraform: {error_msg}")
        
        logger.info("terraform apply выполнен успешно")
        
        # Парсим вывод для получения информации о развертывании
        output = apply_stdout.decode('utf-8', errors='ignore')
        
        return {
            'function_id': f'function-{config_data.get("folder_id")}',
            'status': 'ACTIVE',
            'terraform_output': output
        }
    
    async def deploy_function_from_repo(
        self,
        config_data: dict[str, Any],
        repo_url: str | None = None
    ) -> dict[str, Any]:
        """Развертывание функции из GitHub репозитория"""
        folder_id = config_data.get('folder_id')
        authorized_key_path = config_data.get('authorized_key_path')
        
        if not folder_id or not authorized_key_path:
            raise ValueError("Отсутствуют необходимые данные для развертывания")
        
        # Получаем URL репозитория из переменной окружения, если не передан явно
        if repo_url is None:
            from app.config import get_settings
            settings = get_settings()
            repo_url = settings.create_billing_repo_url
        
        # Клонируем репозиторий
        repo_path = Path(f"temp/repo_{folder_id}")
        github_service = GitHubService()
        await github_service.clone_repository(repo_url, repo_path)
        
        # Настраиваем terraform конфигурацию
        await self._setup_terraform_config(repo_path, config_data)
        
        # Выполняем развертывание через terraform
        result = await self._run_terraform_deploy(repo_path, config_data)
        
        return result
    
    async def deploy_function(self, config_data: dict[str, Any]) -> dict[str, Any]:
        """Развертывание функции в Yandex Cloud из GitHub репозитория"""
        return await self.deploy_function_from_repo(config_data)
    
    async def create_demo_function(
        self,
        folder_id: str,
        authorized_key_path: str
    ) -> dict[str, Any]:
        """Создание демо функции 'демо' с выводом hello world"""
        # Получаем IAM токен
        iam_token = await self._get_iam_token(authorized_key_path)
        
        # Создаем zip архив с кодом демо функции
        demo_code = '''def handler(event, context):
    return 'hello world'
'''
        temp_dir = Path("temp")
        temp_dir.mkdir(exist_ok=True)
        zip_path = temp_dir / f"demo_function_{folder_id}.zip"
        
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.writestr('index.py', demo_code)
            zipf.writestr('requirements.txt', '')
        
        # Читаем zip файл в байты
        with open(zip_path, 'rb') as f:
            zip_content = f.read()
        
        # Создаем функцию через API
        headers = {
            'Authorization': f'Bearer {iam_token}',
            'Content-Type': 'application/json'
        }
        
        create_function_data = {
            'folderId': folder_id,
            'name': 'demo',
            'description': 'Демо функция для вывода hello world',
            'resources': {
                'memory': self._get_memory_bytes(self.FUNCTION_MEMORY_MB)
            }
        }
        
        async with aiohttp.ClientSession() as session:
            # Создаем функцию
            async with session.post(
                f'{self.base_url}/functions/v1/functions',
                headers=headers,
                json=create_function_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.error(f"Ошибка создания функции: {resp.status} - {error_text}")
                    raise RuntimeError(f"Не удалось создать функцию: {resp.status} - {error_text}")
                
                function_response = await resp.json()
                
                # Проверяем, это операция или прямой ответ
                if 'done' in function_response:
                    # Это асинхронная операция
                    function_id = function_response.get('response', {}).get('id')
                    if not function_id:
                        # Пытаемся получить из metadata
                        function_id = function_response.get('metadata', {}).get('functionId')
                    logger.info(f"Функция создается с ID: {function_id}")
                    # Ждем завершения операции
                    await asyncio.sleep(2)
                else:
                    # Прямой ответ
                    function_id = function_response.get('id')
                    logger.info(f"Функция создана с ID: {function_id}")
                
                if not function_id:
                    raise RuntimeError("Не удалось получить ID созданной функции")
            
            # Создаем версию функции с кодом
            # Кодируем zip файл в Base64
            zip_base64 = base64.b64encode(zip_content).decode('utf-8')
            
            create_version_data = {
                'functionId': function_id,
                'runtime': 'python312',
                'entrypoint': 'index.handler',
                'resources': {
                    'memory': self._get_memory_bytes(self.FUNCTION_MEMORY_MB)
                },
                'executionTimeout': '10s',
                'content': zip_base64
            }
            
            async with session.post(
                f'{self.base_url}/functions/v1/versions',
                headers=headers,
                json=create_version_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.error(f"Ошибка создания версии функции: {resp.status} - {error_text}")
                    raise RuntimeError(f"Не удалось создать версию функции: {resp.status} - {error_text}")
                
                version_response = await resp.json()
                # Проверяем, это операция или прямой ответ
                if 'done' in version_response:
                    # Это асинхронная операция
                    version_id = version_response.get('metadata', {}).get('functionVersionId')
                    logger.info(f"Версия функции создается с ID: {version_id}")
                else:
                    version_id = version_response.get('id')
                    logger.info(f"Версия функции создана с ID: {version_id}")
            
            # Делаем функцию публичной
            set_access_bindings_data = {
                'accessBindings': [
                    {
                        'roleId': 'serverless.functions.invoker',
                        'subject': {
                            'type': 'system',
                            'id': 'allUsers'
                        }
                    }
                ]
            }
            
            async with session.post(
                f'{self.base_url}/functions/v1/functions/{function_id}:setAccessBindings',
                headers=headers,
                json=set_access_bindings_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.warning(f"Ошибка установки публичного доступа: {resp.status} - {error_text}")
                else:
                    logger.info("Функция успешно сделана публичной")
        
        # Формируем ссылку на функцию
        function_url = f"https://functions.yandexcloud.net/{function_id}"
        
        # Удаляем временный файл
        zip_path.unlink(missing_ok=True)
        
        # Удаляем файл авторизации
        try:
            auth_key_path = Path(authorized_key_path)
            if auth_key_path.exists():
                auth_key_path.unlink(missing_ok=True)
                logger.info(f"Удален файл авторизации: {authorized_key_path}")
        except Exception as e:
            logger.warning(f"Не удалось удалить файл авторизации: {e}")
        
        return {
            'function_id': function_id,
            'function_url': function_url,
            'status': 'ACTIVE'
        }
    
    async def create_function_from_repo(
        self,
        folder_id: str,
        authorized_key_path: str,
        config_data: dict[str, Any],
        repo_url: str | None = None
    ) -> dict[str, Any]:
        """Создание функции из репозитория через API"""
        # Получаем IAM токен
        iam_token = await self._get_iam_token(authorized_key_path)
        
        # Получаем URL репозитория из переменной окружения, если не передан явно
        if repo_url is None:
            from app.config import get_settings
            settings = get_settings()
            repo_url = settings.create_billing_repo_url
        
        # Клонируем репозиторий
        repo_path = Path(f"temp/repo_{folder_id}")
        github_service = GitHubService()
        await github_service.clone_repository(repo_url, repo_path)
        
        # Находим папку create_billing
        create_billing_dir = repo_path / "create_billing"
        if not create_billing_dir.exists():
            raise ValueError(f"Папка create_billing не найдена в репозитории {repo_url}")
        
        # Обновляем .env файл с данными пользователя
        env_file = create_billing_dir / ".env"
        env_content = f"""WEBHOOK={config_data.get('webhook_portal', '')}
# поле созданы ли биллинги? (да/нет)
CHECK_HAVE_UPDATE_UP_TASK={config_data.get('check_have_update_up_task', '')}
CHECK_HAVE_UPDATE_LOWER_TASK={config_data.get('check_have_update_lower_task', '')}
BILLING_ITEM_ID={config_data.get('billing_item_id', '')}
PROJECT_ITEM_ID={config_data.get('project_item_id', '')}


BILLING_ID_EVENT={config_data.get('billing_id_event', '')}
#поле Трудозатраты (час)

BILLING_TRYDOSATRATY={config_data.get('billing_trydosatraty', '')}
# #поле Трудозатраты к оплате (час)

BILLING_TRYDOSATRATY_K_OPLATE={config_data.get('billing_trydosatraty_k_oplate', '')}

BILLING_DATE_CLOSE={config_data.get('billing_date_close', '')}
BILLING_TITLE={config_data.get('billing_title', '')}
"""
        env_file.write_text(env_content, encoding='utf-8')
        logger.info(f"Обновлен .env файл в {env_file}")
        
        # Создаем zip архив из папки create_billing
        temp_dir = Path("temp")
        temp_dir.mkdir(exist_ok=True)
        zip_path = temp_dir / f"function_{folder_id}.zip"
        
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            # Добавляем все файлы из create_billing, исключая служебные
            for file_path in create_billing_dir.rglob('*'):
                if file_path.is_file():
                    # Пропускаем служебные файлы
                    if any(skip in file_path.parts for skip in ['.git', '__pycache__', '.pytest_cache', '.pyc']):
                        continue
                    # Относительный путь от create_billing_dir
                    arcname = file_path.relative_to(create_billing_dir)
                    zipf.write(file_path, arcname)
        
        # Читаем zip файл в байты
        with open(zip_path, 'rb') as f:
            zip_content = f.read()
        
        # Создаем функцию через API
        headers = {
            'Authorization': f'Bearer {iam_token}',
            'Content-Type': 'application/json'
        }
        
        create_function_data = {
            'folderId': folder_id,
            'name': 'create-billing',
            'description': 'Функция для создания биллинга в Bitrix24',
            'resources': {
                'memory': self._get_memory_bytes(350) # 350 MB
            }
        }
        
        async with aiohttp.ClientSession() as session:
            # Создаем функцию
            async with session.post(
                f'{self.base_url}/functions/v1/functions',
                headers=headers,
                json=create_function_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.error(f"Ошибка создания функции: {resp.status} - {error_text}")
                    raise RuntimeError(f"Не удалось создать функцию: {resp.status} - {error_text}")
                
                function_response = await resp.json()
                
                # Проверяем, это операция или прямой ответ
                if 'done' in function_response:
                    # Это асинхронная операция
                    function_id = function_response.get('response', {}).get('id')
                    if not function_id:
                        # Пытаемся получить из metadata
                        function_id = function_response.get('metadata', {}).get('functionId')
                    logger.info(f"Функция создается с ID: {function_id}")
                    # Ждем завершения операции
                    await asyncio.sleep(2)
                else:
                    # Прямой ответ
                    function_id = function_response.get('id')
                    logger.info(f"Функция создана с ID: {function_id}")
                
                if not function_id:
                    raise RuntimeError("Не удалось получить ID созданной функции")
            
            # Создаем версию функции с кодом
            # Кодируем zip файл в Base64
            zip_base64 = base64.b64encode(zip_content).decode('utf-8')
            
            # Определяем entrypoint - ищем handler.py или main.py
            entrypoint = 'handler.main'
            if (create_billing_dir / 'handler.py').exists():
                entrypoint = 'handler.main'
            elif (create_billing_dir / 'main.py').exists():
                entrypoint = 'main.handler'
            else:
                # Ищем любой .py файл с функцией handler или main
                py_files = list(create_billing_dir.glob('*.py'))
                if py_files:
                    entrypoint = f"{py_files[0].stem}.handler"
            
            create_version_data = {
                'functionId': function_id,
                'runtime': 'python312',
                'entrypoint': entrypoint,
                'resources': {
                    'memory': self._get_memory_bytes(350) # 350 MB
                },
                'executionTimeout': '10s',
                'content': zip_base64
            }
            
            async with session.post(
                f'{self.base_url}/functions/v1/versions',
                headers=headers,
                json=create_version_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.error(f"Ошибка создания версии функции: {resp.status} - {error_text}")
                    raise RuntimeError(f"Не удалось создать версию функции: {resp.status} - {error_text}")
                
                version_response = await resp.json()
                # Проверяем, это операция или прямой ответ
                if 'done' in version_response:
                    # Это асинхронная операция
                    version_id = version_response.get('metadata', {}).get('functionVersionId')
                    logger.info(f"Версия функции создается с ID: {version_id}")
                else:
                    version_id = version_response.get('id')
                    logger.info(f"Версия функции создана с ID: {version_id}")
            
            # Делаем функцию публичной
            set_access_bindings_data = {
                'accessBindings': [
                    {
                        'roleId': 'serverless.functions.invoker',
                        'subject': {
                            'type': 'system',
                            'id': 'allUsers'
                        }
                    }
                ]
            }
            
            async with session.post(
                f'{self.base_url}/functions/v1/functions/{function_id}:setAccessBindings',
                headers=headers,
                json=set_access_bindings_data
            ) as resp:
                if resp.status not in [200, 201]:
                    error_text = await resp.text()
                    logger.warning(f"Ошибка установки публичного доступа: {resp.status} - {error_text}")
                else:
                    logger.info("Функция успешно сделана публичной")
        
        # Формируем ссылку на функцию
        function_url = f"https://functions.yandexcloud.net/{function_id}"
        
        # Удаляем временные файлы
        zip_path.unlink(missing_ok=True)
        
        # Удаляем репозиторий
        try:
            if repo_path.exists():
                shutil.rmtree(repo_path)
                logger.info(f"Удален репозиторий: {repo_path}")
        except Exception as e:
            logger.warning(f"Не удалось удалить репозиторий: {e}")
        
        # Удаляем файл авторизации
        try:
            auth_key_path = Path(authorized_key_path)
            if auth_key_path.exists():
                auth_key_path.unlink(missing_ok=True)
                logger.info(f"Удален файл авторизации: {authorized_key_path}")
        except Exception as e:
            logger.warning(f"Не удалось удалить файл авторизации: {e}")
        
        return {
            'function_id': function_id,
            'function_url': function_url,
            'status': 'ACTIVE'
        }

