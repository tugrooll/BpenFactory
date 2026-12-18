# Before publishing / submitting

- [ ] Replace `APP_URL_PLACEHOLDER` and `REPOSITORY_URL_PLACEHOLDER` in `portfolio/index.html`.
- [ ] Create a GitHub repository and push the source code. Never commit `.env`, `factory.db`, passwords or tokens.
- [ ] Host the Flask backend on a Python-capable service with persistent storage for SQLite, or move production records to a managed database.
- [ ] Set environment variables/secrets on the host. Change all demo InfluxDB/Grafana credentials.
- [ ] Host the portfolio page (for example GitHub Pages) and link to the deployed Flask app and repository.
- [ ] Run tests in the final environment and capture the terminal output.
- [ ] Capture screenshots of production, rejection, failure, maintenance, genealogy, analytics and Grafana.
- [ ] Add author name, student number if required by the university, course/module details and date to the report.
- [ ] Export the final PDF report and submit it with the hosted project/portfolio link as specified by the course page.

Git first publication:

```bash
git init
git add .
git commit -m "Initial Ballpen Factory project"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/ballpen-factory.git
git push -u origin main
```

GitHub Pages can host the static `portfolio/` page, but it cannot run the Python Flask backend. The backend needs a Python-capable host. A local `127.0.0.1` address is not publicly accessible.
