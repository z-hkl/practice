## Запуск

```bash
pip install -r requirements.txt
```

```bash
python main.py users admin
```

```bash
python main.py import
```

```bash
python main.py start
```

## Команды

Пользователь:

```bash
python main.py users [name]
```

Импорт вручную:

```bash
python main.py import
```

Просмотр в консоли:

```bash
python main.py scan [--start DATE] [--stop DATE] [--ip IP] [--url URL] [--key WORD] [--grp ip|date]
```

Запуск веб-сервера:

```bash
python main.py start
```

## Cron

```bash
python main.py cron
```
