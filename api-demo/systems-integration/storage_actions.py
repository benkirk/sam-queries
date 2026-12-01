#!/usr/bin/env python3
"""Storage actions: the quota work SAM wants HSG to do, per resource (create, adjust,
split, expire, restore) plus the filesets already hidden. No cache, no refresh.
A missing, stale or filtered report answers usable=false with empty lists: always
read the lists, never index into one, and print the reason."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lib'))  # the shared sam_api.py
from sam_api import example, get, show

URL = '/api/v1/storage/actions'

example("Each resource's report age, usable, reason and counts")
show([{k: r[k] for k in ('resource', 'age_days', 'usable', 'reason', 'counts')}
      for r in get(URL)['resources']])

example('The actions for one resource')
show([{'resource': r['resource'], 'usable': r['usable'], 'reason': r['reason'],
       'actions': [{'action': a['action'], 'projcode': a['projcode'],
                    'current_tib': a['current_tib'], 'target_tib': a['target_tib'],
                    'paths': [f['path'] for f in a['filesets']], 'ticket': a['ticket']}
                   for a in r['actions']]}
      for r in get(URL, resource='Campaign_Store')['resources']])

example('Every facility, counts only')
every = get(URL, facility='all')
show({'facilities': every['facilities'], 'facility_source': every['facility_source'],
      'counts': [{'resource': r['resource'], 'counts': r['counts']} for r in every['resources']]})

example('The filesets already hidden')
show([{'resource': r['resource'],
       'hidden': [{k: h[k] for k in ('projcode', 'path', 'hidden_on')} for h in r['hidden']]}
      for r in get(URL)['resources']])

example("A poller's loop: skip a resource whose report is not usable, then walk its actions")
for r in get(URL)['resources']:
    if not r['usable']:
        print(f"skip {r['resource']}: {r['reason']}")
        continue
    print(f"{r['resource']}: {len(r['actions'])} actions")
    for a in r['actions']:
        path = a['filesets'][0]['path'] if a['filesets'] else '-'
        print(f"  {a['action']} {a['projcode']} {path} {a['target_tib'] or '-'} TiB")
