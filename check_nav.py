import re

files = ['index.html','obd2.html','diagnostics.html','ai_chat.html','logs.html','puppet.html']
import os
tmpl = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates') + os.sep
for fn in files:
    txt = open(tmpl+fn, encoding='utf-8').read()
    # Find what's after nav-links div
    m = re.search(r'</div>\s*(<[^<]{1,200})\s*</nav>', txt, re.DOTALL)
    after = m.group(1).strip().replace('\n',' ')[:120] if m else 'nothing'
    has_status = 'nav-status' in txt
    print(f'{fn}: nav-status={has_status} | after nav-links: {after[:80]}')
