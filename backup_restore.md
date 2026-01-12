Restore MySQL:

1. ansible-playbook infra.yaml
2. sudo -u backup duplicity --no-encryption restore rsync://USER@backup.server/mysql /home/backup/restore
3. mysql agama < /home/backup/restore/agama.sql
4. Verify: open Agama webpage
