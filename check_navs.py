import os

import os
TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
REQUIRED = ['href="/"', 'href="/obd2"', 'href="/gauges"', 'href="/diagnostics"',
            'href="/sweep"', 'href="/graph"', 'href="/vehicles"', 'href="/chat"',
            'href="/logs-viewer"', 'href="/puppet-panel"']

check_files = [
    'index.html', 'obd2.html', 'ai_chat.html', 'logs.html', 'puppet.html',
    'diagnostics.html', 'sweep.html', 'graph.html', 'vehicles.html',
    'dashboard.html', 'diagnose.html', 'diagnose_vacuum.html', 'diagnose_catalyst.html',
]

all_ok = True
for fname in check_files:
    fpath = os.path.join(TEMPLATES, fname)
    if not os.path.exists(fpath):
        print(f"  MISSING FILE: {fname}")
        continue
    txt = open(fpath, encoding='utf-8').read()
    missing = [l for l in REQUIRED if l not in txt]
    if missing:
        print(f"  {fname}: MISSING {missing}")
        all_ok = False
    else:
        print(f"  {fname}: OK")

print()
print("All OK!" if all_ok else "Some pages have missing links.")
