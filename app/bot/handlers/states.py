from aiogram.fsm.state import State, StatesGroup


class UserForm(StatesGroup):
    """Состояния для команды create_billing"""
    waiting_folder_id = State()
    waiting_authorized_key = State()
    waiting_webhook_portal = State()  # webhook от портала битрикса с правами crm,task,tasks,event
    waiting_project_item_id = State()  # id смарт процесса проекты
    waiting_billing_item_id = State()  # id смарт процесса биллинги

    # поля в задаче
    waiting_check_nave_update_task = State()  # поле биллинги в задаче уже созданы? (Системное) (да/нет)
    
    # поля в биллинге
    waiting_billing_id_even = State()  # поле превязки биллинга к событию календаря (Привязка к эдементам CRM -> события)
    waiting_billing_trydosatraty = State()  # поле билиинг Трудозатраты (час) (дробное число)
    waiting_billing_trydosatraty_k_oplate = State()  # поле билиинг Трудозатраты к оплате (час) (дробное число)
    waiting_billing_date_close = State()  # поле дата закрытия биллинга (Дата/Время)
    waiting_billing_title = State()  # наименование биллинга


class DemoForm(StatesGroup):
    """Состояния для команды /demo"""
    waiting_demo_folder_id = State()
    waiting_demo_authorized_key = State()
