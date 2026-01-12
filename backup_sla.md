# Backup SLA

## Backup coverage
Backed up services:
- MySQL database (/var/lib/mysql)
- Prometheus data (/var/lib/prometheus)
- Loki data (/var/lib/loki)

Not backed up:
- Nginx
- Grafana
- AGAMA application
- Bind configuration  
These services are restored via Ansible.

## Backup schedule and RPO
- Backups executed every hour
- RPO: 1 hour

## Versioning and retention
- 24 hourly backups retained
- 7 daily backups retained

## Backup usability checks
- Daily test restore to temporary directory

## Restore criteria
- Data corruption
- Accidental deletion
- VM loss

## RTO
- Estimated restore time: 15 minutes
