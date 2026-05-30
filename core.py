from __future__ import annotations

import fnmatch
import hashlib
import re
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any

import pymysql
import pymysql.cursors

from config import AppError, Config

LINE_RE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "([A-Z]+) ([^ ]+) [^"]+" (\d{3}) (\S+)')
TIME_FMT = "%d/%b/%Y:%H:%M:%S %z"

DDL = [
    """
    CREATE TABLE IF NOT EXISTS users (
      id INT AUTO_INCREMENT PRIMARY KEY,
      name VARCHAR(255) NOT NULL UNIQUE,
      passhash CHAR(64) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS logs (
      id BIGINT AUTO_INCREMENT PRIMARY KEY,
      ip VARCHAR(45) NOT NULL,
      moment DATETIME NOT NULL,
      method VARCHAR(16),
      url TEXT,
      status INT,
      bytes BIGINT,
      raw TEXT NOT NULL,
      sig CHAR(64) NOT NULL UNIQUE,
      INDEX idx_logs_moment (moment),
      INDEX idx_logs_ip (ip)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]


def _open(cfg: Config, database: str | None = None, dict_rows: bool = False):
    cursor_cls = pymysql.cursors.DictCursor if dict_rows else pymysql.cursors.Cursor
    kwargs: dict[str, Any] = {
        "host": cfg.db_host,
        "port": cfg.db_port,
        "user": cfg.db_user,
        "password": cfg.db_pass,
        "charset": "utf8mb4",
        "cursorclass": cursor_cls,
        "connect_timeout": 5,
        "autocommit": False,
    }
    if database is not None:
        kwargs["database"] = database
    return pymysql.connect(**kwargs)


@contextmanager
def connect(cfg: Config, dict_rows: bool = False):
    try:
        conn = _open(cfg, database=cfg.db_name, dict_rows=dict_rows)
    except Exception as err:
        raise AppError(f"Не удалось подключиться к MySQL ({cfg.db_name}): {err}") from err
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(cfg: Config) -> None:
    try:
        conn = _open(cfg, database=None)
    except Exception as err:
        raise AppError(f"Не удалось подключиться к MySQL: {err}") from err
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{cfg.db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
    finally:
        conn.close()
    with connect(cfg) as conn:
        with conn.cursor() as cur:
            for stmt in DDL:
                cur.execute(stmt)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _serialize(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in row.items():
        if isinstance(val, (datetime, date)):
            out[key] = val.isoformat(sep=" ", timespec="seconds") if isinstance(val, datetime) else val.isoformat()
        else:
            out[key] = val
    return out


def create_user(cfg: Config, name: str, password: str) -> None:
    login = name.strip()
    if not login:
        raise AppError("Логин не может быть пустым")
    with connect(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE name = %s", (login,))
            if cur.fetchone():
                raise AppError(f"Пользователь «{login}» уже существует")
            cur.execute("INSERT INTO users(name, passhash) VALUES(%s,%s)", (login, _hash(password)))


def check_user(cfg: Config, name: str, password: str) -> dict | None:
    with connect(cfg) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, passhash FROM users WHERE name = %s", (name.strip(),))
            row = cur.fetchone()
    if not row or row[2] != _hash(password):
        return None
    return {"id": row[0], "name": row[1]}


def import_logs(cfg: Config) -> tuple[int, list[str]]:
    files = [x for x in sorted(cfg.logs_dir.iterdir()) if x.is_file() and fnmatch.fnmatch(x.name, cfg.logs_mask)]
    if not files:
        raise AppError(f"Не найдены файлы {cfg.logs_mask} в {cfg.logs_dir}")
    added = 0
    errors: list[str] = []
    for path in files:
        batch: list[dict] = []
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            text = line.strip()
            if not text:
                continue
            m = LINE_RE.match(text)
            if not m:
                errors.append(f"{path.name}:{i} неверный формат")
                continue
            ip, raw_time, method, url, status, raw_bytes = m.groups()
            moment = datetime.strptime(raw_time, TIME_FMT).strftime("%Y-%m-%d %H:%M:%S")
            size = None if raw_bytes == "-" else int(raw_bytes)
            batch.append(
                {
                    "ip": ip,
                    "moment": moment,
                    "method": method,
                    "url": url.split("?", 1)[0],
                    "status": int(status),
                    "bytes": size,
                    "raw": text,
                    "sig": hashlib.sha256(f"{path}:{text}".encode("utf-8")).hexdigest(),
                }
            )
        with connect(cfg) as conn:
            cur = conn.cursor()
            for row in batch:
                cur.execute(
                    "INSERT IGNORE INTO logs(ip,moment,method,url,status,bytes,raw,sig) "
                    "VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                    (row["ip"], row["moment"], row["method"], row["url"], row["status"], row["bytes"], row["raw"], row["sig"]),
                )
                added += cur.rowcount
    return added, errors


def query_logs(
    cfg: Config,
    start: str | None,
    stop: str | None,
    ip: str | None,
    grp: str | None,
    key: str | None,
    url: str | None = None,
):
    cond = ["1=1"]
    args: list[Any] = []
    if start:
        cond.append("moment >= %s")
        args.append(f"{start} 00:00:00")
    if stop:
        cond.append("moment <= %s")
        args.append(f"{stop} 23:59:59")
    if ip:
        cond.append("ip = %s")
        args.append(ip)
    if url:
        cond.append("url = %s")
        args.append(url)
    if key:
        cond.append("(url LIKE %s OR raw LIKE %s)")
        like = f"%{key}%"
        args.extend([like, like])
    where = " AND ".join(cond)
    with connect(cfg, dict_rows=True) as conn:
        cur = conn.cursor()
        if grp == "ip":
            q = f"SELECT ip, CAST(COUNT(*) AS SIGNED) AS hits FROM logs WHERE {where} GROUP BY ip ORDER BY hits DESC LIMIT 200"
        elif grp == "date":
            q = f"SELECT DATE(moment) AS day, CAST(COUNT(*) AS SIGNED) AS hits FROM logs WHERE {where} GROUP BY day ORDER BY day DESC LIMIT 200"
        else:
            q = f"SELECT moment, ip, method, url, status, bytes, raw FROM logs WHERE {where} ORDER BY moment DESC LIMIT 500"
        cur.execute(q, tuple(args))
        return [_serialize(dict(x)) for x in cur.fetchall()]


def list_urls(cfg: Config, key: str | None, url: str | None = None):
    cond = "1=1"
    args: list[Any] = []
    if url:
        cond += " AND url = %s"
        args.append(url)
    if key:
        cond += " AND url LIKE %s"
        args.append(f"%{key}%")
    with connect(cfg, dict_rows=True) as conn:
        cur = conn.cursor()
        cur.execute(
            f"SELECT url, CAST(COUNT(*) AS SIGNED) AS hits FROM logs WHERE url IS NOT NULL AND {cond} GROUP BY url ORDER BY hits DESC LIMIT 200",
            tuple(args),
        )
        return [_serialize(dict(x)) for x in cur.fetchall()]
