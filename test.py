from datetime import datetime, timedelta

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


# пример использования
start, end = get_work_time()
print("Время начала:", start)
print("Время завершения:", end)
