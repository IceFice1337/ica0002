#!/usr/bin/env python3
import json
import os
import re
import sys
import subprocess
import socket
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

# Базовые настройки
TARGET_HOST = "193.40.157.25"
USERNAME = "IceFice1337"
STUDENT_URL = f"http://{TARGET_HOST}/students/{USERNAME}.html"
KNOWN_HOSTS = Path.home() / ".ssh" / "known_hosts"

# Запасные значения, если страница недоступна (можешь обновить под себя)
FALLBACK = {
    "IceFice1337-1": {"ssh_port": 5822,  "internal_ip": None, "http_port": 5880},
    "IceFice1337-2": {"ssh_port": 21822, "internal_ip": None, "http_port": 21880},
}

def _run(cmd, timeout=10):
    return subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout
    )

def ensure_known_host(ip: str, port: int):
    # Удаляем старые записи для [ip]:port
    try:
        _run(["ssh-keygen", "-R", f"[{ip}]:{port}"], timeout=5)
    except Exception:
        pass

    # Гарантируем наличие known_hosts с правами 600
    KNOWN_HOSTS.parent.mkdir(parents=True, exist_ok=True)
    if not KNOWN_HOSTS.exists():
        KNOWN_HOSTS.touch(mode=0o600, exist_ok=True)
    else:
        os.chmod(KNOWN_HOSTS, 0o600)

    # Подтягиваем ключ узла
    try:
        scan = _run(["ssh-keyscan", "-p", str(port), "-H", ip], timeout=5)
    except Exception:
        return

    fixed_lines = []
    for line in scan.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(" ", 1)
        if len(parts) != 2:
            continue
        fixed_lines.append(f"[{ip}]:{port} {parts[1]}")

    if not fixed_lines:
        return

    try:
        existing = KNOWN_HOSTS.read_text(encoding="utf-8").splitlines()
    except Exception:
        existing = []

    to_append = [l for l in fixed_lines if l not in existing]
    if to_append:
        with KNOWN_HOSTS.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(to_append) + "\n")

def fetch_student_html():
    try:
        req = Request(STUDENT_URL, headers={"User-Agent": "ansible-inventory/1.0"})
        with urlopen(req, timeout=6) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (URLError, HTTPError, TimeoutError, socket.timeout):
        return ""

def parse_student_page(html: str):
    """
    Возвращает словарь:
      {
        "IceFice1337-1": {"ssh_port": int, "internal_ip": "A.B.C.D"|None, "http_port": int|None},
        "IceFice1337-2": {...}
      }
    Парсинг заточен под таблицу вида:
      Name | Internal IP | Public SSH (ubuntu@193.40.157.25 port NNNN) | Public URL (http://193.40.157.25:PPPP)
    """
    data = {k: v.copy() for k, v in FALLBACK.items()}
    if not html:
        return data

    # Универсальный парсер для строки конкретной ВМ
    def extract_row(vm_name: str):
        # Вырежем фрагмент строки таблицы, где встречается имя ВМ
        mrow = re.search(rf"{re.escape(vm_name)}.*?</tr>", html, re.S | re.I)
        if not mrow:
            return None
        row = mrow.group(0)

        # Internal IP
        mip = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", row)
        internal_ip = mip.group(1) if mip else None

        # Public SSH порт
        mssh = re.search(rf"ubuntu@{re.escape(TARGET_HOST)}\s*port\s*(\d+)", row, re.I)
        ssh_port = int(mssh.group(1)) if mssh else None

        # Public URL порт (не обязателен)
        mhttp = re.search(rf"http://{re.escape(TARGET_HOST)}:(\d+)", row, re.I)
        http_port = int(mhttp.group(1)) if mhttp else None

        return {"ssh_port": ssh_port, "internal_ip": internal_ip, "http_port": http_port}

    for name in ("IceFice1337-1", "IceFice1337-2"):
        res = extract_row(name)
        if res:
            # применяем только найденные значения; остальное оставляем из FALLBACK
            for k, v in res.items():
                if v:
                    data[name][k] = v

    return data

def build_inventory():
    html = fetch_student_html()
    parsed = parse_student_page(html)

    # Обновим known_hosts по актуальным портам
    for name, vals in parsed.items():
        if vals.get("ssh_port"):
            ensure_known_host(TARGET_HOST, vals["ssh_port"])

    # Соберём hostvars
    hosts = {}
    for name in ("IceFice1337-1", "IceFice1337-2"):
        vals = parsed[name]
        hosts[name] = {
            "ansible_host": TARGET_HOST,
            "ansible_port": vals["ssh_port"],
            "ansible_user": "ubuntu",
            "ansible_python_interpreter": "/usr/bin/python3",
        }
        if vals.get("internal_ip"):
            hosts[name]["internal_ip"] = vals["internal_ip"]
        if vals.get("http_port"):
            hosts[name]["public_http_port"] = vals["http_port"]

    inventory = {
        "_meta": {"hostvars": hosts},
        "all": {"children": ["web_servers", "db_servers"]},
        "web_servers": {"hosts": ["IceFice1337-1"]},
        "db_servers": {"hosts": ["IceFice1337-2"]},
    }
    return inventory

def main():
    inv = build_inventory()
    if len(sys.argv) == 2 and sys.argv[1] == "--list":
        print(json.dumps(inv, indent=2))
    elif len(sys.argv) == 3 and sys.argv[1] == "--host":
        print(json.dumps(inv["_meta"]["hostvars"].get(sys.argv[2], {}), indent=2))
    else:
        print(json.dumps(inv, indent=2))

if __name__ == "__main__":
    main()

