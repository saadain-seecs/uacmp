#!/bin/sh
# Dump the database every 24 hours and keep the last 14 files.
while true; do
  f="/backups/uacmp-$(date +%Y%m%d-%H%M).sql.gz"
  pg_dump -h db -U uacmp uacmp | gzip > "$f" && echo "backup written: $f"
  ls -1t /backups/uacmp-*.sql.gz | tail -n +15 | xargs -r rm --
  sleep 86400
done
