"""Compare NFL finals on the frozen team's identity and scheduled kickoff."""
import csv
import gzip
import hashlib
import io
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

NFLVERSE = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?dates='
EASTERN = ZoneInfo('America/New_York')
ALIASES = {'LAR':'LA', 'WSH':'WAS'}


def fetch(url):
    with urlopen(url,timeout=15) as response:
        raw = response.read(8_000_001)
    if len(raw)>8_000_000:
        raise ValueError('Oversized result source')
    return raw, {'url':url,'sha256':hashlib.sha256(raw).hexdigest(),
                 'observed_at_utc':datetime.now(timezone.utc).isoformat()}


def score(fields):
    return tuple(int(field) for field in fields) if all(
        isinstance(field,str) and field.isdecimal() and len(field)<=3 for field in fields
    ) else None


def espn_index(document):
    result = defaultdict(list)
    for event in document.get('events',[]):
        for game in event.get('competitions',[]):
            status=game.get('status',{}).get('type',{})
            if status.get('completed') is not True or status.get('name')!='STATUS_FINAL':
                continue
            teams={c['homeAway']:c for c in game['competitors']}
            if len(teams)!=2 or len(game['competitors'])!=2 or set(teams)!={'home','away'}:
                continue
            home,away=(teams[k]['team']['abbreviation'] for k in ('home','away'))
            key=(ALIASES.get(home,home),ALIASES.get(away,away),datetime.fromisoformat(game['date']))
            result[key].append(score([teams[k].get('score') for k in ('home','away')]))
    return result


def compare(row, csv_games, espn, receipts):
    start=datetime.fromisoformat(row['start_utc'])
    home,away=(next(out['label'] for out in row['outcomes'] if out['id']==side) for side in ('home','away'))
    games=csv_games.get(row['event_id'],[])
    finals=espn.get((home,away,start),[])
    if len(games)!=1 or len(finals)!=1 or finals[0] is None:
        return None
    game=games[0]
    scheduled=datetime.fromisoformat(game['gameday']+'T'+game['gametime']).replace(tzinfo=EASTERN)
    if (game['home_team'],game['away_team'],scheduled)!=(home,away,start):
        return None
    source_score=score([game['home_score'],game['away_score']])
    if source_score is None:
        return None
    return {'event_id':row['event_id'],'start_utc':row['start_utc'],'home':home,'away':away,
            'market':row['market'],'nflverse_score':source_score,'espn_score':finals[0],'sources':receipts}


def main(directory, output):
    now=datetime.now(timezone.utc)
    pending={}
    for file in sorted(Path(directory).glob('*/*.json.gz')):
        with gzip.open(file,'rt') as stream:
            archive=json.load(stream)
        captured=datetime.fromisoformat(archive['captured_at_utc'])
        for row in archive['decisions']:
            start=datetime.fromisoformat(row['start_utc'])
            if (row['sport']=='nfl' and row['market']=='GAME_RESULT_INCLUDING_OVERTIME' and row['pick'] is not None
                and captured+timedelta(minutes=5)<start<=now-timedelta(hours=3)):
                pending[(row['event_id'],start)]=row
    records=[]
    if pending:
        try:
            raw,csv_receipt=fetch(NFLVERSE)
            games=defaultdict(list)
            for game in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
                games[game['game_id']].append(game)
            by_day=defaultdict(list)
            for (_,start),row in pending.items():
                by_day[start.astimezone(EASTERN).date()].append(row)
            for day in sorted(by_day,reverse=True)[:7]:
                try:
                    raw,espn_receipt=fetch(ESPN+day.strftime('%Y%m%d'))
                    finals=espn_index(json.loads(raw))
                    for row in by_day[day]:
                        result=compare(row,games,finals,[csv_receipt,espn_receipt])
                        if result:
                            records.append(result)
                except (OSError,ValueError,KeyError) as error:
                    print(f'NFL result date unavailable: {day} ({type(error).__name__})')
        except (OSError,ValueError,KeyError) as error:
            print(f'NFL source unavailable: {type(error).__name__}')
    Path(output).write_text(json.dumps(records)+'\n',encoding='utf-8')
    print(json.dumps({'nfl_candidates':len(pending),'matched_two_source_observations':len(records)}))


if __name__=='__main__':
    main(*sys.argv[1:])
