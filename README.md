# PowerLeave

**Gestione ferie e permessi per team moderni**

![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green?logo=fastapi)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react)
![MongoDB](https://img.shields.io/badge/MongoDB-6.0-47A248?logo=mongodb)
![CI](https://img.shields.io/badge/CI-passing-brightgreen?logo=github-actions)

---

## Descrizione

PowerLeave è un sistema completo per la gestione delle ferie, permessi e assenze aziendali. Offre una dashboard intuitiva, approvazioni rapide, analytics avanzate con grafici interattivi, riepilogo mensile scritto dall'IA (facoltativo) e supporto multi-tenant per organizzazioni di qualsiasi dimensione.

---

## Stack Tecnologico

| Layer | Tecnologia | Versione |
|-------|------------|----------|
| Backend | FastAPI (Python) | 3.11 |
| Database | MongoDB | 6.0 |
| Frontend | React | 18.x |
| Grafici | Recharts | 2.x |
| IA | OpenAI oppure OpenRouter, da configurazione | - |
| Autenticazione | JWT (HttpOnly Cookie) | - |
| Styling | Tailwind CSS | 3.x |
| CI/CD | GitHub Actions | ✅ |

---

## Funzionalità Principali

- **Richieste Ferie**: Creazione e gestione richieste con validazione date
- **Approvazioni**: Workflow di approvazione/rifiuto per manager
- **Saldi Ferie**: Tracking automatico dei giorni disponibili/usati
- **Correzione Saldi**: Modifica manuale con motivo obbligatorio e registro non modificabile
- **Calendario**: Visualizzazione mensile delle assenze del team
- **Chiusure Aziendali**: Gestione festività e chiusure con sistema deroghe
- **Bacheca Annunci**: Comunicazioni interne per il team
- **Analytics**: Dashboard con grafici Recharts interattivi
- **Export CSV**: Esportazione report richieste e statistiche
- **Suggerimento tipo di assenza**: dalle parole delle note, con regole locali (senza IA)
- **Insight del team**: conflitti, capacità settimanale, ferie in esaurimento (senza IA)
- **Riepilogo mensile IA**: su richiesta, se attivato dall'azienda
- **Multi-tenant**: Supporto per più organizzazioni
- **Dark/Light Mode**: Tema personalizzabile

---

## CI/CD Status

✅ **GitHub Actions: Backend + Frontend PASSING**

La pipeline CI verifica:
- Test suite backend (pytest)
- Build frontend (React)
- Lockfile integrity (yarn.lock)

---

## Struttura del Progetto

```
powerleave/
├── backend/
│   ├── server.py          # Entry point FastAPI
│   ├── models.py          # Modelli Pydantic
│   ├── auth.py            # Autenticazione JWT
│   ├── database.py        # Connessione MongoDB
│   ├── ai_provider.py     # Chiamata a OpenAI o OpenRouter
│   ├── ai_governance.py   # Attivazione, tetto mensile, registro IA
│   ├── ai_service.py      # Insight, suggerimenti e numeri del riepilogo
│   ├── email_service.py   # Email SendGrid (opzionale)
│   ├── seed.py            # Dati demo
│   ├── routes/            # API endpoints
│   │   ├── auth.py
│   │   ├── leave.py
│   │   ├── team.py
│   │   ├── ai.py          # AI endpoints
│   │   └── ...
│   ├── tests/             # Test suite
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── App.js
│   │   ├── pages/         # Componenti pagina
│   │   ├── components/    # Componenti riutilizzabili
│   │   │   ├── AIInsightsWidget.js
│   │   │   ├── AILeaveTypeSuggestion.js
│   │   │   ├── AIMonthlyReport.js
│   │   │   └── ...
│   │   └── context/       # React Context
│   ├── package.json
│   ├── yarn.lock          # ✅ Committato
│   └── Dockerfile
├── docker-compose.yml     # stack locale "come in produzione"
├── docker-compose.dev.yml # override sviluppo (hot reload)
├── render.yaml            # Blueprint per il deploy su Render
├── .env.example
├── .github/workflows/ci.yml
└── README.md
```

---

## Come Avviare in Locale

### 1. Configura le variabili d'ambiente (sempre)

```bash
git clone https://github.com/AngeloAng94/PowerLeave-Enhanced-Ed.git
cd PowerLeave-Enhanced-Ed
cp .env.example .env
```

Compila in `.env` almeno questi valori (nessun segreto ha un default):

| Variabile | Cosa mettere |
|-----------|--------------|
| `SECRET_KEY` | stringa casuale lunga: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `MONGO_INITDB_ROOT_PASSWORD` | password casuale per l'utente root di MongoDB (solo Docker) |
| `DEMO_PASSWORD` | password degli utenti demo (se vuota viene generata e stampata una volta nel log) |
| `SEED_DEMO_USERS` | `true` in locale, `false` in produzione |

Il file `.env` e' ignorato da git: **non committarlo mai**.

### 2a. Con Docker — modalita' sviluppo (hot reload, consigliata in locale)

**Prerequisiti**: Docker e Docker Compose v2

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

- Frontend (dev server React, hot reload): http://localhost:3000
- Backend (uvicorn `--reload`): http://localhost:8001 — API docs: http://localhost:8001/docs
- MongoDB: raggiungibile solo da questa macchina su `127.0.0.1:27017`

### 2b. Con Docker — come in produzione

```bash
docker compose up --build
```

Backend con Gunicorn (4 worker) su http://localhost:8001, frontend compilato
servito da nginx su http://localhost:3000. MongoDB **non** e' esposta fuori
dalla rete Docker.

Stop senza perdere i dati: `docker compose down` (aggiungere `-v` cancella
anche il volume del database).

### 2c. Senza Docker

**Prerequisiti**: Python 3.11+, Node.js 18+, MongoDB 6.0+ in esecuzione

#### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Il backend legge backend/.env: copialo dal .env della radice e
# imposta MONGO_URL verso il tuo MongoDB, ad esempio
#   MONGO_URL=mongodb://localhost:27017                      (senza auth)
#   MONGO_URL=mongodb://utente:password@localhost:27017/powerleave?authSource=admin
cp ../.env .env

uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

#### Frontend

```bash
cd frontend
yarn install --frozen-lockfile
echo "REACT_APP_BACKEND_URL=http://localhost:8001" > .env
yarn start
```

### 3. Verifica

```bash
curl http://localhost:8001/api/health      # {"status":"healthy",...}
```

Apri http://localhost:3000 e accedi con un utente demo (vedi sotto).

---

## Configurazione di sicurezza

### CORS (`CORS_ORIGINS`)

Il backend accetta chiamate con cookie di sessione solo dalle origini in
`CORS_ORIGINS`: lista separata da virgole, senza slash finale, mai `*`.

| Ambiente | Valore |
|----------|--------|
| Locale (default) | `http://localhost:3000` |
| Produzione | l'URL pubblico del frontend, es. `https://<tuo-frontend>.onrender.com` |
| Piu' origini | `https://app.esempio.it,https://staging.esempio.it` |

Nessun URL di produzione e' scritto nel codice.

### Rate limit sul login

Login e registrazione sono limitati a **10 tentativi al minuto per IP**.

- **Senza `REDIS_URL` (default):** i contatori sono in memoria e **separati
  per ogni worker** Gunicorn. Con 4 worker il limite reale arriva a ~40
  tentativi al minuto per IP, con 2 worker a ~20. Va bene per partire, ma
  non e' un limite esatto.
- **Con `REDIS_URL`** (es. `redis://host:6379/0`): contatori condivisi tra
  worker e istanze, il limite e' esattamente 10/minuto. Se Redis non
  risponde l'app non si blocca: torna temporaneamente ai contatori in
  memoria. Redis e' facoltativo, non serve per avviare l'app.
- **Dietro un reverse proxy** (Render, Railway, nginx...) tutte le richieste
  arrivano dall'IP del proxy. Imposta `RATE_LIMIT_PROXY_HOPS` al numero di
  proxy fidati (su Render: `1`): il backend usa allora l'indirizzo che il
  proxy aggiunge in coda a `X-Forwarded-For`, che il client non puo'
  falsificare. In locale e con Docker Compose lascia `0`.

### Worker e porta del backend (Docker)

`WEB_CONCURRENCY` imposta il numero di worker Gunicorn (default 4; su
istanze da 512 MB usa 1-2). `PORT` imposta la porta (default 8001; Render
la imposta da solo).

---

## Configurazione IA (opzionale)

L'IA fa **una cosa sola**: scrive il riepilogo mensile in Statistiche, quando un
amministratore preme **Genera**. Suggerimento del tipo di assenza e insight del
team sono regole e calcoli di PowerLeave: non usano l'IA e non inviano nulla.

| Variabile | A cosa serve |
|-----------|--------------|
| `AI_PROVIDER` | `openai` (default) oppure `openrouter` |
| `AI_MODEL` | facoltativa. Default: `gpt-4o-mini` con OpenAI, `anthropic/claude-haiku-5.5` con OpenRouter |
| `OPENAI_API_KEY` | la chiave, se il provider e' `openai` |
| `OPENROUTER_API_KEY` | la chiave, se il provider e' `openrouter` |
| `OPENROUTER_PROVIDERS` | facoltativa: soli fornitori ammessi, separati da virgola (es. `amazon-bedrock,google-vertex`) |
| `OPENROUTER_BASE_URL` | facoltativa: indirizzo alternativo, es. quello europeo dei piani OpenRouter che lo prevedono |
| `AI_MONTHLY_CALLS_PER_ORG` | generazioni al mese per ogni azienda (default 100, `0` = IA ferma per tutti) |

**Attivazione.** Oltre alla chiave serve il consenso esplicito di ogni azienda:
**Impostazioni -> IA -> Attiva**. Finche' un amministratore non lo fa, non parte
nessuna chiamata. La stessa scheda mostra provider, modello, uso del mese,
ultimo uso e registro; mai le chiavi.

**Dati inviati.** Solo totali calcolati dal codice (richieste, giorni, percentuale
di ferie usate). Mai nomi, note o nome dell'azienda. Malattia, maternita' e tipi
personalizzati sono esclusi anche dai totali. Se il testo contiene una cifra
diversa da quelle calcolate viene scartato e l'errore e' visibile.

**Registro** (`ai_audit`): chi, quando, azienda, provider, modello, tipo, esito,
token e costo stimato. Non contiene i testi. Ogni voce viene cancellata in automatico
dopo 12 mesi (365 giorni).
Il costo e' quello comunicato da OpenRouter; con OpenAI e' stimato dal listino di
`gpt-4o-mini`, per gli altri modelli risulta "non disponibile".

**OpenRouter.** Ogni richiesta impone `zdr: true` e `data_collection: "deny"`:
se nessun fornitore rispetta i requisiti la chiamata fallisce, senza ripieghi.
Prima di usarlo con dati reali, nell'account OpenRouter
([Privacy](https://openrouter.ai/settings/privacy)):

1. imporre Zero Data Retention per i modelli usati e scegliere **ZDR only**
   invece di **Allow Safety Retention**;
2. limitare i fornitori ammessi a quelli approvati (allowlist);
3. verificare che la registrazione di prompt e risposte sia spenta;
4. mettere un limite di spesa sulla chiave.

---

## Login con Google

L'accesso con Google usa un client OAuth **proprio di Anthera** (nessun
servizio intermedio): il browser va a Google, Google torna al nostro dominio,
il backend verifica l'identita' e apre la stessa sessione del login con
email e password. Nessuno script Google viene caricato nelle pagine.

- Senza `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` il pulsante "Continua con
  Google" **non compare** e il login con email e password funziona come sempre.
- Email gia' registrata: l'account viene collegato a Google e si entra.
- Email nuova: viene creata una nuova azienda con l'utente come
  amministratore (stessa logica della registrazione con email e password;
  il nome azienda si cambia poi dalle impostazioni).
- Google deve aver verificato l'email, altrimenti l'accesso e' rifiutato.

### Redirect URI da registrare

| Ambiente | Redirect URI (copiala esattamente) |
|----------|------------------------------------|
| Produzione Render | `https://powerleave-web.onrender.com/api/auth/google/callback` |
| Locale (Docker o senza Docker) | `http://localhost:8001/api/auth/google/callback` |
| Futuro sottodominio | `https://powerleave.antherasystems.com/api/auth/google/callback` |

La redirect URI e' sempre `PUBLIC_APP_URL` + `/api/auth/google/callback`
(sul dominio del **frontend**: il rewrite `/api/*` la inoltra al backend, cosi'
il cookie di sessione resta di prima parte). Se `PUBLIC_APP_URL` e' vuota si
usa l'origine della richiesta, che in locale e' il backend su `localhost:8001`.

### Passi in Google Cloud Console (una volta sola)

1. Vai su https://console.cloud.google.com/ con l'account Google di Anthera.
2. In alto: **Seleziona progetto → Nuovo progetto**, nome ad esempio
   `PowerLeave`, poi **Crea** e selezionalo.
3. Menu **API e servizi → Schermata consenso OAuth** (in alcune console:
   **Google Auth Platform → Branding**):
   - tipo utente **Esterno**;
   - nome app `PowerLeave`, email di assistenza, logo facoltativo
     (`frontend/public/brand/icon-512.png`);
   - domini autorizzati: `onrender.com` (e in futuro `antherasystems.com`);
   - scope: `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`
     (sono scope di base, non richiedono verifica di Google);
   - finche' l'app e' in modalita' **Test** possono entrare solo gli utenti
     aggiunti in **Utenti di test**; per aprirla a tutti premi **Pubblica app**.
4. Menu **API e servizi → Credenziali → Crea credenziali → ID client OAuth**:
   - tipo di applicazione **Applicazione web**, nome `PowerLeave web`;
   - **Origini JavaScript autorizzate**: puoi lasciarle vuote (non usiamo
     script Google nel browser);
   - **URI di reindirizzamento autorizzati**: incolla la redirect URI di
     produzione della tabella sopra (e, se vuoi provare in locale, anche
     quella locale);
   - **Crea**: Google mostra **ID client** e **Client secret**. Copiali
     direttamente nel password manager, non in chat o email.
5. Su Render, **powerleave-api → Environment**: imposta `GOOGLE_CLIENT_ID`,
   `GOOGLE_CLIENT_SECRET` e `PUBLIC_APP_URL`
   (`https://powerleave-web.onrender.com`), poi **Save**: il backend si riavvia.
   Le variabili `sync: false` aggiunte dopo la creazione del Blueprint vanno
   inserite qui a mano.
6. Verifica: apri `https://powerleave-web.onrender.com/api/auth/providers`
   → `"google": true`; nella pagina di accesso compare **Continua con
   Google**; fai login e ricarica la pagina: devi restare connesso.

### Aggiungere il sottodominio powerleave.antherasystems.com (in futuro)

1. Collega il dominio al servizio `powerleave-web` (Render → Settings →
   Custom Domains) e attendi il certificato.
2. In Google Cloud Console aggiungi la redirect URI
   `https://powerleave.antherasystems.com/api/auth/google/callback` (tieni
   anche quella `onrender.com` finche' serve) e il dominio autorizzato
   `antherasystems.com`.
3. Su Render aggiorna `PUBLIC_APP_URL` e `CORS_ORIGINS` del backend e
   `REACT_APP_BACKEND_URL` del frontend al nuovo indirizzo, poi rifai il
   deploy del frontend.

### Messaggi d'errore

Se qualcosa va storto si torna alla pagina di accesso con un messaggio:
consenso negato, email non verificata da Google, account disabilitato, email
gia' collegata a un altro account Google, richiesta scaduta, verifica non
riuscita. Nell'URL c'e' solo un codice d'errore, mai token.

---

## Email

PowerLeave invia le email con l'API HTTPS di **SendGrid** (Twilio).

| Quando | A chi |
|--------|-------|
| Un amministratore invita un membro | all'invitato: link di accesso e password temporanea |
| Un dipendente crea una richiesta | agli altri amministratori della sua azienda |
| Una richiesta viene approvata o rifiutata | al dipendente |
| Qualcuno chiede di reimpostare la password | al titolare dell'account, se esiste |

- Servono **entrambe** `SENDGRID_API_KEY` ed `EMAIL_FROM`. Se ne manca una non
  parte nessuna email, l'app funziona come sempre e lo dichiara: dopo l'invito
  mostra la password temporanea da comunicare a mano.
- Un errore di SendGrid non blocca mai inviti, richieste o approvazioni.
  L'amministratore lo vede nella finestra di invito, in un avviso in dashboard
  e in **Impostazioni -> Email**, con il motivo.
- "Inviata" significa accettata da SendGrid, non necessariamente recapitata.
- Le note delle richieste non vengono scritte nelle email (possono contenere
  dati sanitari). Agli utenti demo `@demo.it` non si scrive mai.
- Il recupero password funziona solo con l'email attiva (vedi sotto).

### Password dimenticata

Dalla pagina di accesso, **Password dimenticata?** invia un link valido **30
minuti** e utilizzabile **una sola volta**; vale solo l'ultimo richiesto.

- La risposta e' sempre la stessa, che l'indirizzo sia registrato o no.
- Nel database c'e' solo l'hash del token, eliminato dopo un giorno.
- Al cambio della password si chiudono tutte le sessioni aperte.
- Limiti: 5 richieste al minuto per IP e 3 email all'ora per account.
- Se l'invio email non e' configurato la pagina lo dice e non promette nulla:
  bisogna rivolgersi al proprio amministratore.
- Chi e' entrato con Google puo' usarlo per aggiungere anche una password.

### Attivazione: 1. account SendGrid

1. Registrati su https://signup.sendgrid.com/ con un'email Anthera e attiva la
   verifica in due passaggi.
2. **Costo:** a dicembre 2026 SendGrid non offre un piano gratuito permanente:
   60 giorni di prova con 100 email al giorno, poi piani da 19,95 $ al mese.
   Controlla https://www.twilio.com/en-us/products/email-api/pricing prima di
   scegliere. Finita la prova senza un piano gli invii vengono rifiutati, e
   l'app lo mostra.

### 2. Autenticare il dominio antherasystems.com

Cosi' le email partono firmate dal dominio (SPF e DKIM) e finiscono meno in spam.

**Su SendGrid:** *Settings -> Sender Authentication -> Domain Authentication ->
Get Started*. Come provider DNS scegli "Other host", dominio
`antherasystems.com`, lascia attivo **Automated Security**. SendGrid mostra tre
record CNAME e un TXT. Tieni aperta la pagina.

**Su Aruba** (i name server del dominio sono quelli Aruba, quindi i record vanno
messi li'): https://admin.aruba.it -> pannello di controllo del dominio ->
**Dominio -> Gestione DNS e Name Server -> Aggiungi record**. Per ognuno dei tre:
tipo **CNAME**, compila i due campi, TTL proposto, **Aggiungi**.

| Nome host (Aruba) | Nome CNAME (Aruba) = valore mostrato da SendGrid |
|-------------------|--------------------------------------------------|
| `em` seguito da un numero, es. `em1234` | termina con `sendgrid.net` |
| `s1._domainkey` | termina con `sendgrid.net` |
| `s2._domainkey` | termina con `sendgrid.net` |

I nomi e i valori esatti sono quelli della tua pagina SendGrid: copiali da li'.

- In "Nome host" scrivi solo la parte **prima** di `.antherasystems.com`. Dopo il
  salvataggio controlla nell'elenco che il nome non finisca con il dominio
  ripetuto due volte.
- **Non aggiungere il TXT `_dmarc`**: il dominio ne ha gia' uno
  (`v=DMARC1; p=none; ...`) e due record DMARC si annullano a vicenda.
- **Non modificare il TXT SPF** (`v=spf1 include:_spf.aruba.it ~all`) ne' i record
  MX: servono alla posta Aruba. L'SPF di SendGrid passa dal CNAME `em...`.
- Se Aruba rifiutasse il trattino basso di `_domainkey`, rifai la procedura su
  SendGrid disattivando *Automated Security*: chiedera' record TXT e MX.

Attendi la propagazione (da pochi minuti a un giorno o piu') e su SendGrid premi
**Verify**: tutti i record devono risultare validi.

*Alternativa rapida per una prova:* *Sender Authentication -> Single Sender
Verification* verifica un solo indirizzo con un clic su un'email, senza toccare i
DNS. La consegna e' meno affidabile: per l'uso reale autentica il dominio.

### 3. Creare la chiave API

*Settings -> API Keys -> Create API Key*: nome `powerleave-produzione`, tipo
**Custom Access**, abilita solo **Mail Send**. La chiave viene mostrata **una sola
volta**: copiala nel password manager, mai in chat, email o nel repo.

### 4. Impostarla su Render

*powerleave-api -> Environment*, aggiungi a mano (un Blueprint gia' creato non
chiede le variabili nuove) e poi **Save**:

| Variabile | Valore |
|-----------|--------|
| `SENDGRID_API_KEY` | la chiave del passo 3 |
| `EMAIL_FROM` | un indirizzo del dominio autenticato, es. `PowerLeave <noreply@antherasystems.com>` |
| `PUBLIC_APP_URL` | `https://powerleave-web.onrender.com` (senza slash finale), se non c'e' gia' |

`SENDGRID_FROM_EMAIL` non e' piu' usata: se l'avevi impostata puoi toglierla.

### 5. Verificare l'invio

1. **Impostazioni -> Email**: deve dire **Attivo** e mostrare il mittente.
2. **Team -> Invita Membro** con un tuo secondo indirizzo: la finestra deve dire
   **"Invito inviato a ..."**. Controlla casella e spam e prova link e password.
3. In Gmail, *Mostra originale* sul messaggio: SPF, DKIM e DMARC devono essere
   `PASS`.
4. Dal nuovo account crea una richiesta e approvala da amministratore: arrivano
   le altre due email.
5. Se qualcosa non parte, il motivo e' in **Impostazioni -> Email**. Per le email
   accettate ma non arrivate guarda *Activity* su SendGrid.

---

## Credenziali Demo

Al primo avvio vengono creati automaticamente degli utenti demo:

| Email | Password | Ruolo |
|-------|----------|-------|
| admin@demo.it | impostata via `DEMO_PASSWORD` | Admin |
| mario@demo.it | impostata via `DEMO_PASSWORD` | User |
| anna@demo.it | impostata via `DEMO_PASSWORD` | User |
| luigi@demo.it | impostata via `DEMO_PASSWORD` | User |

> La password demo **non** e' scritta in chiaro in nessun file del repo.
> Impostala in `.env` con `DEMO_PASSWORD`. Se la variabile e' vuota, al primo
> avvio ne viene generata una casuale e stampata **una sola volta** nel log
> del backend. In produzione disabilita gli utenti demo con
> `SEED_DEMO_USERS=false`.

---

## Testing

La maggior parte dei test e' di integrazione: chiamano via HTTP un backend
**gia' avviato** (di default `http://localhost:8001`) e usano gli utenti demo.
`test_italian_holidays.py`, `test_rate_limit.py`, `test_google_oauth.py`
(login con Google contro un provider simulato) e `test_email.py` (email contro un
SendGrid simulato) sono test unitari e non
richiedono ne' backend ne' MongoDB ne' credenziali Google.

```bash
cd backend
source venv/bin/activate
pip install pytest requests        # se non gia' installati

# Stessa DEMO_PASSWORD usata per avviare il backend
export DEMO_PASSWORD="<la tua DEMO_PASSWORD del file .env>"
pytest tests/ -v

# Risultato atteso: tutti i test passati
```

Per puntare a un altro backend imposta `REACT_APP_BACKEND_URL`. Non lanciare
i test contro un ambiente con dati reali: creano e cancellano richieste.
Il login e' limitato a 10 tentativi al minuto per IP: se rilanci la suite
molte volte di fila puoi ricevere `429 Too Many Requests`, basta attendere
un minuto.

---

## Deploy su Render

Il repo contiene `render.yaml` (Blueprint di Render): backend e frontend
vengono creati con un clic sul **piano gratuito**. Il database e' su
**MongoDB Atlas** (piano M0 gratuito), perche' Render non offre MongoDB.
Costo: 0 euro, con i limiti dei piani free (vedi in fondo).

```
browser ──> powerleave-web (sito statico)  ──/api/*──> powerleave-api (Docker)  ──> MongoDB Atlas
            https://powerleave-web.onrender.com        https://powerleave-api.onrender.com
```

Il frontend chiama `/api` **sul proprio indirizzo** e Render inoltra al
backend. Cosi' il cookie di sessione e' "di prima parte" e il login
funziona anche su Safari/iPhone, che blocca i cookie tra domini diversi.

> In questa guida compaiono solo i **nomi** delle variabili. I valori
> (password, chiavi) vanno solo nella dashboard e nel tuo password manager:
> mai in chat, email, issue o nel repo.

### 1. MongoDB Atlas (database, gratis)

1. Crea un account su https://www.mongodb.com/cloud/atlas/register
2. **Create** → scegli il piano **M0 (Free)**, provider AWS, regione
   **Frankfurt (eu-central-1)**, la piu' vicina al backend.
3. **Database Access** → *Add New Database User*: metodo password, ruolo
   *Read and write to any database*. Genera una password **solo lettere e
   numeri** (i simboli andrebbero codificati nell'URL) e salvala nel tuo
   password manager.
4. **Network Access** → *Add IP Address* → `0.0.0.0/0`. Il piano free di
   Render non ha IP in uscita fissi; la protezione e' la password lunga.
5. **Connect** → *Drivers* → copia la stringa `mongodb+srv://...`.
   Sostituisci `<db_password>` con la password del punto 3 e aggiungi il
   nome del database prima del `?`:
   `mongodb+srv://<utente>:<password>@<cluster>.mongodb.net/powerleave?retryWrites=true&w=majority`
   Questa stringa completa sara' il valore di `MONGO_URL`.

### 2. Genera la chiave segreta (sul tuo computer)

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Il risultato e' il valore di `SECRET_KEY`. Salvalo nel password manager.

### 3. Render: account e Blueprint

1. Crea un account su https://dashboard.render.com/register con
   **Sign up with GitHub**.
2. Quando GitHub chiede i permessi, concedi l'accesso **solo** al repository
   `AngeloAng94/PowerLeave-Enhanced-Ed`.
3. Dashboard → **New +** → **Blueprint** → scegli il repository, branch
   `main`. Render legge `render.yaml` e mostra due servizi:
   `powerleave-api` e `powerleave-web`, entrambi *Free*.
4. Render chiede i valori delle variabili segnate `sync: false`. Inseriscili
   cosi':

**powerleave-api** (backend)

| Variabile | Valore da inserire |
|-----------|--------------------|
| `MONGO_URL` | la stringa di Atlas del passo 1.5 |
| `DB_NAME` | `powerleave` |
| `SECRET_KEY` | la chiave del passo 2 |
| `CORS_ORIGINS` | `https://powerleave-web.onrender.com` |
| `SEED_DEMO_USERS` | `false` |
| `DEMO_PASSWORD` | lascia vuoto (serve solo con `SEED_DEMO_USERS=true`) |
| `OPENAI_API_KEY` | facoltativa: chiave OpenAI per il riepilogo mensile (altre variabili in "Configurazione IA") |
| `SENDGRID_API_KEY` | facoltativa: chiave SendGrid (vedi "Email") |
| `EMAIL_FROM` | facoltativa: mittente verificato su SendGrid (vedi "Email") |
| `REDIS_URL` | facoltativa: lascia vuoto (vedi "Rate limit sul login") |
| `PUBLIC_APP_URL` | `https://powerleave-web.onrender.com` (redirect URI di Google, ritorno all'app, link e logo nelle email) |
| `GOOGLE_CLIENT_ID` | facoltativa: Client ID Google (vedi "Login con Google") |
| `GOOGLE_CLIENT_SECRET` | facoltativa: Client secret Google (vedi "Login con Google") |

`WEB_CONCURRENCY=2` e `RATE_LIMIT_PROXY_HOPS=1` sono gia' impostate dal
Blueprint.

**powerleave-web** (frontend)

| Variabile | Valore da inserire |
|-----------|--------------------|
| `REACT_APP_BACKEND_URL` | `https://powerleave-web.onrender.com` (l'indirizzo del frontend stesso, non quello del backend) |

5. **Apply**. La prima build del backend richiede qualche minuto; segui i
   log in *powerleave-api → Logs*.

### 4. Controlla gli indirizzi assegnati

Render usa il nome del servizio come indirizzo **se e' libero**. Apri i due
servizi e leggi l'URL in alto:

- Se il backend **non** e' `https://powerleave-api.onrender.com`: correggi
  la destinazione della regola in `render.yaml` (sezione `routes`) con una
  PR, oppure in *powerleave-web → Redirects/Rewrites*.
- Se il frontend **non** e' `https://powerleave-web.onrender.com`: aggiorna
  `CORS_ORIGINS` (*powerleave-api → Environment*, salva: il backend si
  riavvia) e `REACT_APP_BACKEND_URL` (*powerleave-web → Environment*, poi
  *Manual Deploy → Clear build cache & deploy*, perche' il valore entra
  nel bundle al momento della build).

Le variabili `sync: false` si cambiano sempre dalla dashboard: un nuovo
sync del Blueprint non le sovrascrive.

### 5. Verifica il primo deploy

1. `https://powerleave-api.onrender.com/api/health` → `{"status":"healthy",...}`.
   Dopo 15 minuti senza traffico il servizio free si spegne: la prima
   richiesta impiega circa un minuto.
2. `https://powerleave-web.onrender.com/api/health` → la **stessa**
   risposta: il rewrite verso il backend funziona.
3. Apri `https://powerleave-web.onrender.com` → **Registrati** con la tua
   email: crei la tua azienda e diventi admin (in produzione non ci sono
   utenti demo).
4. Ricarica la pagina: devi restare connesso (il cookie di sessione
   funziona). Prova anche da iPhone/Safari.
5. Crea una richiesta di ferie, approvala, controlla calendario e
   statistiche; nel calendario devono esserci le festivita' dell'anno
   corrente e del prossimo.
6. **Rate limit** (verifica di `RATE_LIMIT_PROXY_HOPS`): dal computer
   sbaglia la password una decina di volte di fila, poi inserisci quella
   giusta: per circa un minuto non entri (compare un errore). Nello stesso
   minuto, da un'altra rete (telefono in 4G/5G, Wi-Fi spento) il login deve
   funzionare. Se invece anche dal telefono sei bloccato, il backend non
   vede l'IP reale: prova `RATE_LIMIT_PROXY_HOPS=2` e ripeti il test.

### Limiti del piano gratuito e quando passare a pagamento

- Backend free: 512 MB di RAM, 0,1 CPU, spegnimento dopo 15 minuti senza
  traffico (risveglio ~1 minuto), 750 ore/mese per workspace.
- Atlas M0: 512 MB di dati, risorse condivise.
- Per clienti veri conviene almeno il piano a pagamento piu' basso del
  backend (niente spegnimento): verifica il prezzo attuale su
  https://render.com/pricing prima di attivarlo.
- Dominio personalizzato (es. `app.tuodominio.it`): facoltativo, si
  aggiunge da *Settings → Custom Domains*; ricordati di aggiornare
  `CORS_ORIGINS` e `REACT_APP_BACKEND_URL`.

Ogni merge su `main` avvia automaticamente un nuovo deploy di entrambi i
servizi.

### Altri provider

L'immagine Docker del backend funziona su qualsiasi servizio container
(Railway, Fly.io, Google Cloud Run, Azure Container Apps, AWS ECS):
imposta le stesse variabili d'ambiente. Il frontend e' una build statica
(`yarn build`) servibile da qualsiasi CDN.

---

## Documentazione API

La documentazione OpenAPI è disponibile su:
- **Swagger UI**: `http://localhost:8001/docs`
- **ReDoc**: `http://localhost:8001/redoc`

### Endpoint IA

| Endpoint | Metodo | Descrizione |
|----------|--------|-------------|
| `/api/ai/settings` | GET, PUT | Stato, uso, registro e attivazione per azienda (admin) |
| `/api/ai/suggest-leave-type` | POST | Suggerisce tipo assenza (regole locali) |
| `/api/ai/team-insights` | GET | Insights team (admin) |
| `/api/ai/monthly-report/{year}/{month}` | POST | Genera il riepilogo del mese (admin) |

---

## Documentazione Tecnica

Per dettagli sull'architettura, debito tecnico e roadmap di sviluppo, consulta:
- [`AUDIT_TECNICO_POWERLEAVE_v2.md`](./AUDIT_TECNICO_POWERLEAVE_v2.md)

Per documentazione commerciale:
- [`memory/PITCH_POWERLEAVE.md`](./memory/PITCH_POWERLEAVE.md)
- [`memory/MANUALE_UTENTE.md`](./memory/MANUALE_UTENTE.md)
- [`memory/MANUALE_ADMIN.md`](./memory/MANUALE_ADMIN.md)

---

## License

MIT License - vedi [LICENSE](./LICENSE) per dettagli.

---

**Powered by [Anthera](https://antherasystems.com) — Empowering Intelligent Systems**
