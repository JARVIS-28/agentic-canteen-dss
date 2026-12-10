# 🍱 Canteen IQ: Agentic Decision Support System (DSS)

> **Optimizing Institutional Canteen Inventory via Multi-Agent Systems & Context-Aware Signals.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Framework: LangGraph](https://img.shields.io/badge/Framework-LangGraph-orange.svg)](https://github.com/langchain-ai/langgraph)

**Canteen IQ** is a context-aware Multi-Agent System (MAS) designed to solve the "Small-Data" inventory problem in institutional canteens. By orchestrating specialized AI agents, the system bridges the gap between historical sales patterns and unstructured campus signals (Academic Calendars, Weather, and Exams).

---

## Research and evaluation status

The repository includes a synthetic, seeded simulation for comparing inventory
policies under stated demand assumptions. Its output is simulation evidence,
not observed canteen performance, a deployed-model accuracy claim, or a
production impact estimate. In particular, results from this simulation must
not be described as measured reductions in waste or stockouts.

The project team reports that the scenario inputs were informed by information
provided by the canteen and recorded manually. The checked-in simulation still
generates a synthetic demand trace; it does not replay those source records.
The source notes and a transformation map are not included, so the relationship
between the manual information and the scenario parameters is not independently
reproducible from this repository.

The simulator supplies the same generated calendar/weather multiplier to the
demand generator and the full MAS policy. This is an idealized contextual-signal
assumption; it does not evaluate real signal extraction or establish field
performance.

The runtime reports whether a recommendation came from a compatible trained
ensemble or from the usual-order fallback. The checked-in model artifacts do
not include the schema required by the current inference contract, so the
application will use the fallback unless a compatible model is trained on
authorized daily canteen sales data. The ensemble's agreement score is
uncalibrated and is not a probability that a forecast is correct.

---

## 🧠 System Architecture
The backend uses **LangGraph** to orchestrate the following stages:

1. **Forecasting:** Uses a schema-checked XGBoost/LightGBM ensemble when compatible
   artifacts and at least seven prior daily sales values are available;
   otherwise, it explicitly uses the usual-order fallback.
2. **Trend analysis:** Combines the application's event calendar with weather
   data and item-category sensitivity rules. External signals can be unavailable
   and should be treated as inputs to a decision aid, not ground-truth demand.
3. **Risk and quantity policy:** Applies perishability, operating-calendar,
   available-cash, and horizon-specific liquidity rules. This is a deterministic
   rule-based gate; it is not an MDP.
4. **Explanation:** Generates operator-facing English/Hinglish text using the
   configured provider when available, with an internal template fallback.

---

## 🛠️ Tech Stack
*   **Frontend:** Next.js 14, TailwindCSS, Framer Motion (Glassmorphic Dashboard).
*   **Backend:** FastAPI (Python), LangGraph, Pydantic.
*   **ML/AI:** XGBoost, LightGBM, Ollama (Llama 3), Tesseract OCR.
*   **Database:** Supabase (PostgreSQL) with real-time subscriptions.

---

## 📦 Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/JARVIS-28/agentic-canteen-dss.git
cd agentic-canteen-dss
```
### 2. Backend Setup
```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```
### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

## 📊 Reproducible checks
Run the backend unit tests:
```bash
cd backend
python -m pytest tests/test_forecasting_agent.py tests/test_training_pipeline.py tests/test_research_simulation.py tests/test_risk_policy.py
```

Run a small synthetic policy simulation (results are not production evidence):
```bash
cd backend
python tests/research_simulation.py --days 120 --seeds 20 --output ml_research/results/research_simulation_summary.json
```

Train a compatible model only when authorized, privacy-reviewed daily point-of-sale
data is available. The CSV must contain `date,category,quantity`, with categories
mapped to the canonical names in the Trend Agent:
```bash
cd backend
python -m ml_training.train_canteen_v2 --data path/to/authorized_daily_sales.csv
```
The training command performs a chronological holdout evaluation and writes the
model artifacts, schema, and metrics to `backend/models/`. No training dataset is
included in this repository.

## 📜 Academic Reference
This project was developed as part of a Final Year Internship at PES University.
* **Internal Guide**: Prof. Pranjali Thakre
* **Center**: CoDMAV (Centre for Data Modelling, Analytics and Visualization)

## 📄 License
Distributed under the MIT License. See LICENSE for more information.
