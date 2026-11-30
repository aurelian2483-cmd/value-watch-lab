"""Observe the weighed-in field for elapsed, frozen NUKE win picks."""
import gzip
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from horse_model_pipeline import fetch_final, final_race_rides, stamp


def main(directory, output):
    now=datetime.now(timezone.utc)
    candidates={}
    for file in Path(directory).glob('*/*.json.gz'):
        with gzip.open(file,'rt') as stream:
            receipt=json.load(stream)
        captured=stamp(receipt['captured_at_utc'])
        for row in receipt['decisions']:
            start=stamp(row['start_utc'])
            if row['sport']!='racing' or row['market']!='WIN' or row['pick'] is None:
                continue
            if not captured+timedelta(minutes=5)<start<=now-timedelta(minutes=10):
                continue
            context=next((m.get('forecast_hash') for m in row['methods'] if m['name']=='Context form'),None)
            if not context or len(context)!=64 or any(c not in '0123456789abcdef' for c in context):
                continue
            key=(row['event_id'],start)
            if key not in candidates or captured<candidates[key][0]:
                candidates[key]=(captured,context,row)
    observations=[]
    for (_,start),(_,digest,row) in sorted(candidates.items(),key=lambda item:item[0][1],reverse=True)[:20]:
        try:
            record=json.loads(Path(f'research/horse-context-archive/v1/{digest}.json').read_text())
            if record['record_sha256']!=digest or stamp(record['startUTC'])!=start:
                continue
            raw=fetch_final(record)
            rides,reason=final_race_rides(raw,record)
            if reason:
                continue
            field={str(h['horse_id']) for h in record['runners']}
            starters={str(r['horse']['horse_reference']['id']) for r in rides if r['ride_status']=='RUNNER'}
            withdrawn=[{'id':str(r['horse']['horse_reference']['id']),'name':r['horse']['name'],'status':r['ride_status']}
                       for r in rides if r['ride_status'] in ('NONRUNNER','WITHDRAWN')
                       and str(r['horse']['horse_reference']['id']) in field]
            pick=next((r for r in rides if str(r['horse']['horse_reference']['id'])==row['pick']),{})
            observed={'event_id':row['event_id'],'start_utc':row['start_utc'],'forecast_hash':digest,
              'frozen_field':sorted(field),'final_starters':sorted(starters),'withdrawals':withdrawn,
              'field_changed':field!=starters,'observed_finish':pick.get('finish_position'),
              'source':{'url':record['source'],'sha256':hashlib.sha256(raw).hexdigest(),
                        'observed_at_utc':datetime.now(timezone.utc).isoformat()}}
            observations.append(observed)
        except (OSError, ValueError, KeyError) as error:
            print(f'Racing field observation unavailable ({type(error).__name__})')
    Path(output).write_text(json.dumps(observations)+'\n',encoding='utf-8')
    print(json.dumps({'elapsed_racing_candidates':len(candidates),'fields_observed':len(observations)}))

if __name__=='__main__':
    main(*sys.argv[1:])
