# Production Log Investigation System

An **AI-powered production log analysis platform** with anomaly detection, event correlation, LangGraph agent, and LLM-based root cause analysis.

## Architecture

```
Production Logs → Parse/Clean/Normalize → Feature Extraction
                                               ↓
                              Anomaly Detection (Isolation Forest) + Embeddings (MiniLM)
                                               ↓
                                      Event Correlation
                                               ↓
                                 Historical Incident Search (ChromaDB)
                                               ↓
                                       LangGraph Agent
                                               ↓
                              LLM Reasoning → Root Cause Analysis
                                               ↓
                                 MongoDB + React Dashboard
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend API | FastAPI + Uvicorn |
| ML / Anomaly | Scikit-learn (Isolation Forest) |
| Embeddings | sentence-transformers (MiniLM-L6-v2) |
| Vector Store | ChromaDB |
| AI Agent | LangGraph + LangChain |
| LLM | OpenAI GPT-4o (configurable) |
| Database | MongoDB (async via Motor) |
| Frontend | React + Vite + Recharts |
| Containerization | Docker + Docker Compose |

## Quick Start

### Option 1: Docker (Recommended)

```bash
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY

docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

---

### Option 2: Local Development

#### Backend

```bash
cd backend
pip install -r requirements.txt

# Copy and configure environment
cp ../.env.example ../.env
# Edit .env: add OPENAI_API_KEY, set MONGODB_URL

uvicorn main:app --reload --port 8000
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
# Visit http://localhost:5173
```

#### MongoDB

```bash
# Using Docker for MongoDB only:
docker run -d -p 27017:27017 --name mongo mongo:7
```

---

## Generate Sample Logs

```bash
python generate_sample_logs.py
# Creates sample_logs/production_sample.log with ~2000 lines
# Includes normal traffic + anomaly burst + stack traces
```

Then upload via the UI → **Upload Logs** page.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | **Required** for LLM reasoning |
| `LLM_MODEL` | `gpt-4o` | OpenAI model name |
| `MONGODB_URL` | `mongodb://localhost:27017` | MongoDB connection |
| `MONGODB_DB_NAME` | `production_logs` | Database name |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | ChromaDB storage path |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence transformer model |
| `ANOMALY_CONTAMINATION` | `0.05` | Isolation Forest contamination |
| `CORRELATION_WINDOW_SECONDS` | `60` | Time window for event correlation |

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/upload` | Upload log file |
| `GET` | `/api/sessions` | List all sessions |
| `GET` | `/api/sessions/{id}` | Session detail |
| `DELETE` | `/api/sessions/{id}` | Delete session |
| `GET` | `/api/logs?session_id=` | Paginated logs |
| `GET` | `/api/logs/anomalies?session_id=` | Anomalous entries |
| `GET` | `/api/incidents?session_id=` | Incident groups |
| `GET` | `/api/reports` | RCA reports |
| `GET` | `/api/reports/{id}` | Report detail |
| `GET` | `/api/stats` | Dashboard stats |
| `WS` | `/ws/progress/{session_id}` | Real-time progress |
| `GET` | `/docs` | Interactive API docs |

---

## Supported Log Formats

- **JSON**: `{"timestamp":"...","level":"ERROR","message":"..."}`
- **Syslog**: `Oct 14 12:00:00 hostname service: message`
- **Standard**: `2024-01-01T12:00:00 [ERROR] service - message`
- **Apache/Nginx**: `127.0.0.1 - - [14/Oct/2024] "GET /" 500 1234`
- **Generic text**: Auto-extracted fields via regex

---

## Project Structure

```
├── backend/
│   ├── main.py              # FastAPI app
│   ├── config.py            # Settings (pydantic)
│   ├── api/
│   │   ├── ingestion.py     # Upload + session routes
│   │   ├── logs.py          # Log/incident/report queries
│   │   └── websocket.py     # Real-time progress WS
│   ├── processing/
│   │   └── parser.py        # Multi-format log parser
│   ├── ml/
│   │   ├── anomaly.py       # Isolation Forest
│   │   └── embeddings.py    # MiniLM sentence encoder
│   ├── correlation/
│   │   └── correlator.py    # Time-window + DBSCAN clustering
│   ├── vector_store/
│   │   └── chroma_store.py  # ChromaDB interface
│   ├── agent/
│   │   └── rca_agent.py     # LangGraph 5-node agent
│   ├── reports/
│   │   └── pipeline.py      # Full analysis orchestrator
│   └── db/
│       ├── database.py      # Motor async MongoDB
│       └── models.py        # Pydantic data models
├── frontend/
│   └── src/
│       ├── pages/           # Dashboard, Upload, Logs, Anomalies, Incidents, Reports
│       ├── components/      # Sidebar, UI primitives
│       └── api/client.js    # Axios + WebSocket
├── docker-compose.yml
├── generate_sample_logs.py  # Test data generator
└── .env.example
```
