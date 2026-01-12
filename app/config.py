from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str
    admins: list[int]
    cloud_id: str
    create_billing_repo_url: str

@lru_cache
def get_settings() -> Settings:
    bot_token = os.getenv("BOT_TOKEN")
    if not bot_token:
        raise RuntimeError("BOT_TOKEN не найден в окружении. Добавьте значение в .env")

    admins_str = os.getenv("ADMINS", "")
    admins = [int(admin_id.strip()) for admin_id in admins_str.split(",") if admin_id.strip()] if admins_str else []
    
    cloud_id = os.getenv("CLOUD_ID", "")
    
    create_billing_repo_url = os.getenv("CREATE_BILLING_REPO_URL", "https://github.com/darkClaw921/create_billing_for_bitrix24")
   
    return Settings(
        bot_token=bot_token,
        admins=admins,
        cloud_id=cloud_id,
        create_billing_repo_url=create_billing_repo_url
    )