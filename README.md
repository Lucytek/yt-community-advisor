<p align="center">
  <img src="assets/logo.svg" width="120" alt="Logo di YT Community Advisor">
</p>

<h1 align="center">YT Community Advisor</h1>

<p align="center">
  Analizza un canale YouTube e ti dice cosa fare per far crescere la community.<br>
  Gratuito, senza AI a pagamento, gira su un piccolo server di casa.
</p>

![La pagina iniziale di YT Community Advisor](assets/screenshot.webp)

Analizza un canale YouTube (dati pubblici) e dice cosa fare per far crescere la partecipazione del pubblico:

- **Sintesi** in una frase e **pagella** con voti A-D su interazione, commenti, costanza, andamento e portata.
  L'interazione è confrontata con la mediana dei canali della stessa fascia di iscritti (AWISEE, 2026).
- **Le 3 cose da fare adesso**, ognuna con il dato che la giustifica e il modo per metterla in pratica.
- **Cosa funziona / cosa non funziona**: formati, giorni, fasce orarie, argomenti di titoli e tag,
  ognuno con la sua **affidabilità** (alta / media). Le differenze che potrebbero essere un caso non vengono mostrate.
- **Idee video** nate dai dati: richieste nei commenti, ripresa dei video "fuori scala", argomenti che rendono,
  cambio di formato, domande del pubblico.
- **Storico giornaliero**: ogni notte salva i numeri dei canali seguiti, per confrontare i video a parità di età.

**Completamente gratuito**: usa solo la YouTube Data API (gratis) e un motore di regole locale, nessuna AI a pagamento.

## Come misura

- **«Il solito»**: ogni video è confrontato con i video **dello stesso tipo** (Short o video normali) usciti
  nello stesso periodo, come l'outlier score di vidIQ. Quando lo storico ha almeno 10 video con dati a 7 giorni,
  il confronto passa alle **visualizzazioni a 7 giorni dall'uscita**: a parità di età, molto più preciso.
- **Short e video normali non si confrontano sulle visualizzazioni**, perché YouTube le conta in modo diverso.
  Si confrontano su commenti e interazione.
- **Short riconosciuti dalla playlist ufficiale** del canale (`UUSH…`), non dalla durata: un video normale
  di 2 minuti non viene scambiato per uno Short.
- **Affidabilità**: test di permutazione sulle mediane. Alta = meno del 5% di probabilità che la differenza
  sia un caso, media = meno del 15%.
- **Argomenti**: frasi di 1-3 parole da titoli e tag, ridotte alla radice ("ricette" = "ricetta") con
  poche regole sulle desinenze, senza dizionari. Il nome del canale e le parole vuote sono esclusi.
- **Commenti**: fino a 100 per video su circa 20 video; esclusi quelli del canale stesso e quelli con link.

## Installazione

Pensato per un piccolo server Linux con systemd (per esempio un mini-PC Ubuntu acceso in casa), Python 3.11+.

```
git clone https://github.com/Lucytek/yt-community-advisor.git ~/yt-advisor
cd ~/yt-advisor
./install.sh                 # ambiente Python, servizi systemd, test
nano .env                    # inserisci YOUTUBE_API_KEY (vedi sotto)
systemctl --user restart yt-advisor
```

Apri **http://IP-DEL-SERVER:8501** da un dispositivo della stessa rete. Per provarlo al volo senza servizi:
`.venv/bin/streamlit run app.py`.

### Cosa installa

