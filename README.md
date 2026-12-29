# ServeHub: volunteer and attendance operations for a multi-campus church

**Live demo:** https://servehub-cn8t.onrender.com  
<sub>Hosted on Render's free plan: the first visit after a quiet spell can take up to a minute to wake up, and demo data resets on each restart.</sub>

ServeHub is a small full-stack web app for the weekend operations work of a church with several campuses:

- **Dashboard:** in-person and online attendance, the week-over-week change, an 8-week trend chart, and how many volunteer shifts are filled on each team.
- **Schedule:** open shifts for the next two weekends. You fill a shift with one click, and you can only pick volunteers from the right campus and team who aren't already serving in that service.
- **Volunteers:** a searchable directory with campus and team filters, plus an "Add volunteer" form that checks its input.
- **Attendance:** a form for recording weekend counts. Saving again for the same date and campus updates the record instead of making a duplicate.
- **Find Your Team:** a 5-question quiz for new volunteers. The server scores the answers, suggests their top 3 teams with the reasons and open shifts, and lets them join a team in one step.
- **Campus Ready:** a Sunday-morning checklist each campus ticks off (doors, kids rooms, sound check, coffee, parking). Problems need a short note. An HQ view shows every campus as Ready, In progress, Problem or Not started, and refreshes itself every 15 seconds.
- **Campus Status:** whether each campus is Open, Delayed, Closed or Online only this Sunday, with a message for the public and a full change history. Live severe-weather alerts for each campus city come from the free US National Weather Service.

A campus picker in the menu filters every page, and the app remembers your choice between visits.

![ServeHub dashboard showing weekend attendance, an 8-week trend chart, and volunteer shifts filled by team](docs/dashboard.png)

## Tech

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3, Flask, SQLite | A small JSON API with an app factory, so tests are easy to write |
| Front end | Plain HTML, CSS and JavaScript modules | No build step; it shows a solid grasp of the DOM, `fetch` and state handling |
| Charts | Hand-drawn SVG | No third-party library or CDN |
| Tests | pytest | 63 tests covering business rules, input checks, and weather-service failures |

### Front-end details worth pointing out

- **Accessibility:** a skip link, `aria-current` in the nav, `aria-live` toasts, labelled progress bars, native `<dialog>` for modals, visible focus rings, and keyboard support throughout.
- **Responsive layout and reduced motion:** CSS Grid, a sidebar that becomes a top menu on small screens, and `prefers-reduced-motion`.
- **Safe rendering:** every piece of data is HTML-escaped before it goes into the page.
- **Error handling:** server-side errors appear right on the form, and buttons are disabled while a request is in flight.

### Business rules the API enforces

- A volunteer can only fill a shift on their own campus and team.
- No one can be double-booked in the same service, and an inactive volunteer can't be scheduled.
- Volunteer emails must be unique.
- Attendance counts can't be negative or dated in the future, and saving them updates the existing record for that campus and date.

### Code layout

The code is split into layers, so each file has one job:

```
servehub/
  app.py              builds the app and plugs everything in
  helpers.py          shared tools: errors, dates, reading the request
  db/
    connection.py     opens and closes the SQLite database
    schema.py         every table, in one place
    seed.py           demo data for a fresh database
  routes/             the endpoints, one Flask Blueprint per area
    pages.py  lookups.py  dashboard.py  volunteers.py  shifts.py  attendance.py
    matcher.py        Find Your Team
    checklist.py      Campus Ready
    status.py         Campus Status and weather alerts
  templates/index.html
  static/img/             the two church photos on the dashboard (CC0, from StockSnap)
  static/css/styles.css   light theme and animations (respects "reduce motion")
  static/js/app.js        the front end: calls the API and draws each page
```

All data is stored in SQLite (`instance/servehub.sqlite3`). On the free Render plan the server's disk is reset on each deploy or restart, so the live demo goes back to fresh demo data then.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app servehub run --debug
```

Then open http://127.0.0.1:5000. On first run the app creates `instance/servehub.sqlite3` with realistic demo data (3 campuses, about 120 volunteers, 8 weeks of attendance). To start over, delete that file.

Run the tests with:

```bash
python -m pytest -q
```

## Deploy

The live demo runs on [Render](https://render.com)'s free plan. [`render.yaml`](render.yaml) holds the whole setup: install `requirements.txt`, start the app with gunicorn, and check `/api/campuses` for health. Every push to `main` deploys automatically.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/campuses`, `/api/teams` | Lookup lists |
| GET | `/api/dashboard?campus_id=` | KPIs, attendance trend, fill rate by team |
| GET | `/api/volunteers?campus_id=&team_id=&q=` | Search volunteers |
| POST | `/api/volunteers` | Add a volunteer |
| GET | `/api/shifts?campus_id=&status=open\|filled` | Upcoming shifts |
| GET | `/api/shifts/<id>/candidates` | Volunteers eligible for a shift |
| POST | `/api/shifts/<id>/assign`, `/unassign` | Fill or clear a shift |
| POST | `/api/attendance` | Record weekend attendance (creates or updates) |
| GET | `/api/matcher/questions` | Quiz questions (scoring stays on the server) |
| POST | `/api/matcher/results` | Score answers and return the top teams |
| GET | `/api/checklist/overview` | Every campus's readiness for the coming Sunday |
| GET | `/api/checklist/<campus_id>` | One campus's checklist |
| POST | `/api/checklist/<campus_id>/items/<item_id>` | Mark an item done, report a problem, or undo |
| GET | `/api/status` | Every campus's open/closed status, with weather alerts |
| GET | `/api/status/<campus_id>/history` | Every status change for a campus this Sunday |
| POST | `/api/status/<campus_id>` | Publish a new status |

## Ideas for next steps

- Sign-in with roles (campus pastor, team lead, volunteer)
- Email or SMS reminders before a volunteer's shift, and alerts to HQ when a campus reports a problem or closes
- Export attendance to CSV for finance and reporting
- Kids check-in with printed name-tag labels
