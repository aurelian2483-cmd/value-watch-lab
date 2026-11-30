"""Build an evidence packet for up to 20 existing, unresolved result reviews."""
from datetime import datetime, timezone
import json
from pathlib import Path
from reconcile_result_evidence import reconcile

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / 'research'


def main():
    def load(name):
        return json.loads((ROOT / name).read_text(encoding='utf8'))

    ledger = load('prediction-ledger.json')
    primary = load('research/provider-result-observations.json')
    secondary = load('research/secondary-result-evidence.json')
    report = reconcile(ledger, primary, secondary, datetime.now(timezone.utc))
    indexes = [{row['prediction_id']: row for row in rows}
               for rows in (ledger['records'], primary['observations'], secondary['observations'])]
    ready = sorted((row for row in report['items'] if row['review_state']=='READY_FOR_HUMAN_REVIEW'),
                   key=lambda row: (row['event_start_utc'],row['prediction_id']))
    packet = []
    for row in ready[:20]:
        prediction, first, second = (index[row['prediction_id']] for index in indexes)
        packet.append({
            **row, 'market':prediction['market'], 'participant_ids':prediction['participant_ids'],
            'primary_receipt':{k:first.get(k) for k in ('source_url','source_observed_at_utc','provider_response_sha256','actual_outcome')},
            'secondary_receipt':{k:second.get(k) for k in ('source_url','observed_at_utc','response_sha256','actual_outcome','source_event_id')},
        })
    result = {
        'schema_version':1, 'generated_at_utc':report['generated_at_utc'], 'research_only':True,
        'publication_gate':'BLOCKED', 'review_queue_size':len(ready), 'reviewed_prediction_count':report['total_predictions_checked'],
        'independently_certified':0, 'items':packet
    }
    (RESEARCH / 'result-review-batch.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'ready':len(ready),'packet':len(packet),'independently_certified':0}))


if __name__ == '__main__':
    main()
