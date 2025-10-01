#!/usr/bin/env python3
import urllib.request
import re
import json
import subprocess
from pathlib import Path

# Ссылка на твою персональную страницу
url = "http://193.40.157.25/students/IceFice1337.html"

# Скачиваем HTML через стандартный urllib
with urllib.request.urlopen(url) as response:
    html = response.read().decode("utf-8")

# Ищем строки: IceFice1337-X ... ubuntu@193.40.157.25 port XXXXX
matches = re.findall(r'(IceFice1337-\d+).*?ubuntu@193\.40\.157\.25 port (\d+)', html, re.S)

if not matches:
    raise RuntimeError("Не удалось найти виртуальные машины на странице")

hostvars = {}
web_servers = []

# Путь к known_hosts
known_hosts = Path.home() / ".ssh" / "known_hosts"

for name, port in matches:
    hostvars[name] = {
        "ansible_host": "193.40.157.25",
        "ansible_port": port,
        "ansible_user": "ubuntu"
    }
    web_servers.append(name)

    # Чистим старые ключи SSH для этого порта
    subprocess.run(
        ["ssh-keygen", "-R", f"[193.40.157.25]:{port}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

inventory = {
    "all": {
        "hosts": web_servers,
    },
    "web_servers": {
        "hosts": web_servers
    },
    "_meta": {
        "hostvars": hostvars
    }
}

# Выводим JSON для Ansible
print(json.dumps(inventory, indent=2))

