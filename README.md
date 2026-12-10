# PowerLeave

**Gestione ferie e permessi per team moderni**

![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green?logo=fastapi)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react)
![MongoDB](https://img.shields.io/badge/MongoDB-6.0-47A248?logo=mongodb)
![CI](https://img.shields.io/badge/CI-passing-brightgreen?logo=github-actions)

---

## Descrizione

PowerLeave è un sistema completo per la gestione delle ferie, permessi e assenze aziendali. Offre una dashboard intuitiva, approvazioni rapide, analytics avanzate con grafici interattivi, AI-powered suggestions e supporto multi-tenant per organizzazioni di qualsiasi dimensione.

---

## Stack Tecnologico

| Layer | Tecnologia | Versione |
|-------|------------|----------|
| Backend | FastAPI (Python) | 3.11 |
| Database | MongoDB | 6.0 |
| Frontend | React | 18.x |
| Grafici | Recharts | 2.x |
| AI | litellm + GPT-4o-mini | - |
| Autenticazione | JWT (HttpOnly Cookie) | - |
| Styling | Tailwind CSS | 3.x |
| CI/CD | GitHub Actions | ✅ |

---

## Funzionalità Principali

- **Richieste Ferie**: Creazione e gestione richieste con validazione date
- **Approvazioni**: Workflow di approvazione/rifiuto per manager
- **Saldi Ferie**: Tracking automatico dei giorni disponibili/usati
- **Calendario**: Visualizzazione mensile delle assenze del team
- **Chiusure Aziendali**: Gestione festività e chiusure con sistema deroghe
- **Bacheca Annunci**: Comunicazioni interne per il team
- **Analytics**: Dashboard con grafici Recharts interattivi
- **Export CSV**: Esportazione report richieste e statistiche
- **AI Suggestions**: Suggerimento automatico tipo assenza basato sulle note (GPT-4o-mini)
- **AI Insights**: Analisi team, conflitti, capacità settimanale
- **AI Monthly Report**: Riepilogo narrativo mensile generato da AI
- **Multi-tenant**: Supporto per più organizzazioni
- **Dark/Light Mode**: Tema personalizzabile

---

## CI/CD Status

✅ **GitHub Actions: Backend + Frontend PASSING**

La pipeline CI verifica:
- Lint Python (ruff)
- Test suite backend (pytest, 36+ test)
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
│   ├── ai_service.py      # AI features (litellm)
│   ├── email_service.py   # Email SendGrid (opzionale)
│   ├── seed.py            # Dati demo
│   ├── routes/            # API endpoints
│   │   ├── auth.py
│   │   ├── leave.py
│   │   ├── team.py
│   │   ├── ai.py          # AI endpoints
│   │   └── ...
│   ├── tests/             # Test suite (36+ test)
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
├── docker-compose.yml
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

## Configurazione AI (Opzionale)

PowerLeave include funzionalità AI opzionali powered by GPT-4o-mini:

| Feature | Descrizione |
|---------|-------------|
| **Suggest Leave Type** | Suggerisce il tipo di assenza basato sulle note |
| **Team Insights** | Analisi conflitti, capacità, dipendenti a rischio |
| **Monthly Report** | Riepilogo narrativo mensile generato da AI |

### Configurazione

**Su piattaforma Emergent:**
```bash
# Automatico - usa EMERGENT_LLM_KEY
```

**Su ambienti esterni (AWS, Azure, Railway, Render, ecc.):**
```bash
# backend/.env
OPENAI_API_KEY=sk-your-openai-api-key
```

**Senza chiave AI:**
Le funzionalità AI vengono disabilitate silenziosamente. Il resto dell'applicazione funziona normalmente.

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

I test sono di integrazione: chiamano via HTTP un backend **gia' avviato**
(di default `http://localhost:8001`) e usano gli utenti demo.

```bash
cd backend
source venv/bin/activate
pip install pytest requests        # se non gia' installati

# Stessa DEMO_PASSWORD usata per avviare il backend
export DEMO_PASSWORD="<la tua DEMO_PASSWORD del file .env>"
pytest tests/ -v

# Risultato atteso: 36 passed
```

Per puntare a un altro backend imposta `REACT_APP_BACKEND_URL`. Non lanciare
i test contro un ambiente con dati reali: creano e cancellano richieste.
Il login e' limitato a 10 tentativi al minuto per IP: se rilanci la suite
molte volte di fila puoi ricevere `429 Too Many Requests`, basta attendere
un minuto.

---

## Deploy

PowerLeave è deployabile su qualsiasi ambiente cloud standard:

| Provider | Supportato |
|----------|------------|
| AWS (ECS, EKS) | ✅ |
| Azure (Container Apps) | ✅ |
| Google Cloud Run | ✅ |
| Railway | ✅ |
| Render | ✅ |
| DigitalOcean App Platform | ✅ |
| Self-hosted (Docker) | ✅ |

### Produzione con Gunicorn

Il Dockerfile backend usa Gunicorn con 4 workers per produzione:

```dockerfile
CMD ["gunicorn", "server:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8001"]
```

---

## Documentazione API

La documentazione OpenAPI è disponibile su:
- **Swagger UI**: `http://localhost:8001/docs`
- **ReDoc**: `http://localhost:8001/redoc`

### Endpoint AI

| Endpoint | Metodo | Descrizione |
|----------|--------|-------------|
| `/api/ai/status` | GET | Verifica se AI è abilitato |
| `/api/ai/suggest-leave-type` | POST | Suggerisce tipo assenza |
| `/api/ai/team-insights` | GET | Insights team (admin) |
| `/api/ai/monthly-report/{year}/{month}` | GET | Report mensile AI (admin) |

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
