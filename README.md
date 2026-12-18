# Ballpen Factory — Smart Manufacturing System (v4.0)

Educational ballpoint-pen factory simulation built with Python/Flask and a browser HMI.

## Features
- Production flow for barrel, cap, ink refill and tip; component QC, assembly, final inspection and packaging.
- Good/defective product register, defect categories, serial numbers and component genealogy.
- Simulated machine failures, CMMS work orders and repair workflow.
- MES-style production records, E10 states and educational OEE estimates.
- Optional InfluxDB/Grafana telemetry stack.
- Guest, Operator and Admin roles; self-registration creates Guest accounts by default.

## Run locally (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.app
```
Open `http://127.0.0.1:5000`.

## Demo accounts
- Admin: `admin` / `Factory2026!`
- Operator: `operator` / `Operator2026!`

These are development defaults only. Set a unique `FACTORY_SECRET_KEY` and new passwords in a local `.env` before deployment. Never commit `.env`, `factory.db`, passwords or tokens.

## Tests
```powershell
python -m unittest discover -s tests -v
```

## Optional InfluxDB and Grafana
Start Docker Desktop, then run `docker compose up -d`. Configure `INFLUX_ENABLED=true` in the environment before launching Flask if telemetry writes are desired. See the course project docs and `DEPLOYMENT_CHECKLIST.md` for setup notes.

## Project limitations
This is an educational software simulation, not a physical PLC/SCADA installation. Product quality decisions are simulated. The OpenCV feature-analysis demo is not a trained or validated AI model. OEE figures are estimates and require a production calendar, ideal cycle time and formal downtime accounting for industrial use.

## Portfolio
The static project portfolio is in `portfolio/index.html`. It can be published with GitHub Pages. GitHub Pages hosts only this static page; the Flask application needs a separate Python-capable host.
