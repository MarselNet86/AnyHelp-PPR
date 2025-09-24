import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
import urllib3
from urllib.parse import urlparse, parse_qs
import warnings
from pprint import pprint
from datetime import datetime, timedelta
import logging
import os
import re


warnings.filterwarnings('ignore', category=XMLParsedAsHTMLWarning)
urllib3.disable_warnings()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger("ArgusClient")


class ArgusClient:
    def __init__(self, login: str, password: str, base_url: str = 'https://argusweb.ur.rt.ru'):
        self.session = requests.Session()
        self.base_url = base_url.rstrip('/')
        self.login = login
        self.password = password
        self.jsessionid = None
        self.logger = logging.getLogger(self.__class__.__name__)


        # Базовые заголовки
        self.common_headers = {
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36',
            'Accept-Language': 'ru-RU,ru;q=0.9',
            'Connection': 'keep-alive',
        }

        # Обычные заголовки для полной загрузки HTML
        self.html_headers = {
            **self.common_headers,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Referer': f'{self.base_url}/argus/',
            # ВАЖНО: НЕ добавляем Faces-Request / X-Requested-With / Content-Type на GET
        }

        # AJAX-заголовки для JSF partial запросов
        self.ajax_headers = {
            **self.common_headers,
            'Accept': 'application/xml, text/xml, */*; q=0.01',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'X-Requested-With': 'XMLHttpRequest',
            'Faces-Request': 'partial/ajax',
            'Origin': f'{self.base_url}',
            'Referer': f'{self.base_url}/argus/',
        }


    def login_user(self):
        """
        Повторяет вашу авторизацию JSF (stateless). Держим те же заголовки и viewState=stateless.
        """
        login_url = f'{self.base_url}/argus/views/system/inf/login/LoginView.xhtml'
        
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

        resp = self.session.post(login_url, headers=self.ajax_headers, data=data, verify=False, allow_redirects=True)


        init_url = f'{self.base_url}/argus/?tab='
        r2 = self.session.get(init_url, headers=self.html_headers, verify=False)


        self.jsessionid = self.session.cookies.get('JSESSIONID')
        self.logger.info('Успешная авторизация | JSESSIONID: %s', self.jsessionid)

    
    def update_view_state(self, response):
        try:
            soup = BeautifulSoup(resp.text, "xml")
            upd = soup.find("update", attrs={"id": "javax.faces.ViewState"})
            if upd and upd.text.strip():
                self.view_state = upd.text.strip()
                self.logger.info("ViewState обновлён (partial).")
        except Exception:
            pass
    
    @staticmethod
    def get_work_time():
        now = datetime.now()
        cutoff_today = now.replace(hour=17, minute=30, second=0, microsecond=0)

        if now <= cutoff_today:
            # работа сегодня
            work_start = now + timedelta(minutes=1)
            work_end = cutoff_today
        else:
            # перенос на завтра
            tomorrow = now + timedelta(days=1)
            work_start = tomorrow.replace(hour=8, minute=30, second=0, microsecond=0)
            work_end = tomorrow.replace(hour=17, minute=30, second=0, microsecond=0)

        return work_start.strftime("%d.%m.%Y %H:%M"), work_end.strftime("%d.%m.%Y %H:%M")


    def create_group_repair_problem(self):
        url = f'{self.base_url}/argus/views/system/inf/page/MenuStatelessActionView.xhtml'

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'mmf-create_group_repair_problem',
            'javax.faces.partial.execute': 'mmf-create_group_repair_problem',
            'mmf-create_group_repair_problem': 'mmf-create_group_repair_problem',
            'sys-edit-mode': 'GLOBAL',
            'javax.faces.ViewState': 'stateless',
        }

        resp = self.session.post(url, headers=self.ajax_headers, data=data, verify=False)

        soup = BeautifulSoup(resp.text, "xml")
        redirect = soup.find("redirect")
        url = redirect.get('url')

        self.logger.info('Получена ссылка на плановую работу: %s', url)

        return url


    def get_page_info(self, received_url):
        url = f'{self.base_url}{received_url}'

        response = self.session.get(
            url,
            headers=self.html_headers,
            verify=False,
            allow_redirects=True
        )

        soup = BeautifulSoup(response.text, 'lxml')

        # ViewState
        vs_input = soup.find('input', attrs={'name': 'javax.faces.ViewState'})
        self.view_state = vs_input['value'] if vs_input and 'value' in vs_input.attrs else None

        # cid и businessInteraction из URL
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        self.cid = qs.get('cid', [None])[0]
        self.business_interaction = qs.get('businessInteraction', [None])[0]

        # fallback: cid из form[action]
        if not self.cid:
            form = soup.find('form')
            if form and form.has_attr('action') and 'cid=' in form['action']:
                self.cid = parse_qs(urlparse(form['action']).query).get('cid', [None])[0]

        self.logger.info('Parsed ViewState: %s', self.view_state)
        self.logger.info('Parsed cid: %s', self.cid)
        self.logger.info('Parsed businessInteraction: %s', self.business_interaction)

        if not self.view_state:
            self.logger.error('ViewState не найден: вероятна ViewExpired/неполная загрузка. Фрагмент: %s', response.text[:800])

        return {
            'url': url,
            'view_state': self.view_state,
            'cid': self.cid,
            'businessInteraction': self.business_interaction.split('-')[1],
        }

    def set_request_type(self, code_value: str = "ProblemCategory-1356778190"):
        if not self.view_state or not self.cid:
            raise RuntimeError('Нет ViewState или cid — вызовите get_page_info() после redirect.')

        page_path = '/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml'
        url = f'{self.base_url}{page_path}'

        params = {'cid': self.cid}
        if getattr(self, 'business_interaction', None):
            params['businessInteraction'] = self.business_interaction

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'group_interaction_info_form-tab_view-code_category_type',
            'javax.faces.partial.execute': 'group_interaction_info_form-tab_view-code_category_type',
            'javax.faces.partial.render': 'gi_header group_interaction_info_form-tab_view-group_interaction_type',
            'javax.faces.behavior.event': 'change',
            'javax.faces.partial.event': 'change',
            'group_interaction_info_form-tab_view-code_category_type_focus': '',
            'group_interaction_info_form-tab_view-code_category_type_input': code_value,  # <-- ПР-С
            'javax.faces.ViewState': self.view_state,
        }

        referer = f'{self.base_url}{page_path}?cid={self.cid}'
        if getattr(self, 'business_interaction', None):
            referer += f'&businessInteraction={self.business_interaction}'

        headers = {**self.ajax_headers, 'Referer': referer, 'Origin': self.base_url}

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info('AJAX change code_category_type -> %s', resp.status_code)
        self.update_view_state(resp)



    def set_building_rule_exact(self, rule_value: str = "BUILDING_RULE"):
        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"

        params = {"cid": self.cid}

        referer = f'{self.base_url}{page_path}?businessInteraction={self.business_interaction}' 
        headers = {**self.ajax_headers, 'Referer': referer, 'Origin': self.base_url}

        data = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": "group_interaction_rule_frame_form-selected_group_problem_rule_type",
            "javax.faces.partial.execute": "group_interaction_rule_frame_form-selected_group_problem_rule_type",
            "javax.faces.partial.render": "group_interaction_rule_frame_form-create_rule_panel group_interaction_rule_frame_form-buttonPanel",
            "javax.faces.behavior.event": "change",
            "javax.faces.partial.event": "change",
            "group_interaction_rule_frame_form-selected_group_problem_rule_type_focus": "",
            "group_interaction_rule_frame_form-selected_group_problem_rule_type_input": rule_value,
            "javax.faces.ViewState": self.view_state,
        }

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info("AJAX change building_rule (exact) -> %s", resp.status_code)
        self.update_view_state(resp)



    def search_user_address(self, address: str = 'лянтор омская 8', *, print_results: bool = True):
        """
        Автодополнение адреса (BUILDING_RULE).
        Печатает нумерованный список: [#] Building=<ID> | <полный адрес>
        Возвращает list[dict]: [{'building_id': 'Building-123', 'label': '...'}, ...]
        """
        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"
        params = {"cid": self.cid}

        # referer по BI — так стабильнее на некоторых инстансах
        referer = f'{self.base_url}{page_path}?businessInteraction={self.business_interaction}'
        headers = {**self.ajax_headers, 'Referer': referer, 'Origin': self.base_url}

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'group_interaction_rule_frame_form-building_rule_address-address_ac',
            'javax.faces.partial.execute': 'group_interaction_rule_frame_form-building_rule_address-address_ac',
            'javax.faces.partial.render': 'group_interaction_rule_frame_form-building_rule_address-address_ac',
            'group_interaction_rule_frame_form-building_rule_address-address_ac': 'group_interaction_rule_frame_form-building_rule_address-address_ac',
            'group_interaction_rule_frame_form-building_rule_address-address_ac_query': address,

            'group_interaction_rule_frame_form': 'group_interaction_rule_frame_form',
            'group_interaction_rule_frame_form-selected_group_problem_rule_type_focus': '',
            'group_interaction_rule_frame_form-selected_group_problem_rule_type_input': 'BUILDING_RULE',
            'group_interaction_rule_frame_form-building_rule_address-address_ac_input': address,

            'group_interaction_rule_frame_form-building_rule_service_type_list_input': '',
            'group_interaction_rule_frame_form-building_rule_access_type_focus': '',
            'group_interaction_rule_frame_form-building_rule_access_type_input': '',
            'group_interaction_rule_frame_form-building_rule_incidnt_type_focus': '',
            'group_interaction_rule_frame_form-building_rule_incidnt_type_input': '',
            'group_interaction_rule_frame_form-j_idt994-firm_ac_input': '',
            'group_interaction_rule_frame_form-j_idt1001_input': 'on',
            'group_interaction_rule_frame_form-j_idt1004_focus': '',
            'group_interaction_rule_frame_form-j_idt1004_input': 'ImpactDegree-4',

            'javax.faces.ViewState': self.view_state,
        }

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info("AJAX address autocomplete -> %s", resp.status_code)

        # 1) partial-response (XML)
        soup_xml = BeautifulSoup(resp.text, "xml")

        # 1a) обновим ViewState (id может быть 'javax.faces.ViewState' или 'j_id1-javax.faces.ViewState-0' и т.п.)
        self.update_view_state(resp)


        # 2) достанем HTML таблицу с подсказками из update[id=...address_ac]
        upd_addr = soup_xml.find('update', attrs={'id': 'group_interaction_rule_frame_form-building_rule_address-address_ac'})
        if not upd_addr:
            # иногда id отличается — попробуем по суффиксу
            for upd in soup_xml.find_all('update'):
                if upd.get('id', '').endswith('building_rule_address-address_ac'):
                    upd_addr = upd
                    break

        if not upd_addr:
            snippet = resp.text[:800].replace('\n', ' ')
            self.logger.error("Нет блока с address_ac. Snippet: %s", snippet)
            return []

        # 3) внутри CDATA — валидный HTML, парсим отдельно
        html = upd_addr.text
        soup_html = BeautifulSoup(html, "lxml")

        rows = soup_html.select('tr.ui-autocomplete-item')
        results = []
        for tr in rows:
            val = tr.get('data-item-value', '')    # например: "Building-1448832432"
            label = tr.get('data-item-label', '')  # полный адрес одной строкой
            if not val and not label:
                # fallback: попробуем собрать из TD
                tds = tr.find_all('td')
                label = (tds[1].get_text(strip=True) if len(tds) > 1 else '').replace('\xa0', ' ')
            if val or label:
                results.append({'building_id': val, 'label': label})

        # 4) Красивый вывод в консоль
        if print_results:
            if not results:
                print(f"\n[Адресное автодополнение] По запросу: «{address}» ничего не найдено.\n")
            else:
                width_num = len(str(len(results)))
                print(f"\n[Адресное автодополнение] Запрос: «{address}» — найдено {len(results)} вариант(ов):\n")
                for idx, item in enumerate(results, 1):
                    num = str(idx).rjust(width_num)
                    b = item['building_id'] or '-'
                    lbl = item['label'] or '-'
                    print(f"  {num}. Building={b} | {lbl}")
                print()  # пустая строка после списка

        return results

    def select_user_address(self,
                        building_id: str,
                        *,
                        source_component_id: str = 'group_interaction_rule_frame_form-j_idt1090',
                        print_result: bool = True):
        """
        Фиксирует выбранный адрес (BUILDING_RULE) на форме GroupRepairProblem.
        Принимает building_id вида 'Building-123456'.
        Обновляет self.view_state и печатает результат.
        Возвращает dict: {'ok': bool, 'building_id': str, 'message': str}
        """
        if not self.view_state or not self.cid or not getattr(self, 'business_interaction', None):
            raise RuntimeError('Нет ViewState/cid/businessInteraction — вызовите create_group_repair_problem() и get_page_info().')

        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"

        params = {"cid": self.cid}

        # Referer с BI — соответствует реальным переходам в UI
        referer = f'{self.base_url}{page_path}?businessInteraction={self.business_interaction}'
        headers = {**self.ajax_headers, 'Referer': referer, 'Origin': self.base_url}

        # Минимально достаточный набор полей для JSF-компонента:
        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': source_component_id,
            'javax.faces.partial.execute': (
                'group_interaction_rule_frame_form '
                'group_interaction_info_form-tab_view-businessInteraction '
                'group_interaction_info_form-tab_view-commentary '
                'group_interaction_info_form-tab_view-technical_comment '
                'group_interaction_info_form-tab_view-customer_comment '
                'group_interaction_info_form-tab_view-notify_datetime '
                'group_interaction_info_form-tab_view-notify_type '
                'group_interaction_info_form-tab_view-foreign_request_id '
                'group_interaction_info_form-tab_view-complex_request_number '
                'group_interaction_info_form-tab_view-grp_show_to_1lts'
            ),
            'javax.faces.partial.render': 'group_interaction_rule_frame_form',

            # клик по "подтвердить" адрес
            source_component_id: source_component_id,

            # сама форма и её контексты
            'group_interaction_rule_frame_form': 'group_interaction_rule_frame_form',
            'group_interaction_rule_frame_form-selected_group_problem_rule_type_focus': '',
            'group_interaction_rule_frame_form-selected_group_problem_rule_type_input': 'BUILDING_RULE',

            # критично: скрытый input с выбранным Building
            'group_interaction_rule_frame_form-building_rule_address-address_ac_input': '',
            'group_interaction_rule_frame_form-building_rule_address-address_ac_hinput': building_id,

            # прочие поля компонента (оставляем пустыми, как делает UI)
            'group_interaction_rule_frame_form-building_rule_service_type_list_input': '',
            'group_interaction_rule_frame_form-building_rule_access_type_focus': '',
            'group_interaction_rule_frame_form-building_rule_access_type_input': '',
            'group_interaction_rule_frame_form-building_rule_incidnt_type_focus': '',
            'group_interaction_rule_frame_form-building_rule_incidnt_type_input': '',
            'group_interaction_rule_frame_form-j_idt1074-firm_ac_input': '',
            'group_interaction_rule_frame_form-j_idt1081_input': 'on',
            'group_interaction_rule_frame_form-j_idt1084_focus': '',
            'group_interaction_rule_frame_form-j_idt1084_input': 'ImpactDegree-4',

            # обязательный JSF токен
            'javax.faces.ViewState': self.view_state,

            # вкладки info_form — допускаются пустыми (как в реальном UI)
            'group_interaction_info_form-tab_view-businessInteraction': '',
            'group_interaction_info_form-tab_view-commentary': '',
            'group_interaction_info_form-tab_view-technical_comment': '',
            'group_interaction_info_form-tab_view-customer_comment': '',
            'group_interaction_info_form-tab_view-notify_datetime_input': '',
            'group_interaction_info_form-tab_view-notify_type_focus': '',
            'group_interaction_info_form-tab_view-notify_type_input': '',
            'group_interaction_info_form-tab_view-foreign_request_id': '',
            'group_interaction_info_form-tab_view-complex_request_number': '',
        }

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info("AJAX select building -> %s", resp.status_code)

        print(source_component_id)

        ok = (resp.status_code == 200)

        # Парсим partial-response, обновляем ViewState и вытаскиваем возможные сообщения/ошибки
        soup_xml = BeautifulSoup(resp.text, 'xml')

        # ViewState: id бывает динамическим
        self.update_view_state(resp)

        # Сообщения (growl), если есть
        msg_err = soup_xml.find('update', id='global_msg_error')
        message = ''
        if msg_err and msg_err.text:
            message = msg_err.text.strip()

        if print_result:
            status = "OK" if ok else f"HTTP {resp.status_code}"
            print(f"\n[Выбор адреса] Building={building_id} → {status}. {message}\n")

        return {'ok': ok, 'building_id': building_id, 'message': message}


    def set_task_date(self, work_time, start: str = False, finish: str = False):
        """
        Устанавливает даты (start_date и finish_date) в форме task_instance_plan_form.
        Формат: 'ДД.ММ.ГГГГ ЧЧ:ММ'
        """
        if not self.view_state or not self.cid:
            raise RuntimeError("Нет ViewState или cid — вызовите get_page_info() перед установкой дат.")

        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"
        params = {"cid": self.cid}
        referer = f"{self.base_url}{page_path}?businessInteraction={self.business_interaction}"
        headers = {**self.ajax_headers, "Referer": referer, "Origin": self.base_url}


        if start: 
            # ---------- 1. Start date ----------
            data = {
                "javax.faces.partial.ajax": "true",
                "javax.faces.source": "task_instance_plan_form-start_date_input",
                "javax.faces.partial.execute": "task_instance_plan_form-start_date_input",
                "javax.faces.partial.render": "task_instance_plan_form",
                "javax.faces.behavior.event": "dateSelect",
                "javax.faces.partial.event": "dateSelect",
                "task_instance_plan_form-start_date_input_input": work_time,
                "javax.faces.ViewState": self.view_state,
            }

        if finish:
            # ---------- 2. Finish date ----------
            data = {
                "javax.faces.partial.ajax": "true",
                "javax.faces.source": "task_instance_plan_form-finish_date_input",
                "javax.faces.partial.execute": "task_instance_plan_form-finish_date_input",
                "javax.faces.partial.render": "task_instance_plan_form",
                "javax.faces.behavior.event": "dateSelect",
                "javax.faces.partial.event": "dateSelect",
                "task_instance_plan_form-finish_date_input_input": work_time,
                "javax.faces.ViewState": self.view_state,
            }

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        
        if start:
            self.logger.info("Установка start_date=%s -> %s", work_time, resp.status_code)
        if finish:
            self.logger.info("Установка end_date=%s -> %s", work_time, resp.status_code)

        # обновляем ViewState
        self.update_view_state(resp)

        return {"work_time": work_time, "status": resp.status_code}


    def set_workplace(self, assignment_id: str):
        """
        Устанавливает исполнителя (possibleAssignment) в форме task_instance_plan_form.
        :param assignment_id: строка с ID исполнителя (например: '13')
        """
        if not self.view_state or not self.cid:
            raise RuntimeError("Нет ViewState или cid — вызовите get_page_info() перед установкой assignment.")

        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"

        params = {"cid": self.cid}
        referer = f"{self.base_url}{page_path}?businessInteraction={self.business_interaction}"
        headers = {**self.ajax_headers, "Referer": referer, "Origin": self.base_url}

        data = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": "task_instance_plan_form-possibleAssignment",
            "javax.faces.partial.execute": "task_instance_plan_form-possibleAssignment",
            "javax.faces.partial.render": "task_instance_plan_form",
            "javax.faces.behavior.event": "change",
            "javax.faces.partial.event": "change",
            "task_instance_plan_form-possibleAssignment_focus": "",
            "task_instance_plan_form-possibleAssignment_input": assignment_id,
            "javax.faces.ViewState": self.view_state,
        }

        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info("Установка workplace=%s -> %s", assignment_id, resp.status_code)

        # обновляем ViewState
        self.update_view_state(resp)

        return {"assignment_id": assignment_id, "status": resp.status_code}


    def submit_request(self):
        if not self.view_state or not self.cid or not getattr(self, 'business_interaction', None):
            raise RuntimeError('Нет ViewState/cid/businessInteraction — выполните create_group_repair_problem() и get_page_info().')

        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}"
        params = {"cid": self.cid}

        # Referer с BI — как в браузере
        referer = f"{self.base_url}{page_path}?businessInteraction={self.business_interaction}"
        headers = {**self.ajax_headers, "Referer": referer, "Origin": self.base_url}

        data = {
            'javax.faces.partial.ajax': 'true',
            'javax.faces.source': 'global_editor-form-save_confirm',
            'javax.faces.partial.execute': 'group_interaction_info_form-tab_view-j_idt375 group_interaction_info_form-tab_view-j_idt436 group_interaction_info_form-tab_view-j_idt464 group_interaction_info_form-tab_view-j_idt511 group_interaction_info_form-tab_view-group_interaction_rule_table-0-j_idt666 group_interaction_info_form-tab_view-group_interaction_rule_table-0-j_idt672 group_interaction_info_form-tab_view-group_interaction_rule_table-1-j_idt666 group_interaction_info_form-tab_view-group_interaction_rule_table-1-j_idt672 group_interaction_info_form-tab_view-group_interaction_rule_table-2-j_idt666 group_interaction_info_form-tab_view-group_interaction_rule_table-2-j_idt672 group_interaction_info_form-tab_view-group_interaction_rule_table-3-j_idt666 group_interaction_info_form-tab_view-group_interaction_rule_table-3-j_idt672 group_interaction_info_form-tab_view-group_interaction_rule_table-4-j_idt666 group_interaction_info_form-tab_view-group_interaction_rule_table-4-j_idt672 global_editor-form-save_confirm',
            'javax.faces.partial.render': 'global_editor-confirm_body',
            'javax.faces.behavior.event': 'click',
            'javax.faces.partial.event': 'click',
            'group_interaction_info_form-tab_view-businessInteraction': '',
            'group_interaction_info_form-tab_view-customer_comment': '',
            'group_interaction_info_form-tab_view-commentary': '',
            'group_interaction_info_form-tab_view-technical_comment': '',
            'group_interaction_info_form-tab_view-foreign_request_id': '',
            'group_interaction_info_form-tab_view-complex_request_number': '',
            'group_interaction_info_form-tab_view-plan_duration': '',
            'group_interaction_info_form-tab_view-notify_datetime_input': '',
            'group_interaction_info_form-tab_view-notify_type_focus': '',
            'group_interaction_info_form-tab_view-notify_type_input': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-0-j_idt667_input': 'on',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-0-impact_zone_select_focus': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-0-impact_zone_select_input': 'ImpactDegree-4',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-1-impact_zone_select_focus': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-1-impact_zone_select_input': 'ImpactDegree-4',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-2-impact_zone_select_focus': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-2-impact_zone_select_input': 'ImpactDegree-4',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-3-impact_zone_select_focus': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-3-impact_zone_select_input': 'ImpactDegree-4',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-4-impact_zone_select_focus': '',
            'group_interaction_info_form-tab_view-group_interaction_rule_table-4-impact_zone_select_input': 'ImpactDegree-4',
            'javax.faces.ViewState': self.view_state,
        }


        resp = self.session.post(url, params=params, headers=headers, data=data, verify=False)
        self.logger.info("Save-confirm click -> %s", resp.status_code)

        self.update_view_state(resp)

        m = re.search(r"GroupRepairProblem-(\d+)", resp.text)
        grp_num = m.group(1) if m else None

        self.logger.info("Request number -> %s", grp_num)




    def dump_current_page(self, filename: str = "current_page.html"):
        page_path = "/argus/views/supportservice/grouprepairproblem/GroupRepairProblemView.xhtml"
        url = f"{self.base_url}{page_path}?cid={self.cid}"
        if getattr(self, "business_interaction", None):
            url += f"&businessInteraction={self.business_interaction}"

        data = {
            "javax.faces.ViewState": self.view_state,
        }

        resp = self.session.get(url, headers=self.html_headers, data=data, verify=False)

        with open(filename, "w", encoding="utf-8") as f:
            f.write(resp.text)

        self.logger.info("Страница сохранена в %s", filename)
        
        return filename
        