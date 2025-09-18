#!/usr/bin/env python3
import requests
import re
import json

# link to my info
url = "http://193.40.157.25/students/IceFice1337.html"

# Download HTML
html = requests.get(url).text

# Search port
match = re.search(r"port (\d+)", html)
if not match:
    raise RuntimeError("Не удалось найти порт на странице")

port = match.group(1)

# Collect JSON for Ansible
inventory = {
    "all": {
        "hosts": ["vm"],
    },
    "web_servers": {
        "hosts": ["vm"]
    },
    "_meta": {
        "hostvars": {
            "vm": {
                "ansible_host": "193.40.157.25",
                "ansible_port": port,
                "ansible_user": "ubuntu"
            }
        }
    }
}

# JSON Output
print(json.dumps(inventory))

