import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import warnings
from pprint import pprint


warnings.filterwarnings('ignore', category=XMLParsedAsHTMLWarning)


class ArgusClient:
    def __init__(self, login, password):
        self.session = requests.Session()
        self.url = 'http://argusweb.ur.rt.ru'
        self.login = login
        self.password = password
        self.jsessionid = None
        self.view_state = None
        self.cid = None

    def login_user(self):
        headers = {
            'Host': 'argusweb.ur.rt.ru',
            'Faces-Request': 'partial/ajax',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept-Language': 'ru-RU,ru;q=0.9',
            'Accept': 'application/xml, text/xml, */*; q=0.01',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36',
            'Origin': 'http://argusweb.ur.rt.ru',
            'Referer': 'http://argusweb.ur.rt.ru/argus/',
            'Connection': 'keep-alive',
        }

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'login_form-submit',
            'javax.faces.partial.execute': 'login_form',
            'javax.faces.partial.render': 'login_form',
            'login_form-submit': 'login_form-submit',
            'login_form': 'login_form',
            'login_form-username': self.login,
            'login_form-password': self.password,
            'javax.faces.ViewState': 'stateless',
        }

        self.session.post(
            'http://argusweb.ur.rt.ru/argus/views/system/inf/login/LoginView.xhtml',
            headers=headers,
            data=data,
            verify=False,
        )

        self.session.get('http://argusweb.ur.rt.ru/argus/?tab=', verify=False)

        self.jsessionid = self.session.cookies.get('JSESSIONID')
        print('JSESSIONID:', self.jsessionid)

    def get_page_info(self):
        headers = {
            'Host': 'argusweb.ur.rt.ru',
            'Accept-Language': 'ru-RU,ru;q=0.9',
            'Upgrade-Insecure-Requests': '1',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Connection': 'keep-alive',
        }

        response = self.session.get(
            'http://argusweb.ur.rt.ru/argus/views/bpms/list/TaskListView.xhtml',
            headers=headers,
            verify=False,
        )

        soup = BeautifulSoup(response.text, 'lxml')
        self.view_state = soup.find('input', {'name': 'javax.faces.ViewState'}).get('value', '')
        self.cid = soup.find('form', {'id': 'equipment_report_params_form'}).get('action', '').split('?cid=')[1]

        print('ViewState', self.view_state)
        print('equipment_report', self.cid)


    def get_orders(self, instant_selection):

        headers = {
            'Host': 'argusweb.ur.rt.ru',
            'Faces-Request': 'partial/ajax',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept-Language': 'ru-RU,ru;q=0.9',
            'Accept': 'application/xml, text/xml, */*; q=0.01',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36',
            'Origin': 'http://argusweb.ur.rt.ru',
            'Connection': 'keep-alive',
        }

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'slcts-slct_acc-dsp_f-tree',
            'javax.faces.partial.execute': 'slcts-slct_acc-dsp_f-tree',
            'javax.faces.partial.render': 'slcts-slct_acc',
            'javax.faces.behavior.event': 'select',
            'javax.faces.partial.event': 'select',
            'slcts-slct_acc-dsp_f-tree_instantSelection': instant_selection,
            'slcts-slct_acc-dsp_f-tree-select_one_radio': 'ALL',
            'slcts-slct_acc-dsp_f-tree_selection': instant_selection,
            'slcts-slct_acc-dsp_f-tree_scrollState': '0,700',
            'javax.faces.ViewState': self.view_state,
        }

        response = self.session.post(
            'http://argusweb.ur.rt.ru/argus/views/bpms/list/TaskListView.xhtml',
            params={'cid': self.cid},
            headers=headers,
            data=data,
            verify=False,
        )

        return response.text


    def filter_orders(self, data):
        soup = BeautifulSoup(data, 'lxml')
        rows = soup.select('tr[role="row"]')
        inventory_orders = []

        for row in rows:
            try:
                bi_link = row.select_one('td:nth-of-type(3) a')
                bi_id = bi_link.text.strip().replace('\u200b', '')
                bi_href = bi_link['href']

                description = row.select_one('td:nth-of-type(5) span').get('title', '').strip()
                address = row.select_one('td:nth-of-type(6) span').get('title', '').strip()
                work_type = row.select_one('td:nth-of-type(8) span').get('title', '').strip()
                assignee = row.select_one('td.assigneeName span').get('title', '').strip()

                priority = row.select_one('td:nth-of-type(16) span').text.strip()
                last_commentary = row.select_one('td:nth-of-type(17) span').text.strip()
                created = row.select_one('td:nth-of-type(22) span').text.strip()
                area = row.select_one('td:nth-of-type(23) span').text.strip()
                interval = row.select_one('td:nth-of-type(28) span').text.strip()

                photo_report = row.select_one('td a[href*="DocumentPhotoListView"]')
                photo_link = photo_report['href'] if photo_report else ''

                order_data = {
                    "bi_id": bi_id,
                    "bi_href": f'{self.url}{bi_href}',
                    "description": description,
                    "address": address,
                    "work_type": work_type,
                    "assignee": assignee,
                    "priority": priority,
                    "last_commentary": last_commentary,
                    "created": created,
                    "area": area,
                    "interval": interval,
                    "photo_link": f'{self.url}{photo_link}',
                }

                inventory_orders.append(order_data)
            except Exception:
                pass

        return inventory_orders

    @staticmethod
    def print_orders(all_inventory_orders):
        print(f"\n📊 [Всего заявок: {len(all_inventory_orders)}]\n")

        for i, order in enumerate(all_inventory_orders, 1):
            print(f"🟢 Заявка #{i}")
            print(f"🔖 ID: {order['bi_id']}")
            # print(f"📝 Описание: {order['description']}")
            print(f"🏢 Адрес: {order['address']}")
            print(f"🏷️ Тип работ: {order['work_type']}")
            print(f"👤 Исполнитель: {order['assignee']}")
            print(f"🚦 Приоритет: {order['priority']}")
            print(f"📅 Дата создания: {order['created']}")
            print(f"⏳ Интервал: {order['interval']}")
            print(f"🗂️ Регион: {order['area']}")
            print(f"💬 Комментарий: {order['last_commentary']}")
            print(f"📎 Фото: {order['photo_link']}")
            print(f"🌐 Ссылка: {order['bi_href']}")
            print("-" * 50)


if __name__ == '__main__':
    argus_client = ArgusClient(login='sedykh-ap@ural.rt.ru', password='Vesnaleto2025')
    argus_client.login_user()
    argus_client.get_page_info()

    all_inventory_orders = []
    for selection in ["0_0_35", "0_15_3"]:
        data = argus_client.get_orders(instant_selection=selection)
        inventory_orders = argus_client.filter_orders(data=data)
        all_inventory_orders.extend(inventory_orders)

    argus_client.print_orders(all_inventory_orders)
