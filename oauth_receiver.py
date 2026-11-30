"""Ricevitore del ritorno da Google (http://localhost:8765/) per collegare YouTube Analytics.

Attivazione su richiesta: systemd (yt-advisor-oauth.socket) tiene aperta la porta 127.0.0.1:8765 e avvia
questo programma solo quando arriva una connessione; dopo 2 minuti senza richieste si chiude.
Così non occupa memoria per tutta la settimana in cui non serve.
Dal PC del browser ci si arriva con il tunnel SSH:  ssh -N -L 8765:127.0.0.1:8765 UTENTE@IP-DEL-SERVER"""
import os
import socket
from http.server import HTTPServer

import analytics

IDLE_SECONDS = 120


class Receiver(HTTPServer):
    timed_out = False

    def handle_timeout(self):
        self.timed_out = True


if os.environ.get("LISTEN_FDS") == "1":          # socket passato da systemd (descrittore 3)
    srv = Receiver(("127.0.0.1", 8765), analytics._CallbackHandler, bind_and_activate=False)
    srv.socket = socket.socket(fileno=3)
else:                                             # avvio manuale
    srv = Receiver(("127.0.0.1", 8765), analytics._CallbackHandler)
srv.timeout = IDLE_SECONDS
while not srv.timed_out:
    srv.handle_request()
