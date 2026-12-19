# Windows v7 release verification

- Python 3.14: 50 automated tests, including all five native Windows Job/TCP ownership tests, passed.
- The offline dashboard smoke used separate temporary SQLite storage. It opened the 1024×576-target layout, displayed only the three current-interval fixtures, rendered a summary, and closed through the normal handler.
- The installed local qwen3:1.7b processed all 12 test fixtures; both ranking checks passed with no automatic flags. The original v6 run flagged five scenarios. This does not guarantee real-world accuracy.
- Time was 76.8 seconds for 12 fictional cases on one run; not a peak RAM measurement or a throughput guarantee.
- No live Gmail run, database migration, authorization change, internet model download, or source publication was performed.

## Reproduce the checks

- `py -3.14 -B -W error::ResourceWarning -m unittest discover -v`
- `py -3.14 -B smoke_dashboard.py` opens a synthetic dashboard with a temporary database and closes it automatically.
- After closing any live app window, `py -3.14 -B quality_check.py --run` evaluates 12 fictional emails using the already installed local model. Run without `--run` for the mock self-check. Retain reports locally.

Neither unit tests nor the dashboard smoke opens Gmail or requires account credentials.
