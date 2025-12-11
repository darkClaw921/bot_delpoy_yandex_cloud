from aiogram import Router

from app.bot.handlers.common_handler import router as common_router
from app.bot.handlers.create_billing_handler import router as create_billing_router
from app.bot.handlers.demo_handler import router as demo_router

# Создаем главный роутер и включаем все подроутеры
router = Router(name="main_router")
router.include_router(common_router)
router.include_router(create_billing_router)
router.include_router(demo_router)