- servizio `yt-advisor`: la pagina web (parte da sola all'avvio). Configurazione leggera in `.streamlit/config.toml`,
  tetto di memoria 300/500 MB nel servizio
- `yt-advisor-oauth.socket`: tiene aperta la porta del collegamento ad Analytics e avvia il ricevitore solo quando
  serve (poi si spegne dopo 2 minuti): a riposo 0 MB
- timer `yt-advisor-snapshot.timer`: ogni notte alle 4 fotografa i video dell'ultimo mese dei canali seguiti
  (~5 unità di quota per canale) e pulisce lo storico
- storico: `~/yt-advisor/data/history.db` (SQLite). Si tengono le fotografie delle prime 2 settimane di ogni video
  e le ultime 2; le visualizzazioni a 7 giorni restano salvate per sempre. Compattazione ogni domenica.

### Consumi (misurati)

| | |
|---|---|
| RAM pagina a riposo | ~53 MB |
| RAM pagina durante un'analisi | ~157 MB (picco) |
| RAM ricevitore Analytics | 0 MB a riposo (si accende solo al collegamento) |
| Disco (ambiente Python compreso) | ~485 MB |

Le chiamate a YouTube sono dirette (`gapi.py` con `requests`), senza la libreria google-api-python-client.

Ogni canale analizzato viene seguito se è spuntato «Segui il canale ogni giorno»; si toglie dalla barra
laterale, sotto «Canali seguiti».

## Chiave YouTube (una volta sola)

Google Cloud Console → crea progetto → *API e servizi* → abilita "YouTube Data API v3" →
*Credenziali* → *Crea credenziali* → *Chiave API*. Gratuita: 10.000 unità/giorno; un'analisi ne usa
circa 40-60 (circa 150 se cerchi il canale per nome invece che con @handle o link).

Inseriscila in `~/yt-advisor/.env` (`YOUTUBE_API_KEY=...`, modello in `.env.example`), poi
`systemctl --user restart yt-advisor`. In alternativa si può incollare nella barra laterale della pagina.

## YouTube Analytics del tuo canale (facoltativo, una volta sola)

Dà i dati che non sono pubblici: spettatori dopo 30 secondi e a metà video (confrontati con i video di
durata simile su YouTube), percentuale vista, iscritti portati da ogni video, fonti di traffico, visualizzazioni
da iscritti e non iscritti. Funziona solo per i canali di cui sei proprietario.

Nello **stesso progetto Google Cloud** della chiave API:

1. *API e servizi* → *Libreria* → cerca **YouTube Analytics API** → *Abilita*.
2. *Google Auth Platform* (o *Schermata consenso OAuth*) → *Inizia*: nome app `YT Advisor`, la tua email,
   pubblico **Esterno** → *Crea*.
3. *Pubblico*: lascia lo stato **Test** e in **Utenti di test** aggiungi l'account Gmail del canale
   (senza questo Google risponde «Accesso bloccato, errore 403 access_denied»). In stato Test il collegamento
   scade ogni 7 giorni; per renderlo permanente serve pubblicare l'app, che richiede home page e informativa privacy.
4. *Client* → *Crea client* → tipo **App desktop** → *Crea* → **Scarica JSON**.
5. Nella pagina, barra laterale → *YouTube Analytics* → carica il file JSON.

### Collegare (e ricollegare ogni 7 giorni)

Google rimanda il browser a `http://localhost:8765/`, cioè al PC del browser, non al server. Il servizio
`yt-advisor-oauth` sul server ascolta su quella porta; un tunnel SSH dal PC col browser la collega
(funziona da Windows, macOS e Linux):

```
ssh -N -L 8765:127.0.0.1:8765 UTENTE@IP-DEL-SERVER
```

Lascia la finestra aperta e, nella pagina: **Collega il tuo canale** → *Apri la pagina di Google* → scegli
l'account (e il canale, se è un account brand) → *Continua* sull'avviso «app non verificata» → **spunta tutte le
caselle** → *Continua*. Compare «✅ Canale collegato»: premi **Ho finito** nella pagina e chiudi la finestra del tunnel.

Senza tunnel la pagina finale mostra «Impossibile raggiungere il sito»: copia il suo indirizzo (contiene `code=`)
nel campo di riserva della barra laterale. Ogni esito del ricevitore finisce nel registro:
`journalctl --user -u yt-advisor-oauth -n 20` (mai il codice, solo l'esito).

Da quel momento, ogni analisi del tuo canale aggiunge la scheda **🔎 Analytics** e le regole su fidelizzazione,
iscritti e traffico. Il file del client e il collegamento sono salvati in `~/yt-advisor/data/` (leggibili solo
dal tuo utente). Per revocare: *Scollega* nella pagina, oppure myaccount.google.com → *Sicurezza* → app collegate.

**Dove perdi spettatori** (scheda Analytics): per i 15 video normali più recenti con almeno 300 visualizzazioni,
dalla curva di fidelizzazione si ricava il tratto con il calo più forte (finestra di almeno 5 secondi, escluso il
finale), i momenti rivisti (la curva risale) e gli spettatori a 5, 15 e 30 secondi; più la curva media dei primi
60 secondi. Ogni punto ha un link che apre il video su YouTube a quel secondo. La curva copre tutta la vita del video.

**Like nascosti**: se il canale nasconde il numero dei like, l'interazione pubblica non è calcolabile (voto «?»);
con Analytics collegato si usano i like veri di YouTube Studio.

**Impressioni e CTR** delle miniature non sono disponibili tramite l'API (Google risponde «query not supported»):
restano consultabili in YouTube Studio → Statistiche → Copertura.

## Comandi utili (sul server)

```
systemctl --user status yt-advisor                 # stato della pagina
systemctl --user restart yt-advisor                # riavvio dopo modifiche
journalctl --user -u yt-advisor -f                 # log della pagina
systemctl --user list-timers                       # prossima fotografia notturna
systemctl --user start yt-advisor-snapshot         # fotografia subito
journalctl --user -u yt-advisor-snapshot -n 20     # esito dell'ultima fotografia
.venv/bin/python cli.py @canale > strategia.md     # report da riga di comando
```

## File

- `gapi.py` – chiamate dirette alle API di YouTube (Data e Analytics)
- `youtube_data.py` – canale, video, Short e commenti (YouTube Data API)
- `analytics.py` – collegamento al tuo account Google e dati privati di YouTube Analytics
- `oauth_receiver.py` – ricevitore del ritorno da Google (servizio `yt-advisor-oauth`, solo 127.0.0.1:8765)
- `history.py` – storico SQLite: fotografie, visualizzazioni a 7 giorni, crescita nelle ultime 24 ore
- `snapshot.py` – fotografia notturna dei canali seguiti (lanciato dal timer)
- `metrics.py` – metriche, punteggio «rispetto al solito», argomenti, test di affidabilità
- `advisor/` – motore di regole che scrive il report (soglie e testi modificabili qui): `report.py` è il punto di
  partenza, poi `grades.py` (pagella), `findings.py` (cosa funziona e cosa no), `priorities.py`, `ideas.py`,
  `studio.py` (regole sui dati di YouTube Analytics), `comments.py` ed `export.py`
- `pipeline.py` – il flusso completo di un'analisi, usato da pagina e riga di comando
- `app.py` – interfaccia web Streamlit; `ui/` contiene la barra laterale e le schede, una per file
- `test_offline.py` – test senza rete su dati finti
- `install.sh`, `*.service`, `*.socket`, `*.timer` – installazione e servizi systemd utente
- `assets/` – logo (SVG e PNG) e schermata

## Limiti

- Le regole leggono numeri e commenti ma non "capiscono" i contenuti: le idee video seguono schemi
  (seguiti dei video top, richieste nei commenti, temi vincenti), non sono inventate.
- Senza il collegamento ad Analytics si leggono solo dati pubblici: niente fidelizzazione né fonti di traffico.
- La pagina non ha password: chi è sulla stessa rete può vederla, compresi i dati di Analytics del canale
  collegato. Non esporla su internet senza un accesso protetto (per esempio una VPN come Tailscale).
- Lo storico parte dal giorno in cui segui un canale: i confronti a 7 giorni arrivano dopo 1-2 settimane.

## Licenza

MIT, vedi `LICENSE`.

---

Sviluppato da [Lucytek](https://github.com/Lucytek).
