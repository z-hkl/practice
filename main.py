import argparse
import getpass
import sys

from config import AppError, load_config
from core import create_user, import_logs, init_db, query_logs
from app import create_app


def run(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Apache access logs")
    p.add_argument("-c", "--config")
    sub = p.add_subparsers(dest="cmd")
    u = sub.add_parser("users")
    u.add_argument("name", nargs="?")
    sub.add_parser("import")
    v = sub.add_parser("scan")
    v.add_argument("--start")
    v.add_argument("--stop")
    v.add_argument("--ip")
    v.add_argument("--key")
    v.add_argument("--url")
    v.add_argument("--grp", choices=("ip", "date"))
    sub.add_parser("start")
    sub.add_parser("cron")
    a = p.parse_args(argv)
    if not a.cmd:
        p.print_help()
        return 1
    try:
        cfg = load_config(a.config)
        init_db(cfg)
        if a.cmd == "users":
            name = a.name or input("Логин: ").strip()
            pwd = "password" if a.name else getpass.getpass("Пароль: ")
            create_user(cfg, name, pwd)
            print(f"Создан пользователь {name} / {pwd}")
        elif a.cmd in ("import", "cron"):
            added, errs = import_logs(cfg)
            print(f"Добавлено: {added}")
            if errs:
                print(f"Ошибок: {len(errs)}", file=sys.stderr)
        elif a.cmd == "scan":
            rows = query_logs(cfg, a.start, a.stop, a.ip, a.grp, a.key, a.url)
            for row in rows:
                print(" | ".join(str(v) for v in row.values()))
        elif a.cmd == "start":
            print(f"Откройте http://127.0.0.1:{cfg.port}/")
            create_app(cfg).run(host=cfg.host, port=cfg.port, debug=False)
    except AppError as err:
        print(f"Ошибка: {err.text}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
