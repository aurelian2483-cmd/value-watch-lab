"""Freeze paired, pre-kickoff NFL Elo research estimates for the next seven days."""
import csv
import hashlib
import io
import json
import math
from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

WARMUP = 'https://raw.githubusercontent.com/fivethirtyeight/nfl-elo-game/fbec1afa38ece5befe24fb21be8ddba8eb160fe6/data/nfl_games.csv'
WARMUP_HASH = 'af16cf3c5848393057fad07feea278f0a85ab7b57ddbfe42ed96b5c80e7d519d'
SCHEDULE = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'
ALIASES = {'LAR':'LA', 'WSH':'WAS', 'OAK':'LV', 'SD':'LAC', 'STL':'LA'}
TARGET = Path(__file__).with_name('nfl-paper-pairs.json')


def download(url):
    with urlopen(url,timeout=30) as response:
        return response.read(8_000_000)


def csv_rows(data):
    return csv.DictReader(io.StringIO(data.decode('utf-8-sig')))


def capture(warmup, snapshot, now):
    if hashlib.sha256(warmup).hexdigest() != WARMUP_HASH:
        raise ValueError('Warm-up archive hash mismatch')
    games = []
    for row in csv_rows(warmup):
        year = int(row['season'])
        if 2012 <= year <= 2020 and row['playoff']=='0':
            h,a = row['team1'],row['team2']
            games.append((year,date.fromisoformat(row['date']),ALIASES.get(h,h),ALIASES.get(a,a),
                          row['neutral']=='1',int(row['score1'])-int(row['score2']),None))
    seen = set()
    for row in csv_rows(snapshot):
        year = int(row['season'])
        if year < 2021 or row['game_type'] != 'REG':
            continue
        event = row['game_id']
        if not event or event in seen:
            raise ValueError('Missing or duplicate NFL fixture ID')
        seen.add(event)
        day = date.fromisoformat(row['gameday'])
        h,a = row['home_team'],row['away_team']
        if not h or not a or h == a or row['location'] not in {'Home','Neutral'}:
            raise ValueError('Unrecognised NFL teams or venue')
        neutral = row['location']=='Neutral'
        if row['home_score'] and row['away_score'] and day < now.date():
            games.append((year,day,h,a,neutral,int(row['home_score'])-int(row['away_score']),None))
        elif not row['home_score'] and not row['away_score'] and row['gametime']:
            kickoff = datetime.fromisoformat(row['gameday']+'T'+row['gametime']).replace(
                tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
            if now+timedelta(minutes=5) < kickoff <= now+timedelta(days=7):
                games.append((year,day,h,a,neutral,None,(event,kickoff)))
    game_days = {(day,team) for _,day,h,a,*_ in games for team in (h,a)}
    if len(game_days) != 2*len(games):
        raise ValueError('Conflicting NFL fixture dates')
    ratings = [defaultdict(float),defaultdict(float)]
    ties,total = 1,200
    records = {}
    digest = hashlib.sha256(snapshot).hexdigest()
    for _, season in groupby(sorted(games),key=lambda row:row[0]):
        for rating in ratings:
            for team in rating:
                rating[team] *= .75
        pending = deque()

        def apply(changes):
            nonlocal ties,total
            for h,a,steps,tied in changes:
                for rating,step in zip(ratings,steps):
                    rating[h] += step
                    rating[a] -= step
                ties += tied
                total += 1

        for day, fixtures in groupby(season,key=lambda row:row[1]):
            while pending and pending[0][0]+timedelta(days=2)<=day:
                apply(pending.popleft()[1])
            changes = []
            for _,_,h,a,neutral,diff,fixture in fixtures:
                tie = ties/total
                probs = [1/(1+10**(-(rating[h]-rating[a]+55*(not neutral))/400)) for rating in ratings]
                if fixture:
                    event,kickoff = fixture
                    records[event+'|'+kickoff.isoformat()] = {
                        'event_id':event,'home':h,'away':a,'kickoff_utc':kickoff.isoformat(),
                        'captured_at_utc':now.isoformat(),'source_sha256':digest,
                        **{key:[(1-tie)*p,tie,(1-tie)*(1-p)] for key,p in zip(
                            ('home_elo','margin_weighted_elo'),probs)}
                    }
                    continue
                actual = 1 if diff>0 else 0 if diff<0 else .5
                multiplier = min(2.5,math.log1p(abs(diff))/math.log(8)) if diff else 1
                changes.append((h,a,[20*(actual-probs[0]),20*multiplier*(actual-probs[1])],diff==0))
            pending.append((day,changes))
        while pending:
            apply(pending.popleft()[1])
    return records


if __name__ == '__main__':
    now = datetime.now(timezone.utc)
    existing = json.loads(TARGET.read_text()) if TARGET.exists() else {
        'schema_version':1,'research_only':True,'model_validation':'UNVALIDATED',
        'publication_gate':'BLOCKED','market':'NFL game result including overtime',
        'outcomes':['home','tie','away'],'source':SCHEDULE,'records':{}
    }
    for key,row in capture(download(WARMUP),download(SCHEDULE),now).items():
        existing['records'].setdefault(key,row)
    TARGET.write_text(json.dumps(existing,indent=2,sort_keys=True)+'\n')
