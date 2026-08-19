# Cineplex showtime checker

This small script checks whether Cineplex showtimes are available for a hardcoded
movie, theatre, and date. It uses Playwright to render the Cineplex page and then
inspects the ticket drawer UI and rendered page content.

Prerequisites

- Python 3.8+
- pip
- Playwright for the current Python environment

Install dependencies

```bash
pip install -r requirements.txt
python -m playwright install
```

Usage

```bash
python cineplex.py
```

The script prints `AVAILABLE` when the configured theatre and date are found, otherwise `NOT AVAILABLE`.

Current behavior

- The theatre, movie, and date are hardcoded in `cineplex.py`.
- The email alert credentials are also hardcoded in the script.
- Debug screenshots are only saved when verbose mode is enabled.
- Scheduled/task-run execution is optimized by using smaller fixed waits and disabling debug screenshot capture by default.

Windows Task Scheduler

To run this script every 30 minutes:

1. Open Task Scheduler.
2. Create a new task.
3. Add a trigger set to repeat every 30 minutes indefinitely.
4. Add an action to start Python with:
   - Program/script: the path to your Python executable
   - Add arguments: `"C:\Users\pavit\Desktop\cineplex tracker\cineplex.py"`
   - Start in: `C:\Users\pavit\Desktop\cineplex tracker`

You can also use a wrapper batch file if you want output redirected to a log file.

Notes

- The script uses Playwright for browser rendering, so the scheduled task must run with
a Python environment that has `playwright` installed.
- If the task is already running, configure Task Scheduler to prevent overlapping runs.
- If you want the script to become configurable via CLI or `.env`, that can be added later.
