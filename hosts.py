#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import os
import re
import sys
import subprocess
import socket
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

# === Базовые настройки ===
TARGET_HOST = "193.40.157.25"
USERNAME = "IceFice1337"  # имя в таблице на странице
STUDENT_URL = f"http://{TARGET_HOST}/students/{USERNAME}.html"
KNOWN_HOSTS = Path.home() / ".ssh" / "known_hosts"

# Включать ли become по умолчанию (чтобы не виснуть на sudo)
DEFAULT_BECOME = os.getenv("ANSIBLE_DEFAULT_BECOME", "true").lower() == "true"

# === Запасные значения (из твоего скрина) ===
FALLBACK = {
    # vm-name        ssh_port  internal_ip       http_port
    "IceFice1337-1": {"ssh_port": 3022,  "internal_ip": "192.168.42.30", "http_port": 3080},
    "IceFice1337-2": {"ssh_port": 20122, "internal_ip": "192.168.42.201", "http_port": 20180},
}

# Приватные IP по RFC1918
PRIVATE_IP_RE = re.compile(
    r"\b(?:10\.(?:\d{1,3}\.){2}\d{1,3}"
    r"|192\.168\.(?:\d{1,3}\.)\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[0-1])\.(?:\d{1,3}\.)\d{1,3})\b"
)

def _run(cmd, timeout=10):
    return subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout
    )

def ensure_known_host(ip: str, port: int):
    """Добавить/обновить ssh host key для [ip]:port в known_hosts."""
    try:
        _run(["ssh-keygen", "-R", f"[{ip}]:{port}"], timeout=5)
    except Exception:
        pass

    KNOWN_HOSTS.parent.mkdir(parents=True, exist_ok=True)
    if not KNOWN_HOSTS.exists():
        KNOWN_HOSTS.touch(mode=0o600, exist_ok=True)
    else:
        try:
            os.chmod(KNOWN_HOSTS, 0o600)
        except Exception:
            pass

    try:
        scan = _run(["ssh-keyscan", "-p", str(port), "-H", ip], timeout=6)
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

def fetch_student_html() -> str:
    """Загрузить HTML студенческой страницы. В случае ошибки — вернуть пустую строку."""
    try:
        req = Request(STUDENT_URL, headers={"User-Agent": "ansible-inventory/1.0"})
        with urlopen(req, timeout=6) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (URLError, HTTPError, TimeoutError, socket.timeout):
        return ""

def parse_student_page(html: str) -> dict:
    """
    Парсит таблицу "Virtual machines".
    Возвращает словарь как FALLBACK, но с подставленными найденными значениями.
    """
    data = {k: v.copy() for k, v in FALLBACK.items()}
    if not html:
        return data

    def extract_row(vm_name: str):
        # Ищем строку таблицы, где встречается имя ВМ
        mrow = re.search(
            rf"<tr[^>]*>.*?{re.escape(vm_name)}.*?</tr>",
            html,
            re.S | re.I
        )
        if not mrow:
            return None
        row = mrow.group(0)

        # Internal IP
        mip = PRIVATE_IP_RE.search(row)
        internal_ip = mip.group(0) if mip else None

        # Public SSH port в формате "ubuntu@193.40.157.25 port 3022"
        mssh = re.search(
            rf"ubuntu@{re.escape(TARGET_HOST)}\s*port\s*(\d+)",
            row,
            re.I
        )
        ssh_port = int(mssh.group(1)) if mssh else None

        # Public URL вида http://193.40.157.25:3080
        mhttp = re.search(
            rf"http://{re.escape(TARGET_HOST)}:(\d+)",
            row,
            re.I
        )
        http_port = int(mhttp.group(1)) if mhttp else None

        return {"ssh_port": ssh_port, "internal_ip": internal_ip, "http_port": http_port}

    for name in ("IceFice1337-1", "IceFice1337-2"):
        res = extract_row(name)
        if res:
            for k, v in res.items():
                if v:
                    data[name][k] = v

    return data

def build_inventory() -> dict:
    html = fetch_student_html()
    parsed = parse_student_page(html)

    # Обновим known_hosts по обнаруженным портам
    for vals in parsed.values():
        if vals.get("ssh_port"):
            ensure_known_host(TARGET_HOST, vals["ssh_port"])

    # Сформируем hostvars
    hosts = {}
    for name in ("IceFice1337-1", "IceFice1337-2"):
        vals = parsed.get(name, {})
        port = vals.get("ssh_port")
        if not port:
            raise SystemExit(f"No ssh_port for {name}. Check student page or FALLBACK.")

        hv = {
            "ansible_host": TARGET_HOST,
            "ansible_port": port,
            "ansible_user": "ubuntu",
            "ansible_python_interpreter": "/usr/bin/python3",
            # По умолчанию отключаем become, чтобы не виснуть на sudo
            "ansible_become": DEFAULT_BECOME,
        }

        # Если всё же включил become через переменную окружения — зададим безопасные флаги
        if DEFAULT_BECOME:
            hv.update({
                "ansible_become_method": "sudo",
                "ansible_become_user": "root",
                "ansible_become_flags": "-n",  # не запрашивать интерактивный пароль
            })

        if vals.get("internal_ip"):
            hv["internal_ip"] = vals["internal_ip"]
        if vals.get("http_port"):
            hv["public_http_port"] = vals["http_port"]

        hosts[name] = hv

    inventory = {
        "_meta": {"hostvars": hosts},
        "all": {"children": ["web_servers", "db_servers", "dns_server"]},
        "web_servers": {"hosts": ["IceFice1337-1"]},
        "db_servers": {"hosts": ["IceFice1337-2"]},
        "dns_server": {"hosts": ["IceFice1337-2"]},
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

