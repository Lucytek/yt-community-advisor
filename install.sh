#!/bin/bash
# Installazione su Linux con systemd (es. un mini-PC Ubuntu). Da lanciare dalla cartella del progetto,
# che deve trovarsi in ~/yt-advisor (i servizi systemd usano quel percorso).
set -e
cd "$(dirname "$0")"
if [ "$(pwd)" != "$HOME/yt-advisor" ]; then
  echo "Sposta la cartella in ~/yt-advisor (oppure modifica WorkingDirectory/ExecStart nei file .service)." >&2
  exit 1
fi

python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
[ -f .env ] || { cp .env.example .env; chmod 600 .env; echo "Creato .env: inserisci la tua YOUTUBE_API_KEY."; }
mkdir -p data

mkdir -p ~/.config/systemd/user
cp yt-advisor.service yt-advisor-snapshot.service yt-advisor-snapshot.timer \
   yt-advisor-oauth.service yt-advisor-oauth.socket ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now yt-advisor.service yt-advisor-snapshot.timer yt-advisor-oauth.socket

# Per far partire i servizi anche senza login (all'avvio del computer)
loginctl enable-linger "$USER" 2>/dev/null || echo "Per l'avvio automatico esegui: sudo loginctl enable-linger $USER"

.venv/bin/python test_offline.py > /dev/null && echo "Test superati."
echo "Pronto: apri http://IP-DEL-SERVER:8501"
