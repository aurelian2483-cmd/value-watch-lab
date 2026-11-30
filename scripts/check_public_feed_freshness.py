"""Compare repository and public research snapshots and flag overdue feeds."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = 'https://aurelian2483-cmd.github.io/value-watch-lab/'
FEEDS = {
    'research/nuke-settlement-report.json': timedelta(minutes=90),
    'darts/analysis.json': timedelta(hours=26),
}


def stamp(document):
    value = datetime.fromisoformat(document['generated_at_utc'].replace('Z', '+00:00'))
    if value.utcoffset() != timedelta(0):
        raise ValueError('Expected UTC timestamp')
    return value


def main():
    failed = False
    for name, max_age in FEEDS.items():
        try:
            repository = stamp(json.loads(Path(name).read_text(encoding='utf-8')))
            with urlopen(f'{ROOT}{name}?audit={int(datetime.now(timezone.utc).timestamp())}', timeout=15) as response:
                public = stamp(json.load(response))
            age = datetime.now(timezone.utc) - public
            status = ('invalid_future_timestamp' if age < -timedelta(minutes=5) else
                      'publication_lag' if public < repository else
                      'overdue_refresh' if age > max_age else 'fresh')
            print(json.dumps({'feed': name, 'status': status, 'public_utc': public.isoformat(),
                              'repository_utc': repository.isoformat()}))
        except (OSError, ValueError, KeyError, TypeError) as error:
            status = 'feed_unavailable'
            print(json.dumps({'feed': name, 'status': status, 'error_type': type(error).__name__}))
        failed |= status != 'fresh'
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
