from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Any

from git import Repo
from loguru import logger


class GitHubService:
    """Сервис для работы с GitHub репозиториями"""
    
    async def clone_repository(
        self, 
        repo_url: str, 
        target_dir: Path,
        branch: str = "master"
    ) -> Path:
        """Клонирование репозитория из GitHub"""
        if target_dir.exists():
            logger.info(f"Директория {target_dir} уже существует, удаляем...")
            shutil.rmtree(target_dir)
        
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        
        # Клонирование репозитория в отдельном потоке
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: Repo.clone_from(repo_url, str(target_dir), branch=branch)
            )
            
            logger.info(f"Репозиторий успешно клонирован в {target_dir}")
            return target_dir
        except Exception as e:
            logger.error(f"Ошибка при клонировании репозитория {repo_url}: {e}")
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            raise RuntimeError(f"Не удалось клонировать репозиторий: {e}") from e
    
    async def update_terraform_config(
        self,
        repo_path: Path,
        config_data: dict[str, Any]
    ) -> None:
        """Обновление terraform конфигурации с данными пользователя"""
        # Ищем файлы terraform конфигурации
        terraform_files = list(repo_path.glob("*.tf"))
        terraform_files.extend(repo_path.glob("**/*.tf"))
        
        if not terraform_files:
            logger.warning("Terraform файлы не найдены в репозитории")
            return
        
        # Обновляем переменные в terraform файлах
        folder_id = config_data.get('folder_id')
        authorized_key_path = config_data.get('authorized_key_path')
        
        # Читаем authorized key для получения данных
        import json
        with open(authorized_key_path, 'r', encoding='utf-8') as f:
            key_data = json.load(f)
        
        service_account_id = key_data.get('service_account_id')
        key_id = key_data.get('id')
        private_key = key_data.get('private_key')
        
        # Обновляем каждый terraform файл
        for tf_file in terraform_files:
            content = tf_file.read_text(encoding='utf-8')
            
            # Заменяем переменные если они есть в файле
            # Это зависит от структуры terraform файлов в репозитории
            # Предполагаем стандартную структуру с переменными
            if 'var.folder_id' in content or 'folder_id' in content:
                content = content.replace('var.folder_id', f'"{folder_id}"')
                content = content.replace('"${var.folder_id}"', f'"{folder_id}"')
            
            if 'service_account_id' in content:
                content = content.replace('var.service_account_id', f'"{service_account_id}"')
                content = content.replace('"${var.service_account_id}"', f'"{service_account_id}"')
            
            tf_file.write_text(content, encoding='utf-8')
            logger.info(f"Обновлен terraform файл: {tf_file}")
