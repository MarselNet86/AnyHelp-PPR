from os import getenv
from dotenv import load_dotenv
from client import ArgusClient


load_dotenv() 


if __name__ == '__main__':
    argus_client = ArgusClient(login=getenv('LOGIN'), password=getenv('PASSWORD'))
    
    argus_client.login_user() # Авторизация юзера
    received_url = argus_client.create_group_repair_problem() # Получачаем ссылку на плановую работу
    request_data = argus_client.get_page_info(received_url=received_url) # Получаем мета данные страницы
    argus_client.set_request_type() # Устанавливаем тип задачи ПР-С
    argus_client.set_building_rule_exact() # Устанавливает правило

    # q = input("Введите адрес: ").strip()
    # results = argus_client.search_user_address(q, print_results=True)
    
    # q2 = int(input("Введите номер адреса: "))
    # building_id = results[q2 - 1][
    #     'building_id'
    # ]

    argus_client.select_user_address(building_id='Building-1382651209')

    start_work, finish_work = argus_client.get_work_time()
    argus_client.set_task_date(start_work, start=True)
    argus_client.set_task_date(finish_work, finish=True)
    argus_client.set_workplace(assignment_id='13') # ППР_Универсальный_участок_Сургут
    argus_client.submit_request()


    argus_client.dump_current_page()
