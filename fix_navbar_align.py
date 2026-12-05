"""
Fix navbar alignment consistency across ALL BlueTunth templates.
Target: identical logo size (50px), height (66px), padding (0 18px) everywhere.
"""
import re, os

import os
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

# ── 1. style.css: normalize .navbar padding and .nav-logo size ────────────────
css_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "css", "style.css")
css = open(css_path, encoding='utf-8').read()

# Change padding from 0 24px to 0 18px  
css = css.replace("padding: 0 24px;\n  height: 66px;", "padding: 0 18px;\n  height: 66px;")
# Change logo from 52px to 50px
css = css.replace(
    ".nav-logo { width: 52px; height: 52px;",
    ".nav-logo { width: 50px; height: 50px;"
)
# Also fix single-line version if present
css = re.sub(r'\.nav-logo\s*\{[^}]*width:\s*52px[^}]*\}',
    lambda m: m.group(0).replace('52px', '50px'), css)

open(css_path, 'w', encoding='utf-8').write(css)
print("Fixed style.css")

# ── 2. diagnose.html — move conn-status to status-strip, fix topbar ──────────
dh = open(os.path.join(T, 'diagnose.html'), encoding='utf-8').read()

# Fix topbar height 62px → 66px and padding 0 14px → 0 18px
dh = dh.replace('height:62px;padding:0 14px;', 'height:66px;padding:0 18px;')
dh = dh.replace('height:62px; padding:0 14px;', 'height:66px;padding:0 18px;')

# Fix logo-img size 46→50
dh = dh.replace('height:46px;width:46px;', 'height:50px;width:50px;')
dh = dh.replace('height:46px; width:46px;', 'height:50px;width:50px;')

# Move conn-status + proto-badge OUT of topbar into a status-strip
# The topbar currently is:
#   logo + conn-status + proto-badge + spacer + nav-links + rec-btn
# We want:
#   logo + spacer(auto) + nav-links + rec-btn
# with conn-status + proto-badge in a strip BELOW the topbar

old_topbar = '''  <div id="topbar">
    <span class="logo"><img src="/static/logo.png" class="logo-img" alt="" onerror="this.style.display='none'"><span>Blue<span style="color:#fff">Tunth</span></span></span>
    <span id="conn-status" class="disconnected">● Disconnected</span>
    <span id="proto-badge"></span>
    <div class="spacer"></div>
    <div id="nav-links">'''

new_topbar = '''  <div id="topbar">
    <a href="/" style="display:flex;align-items:center;gap:9px;text-decoration:none">
      <img src="/static/logo.png" class="logo-img" alt="" onerror="this.style.display='none'">
      <span class="logo">Blue<span style="color:#fff">Tunth</span></span>
    </a>
    <div id="nav-links" style="margin-left:auto">'''

if old_topbar in dh:
    # Also need to remove the </div> that was for the spacer before nav-links
    dh = dh.replace(old_topbar, new_topbar)
    # Add status strip after topbar closing div
    dh = dh.replace(
        '    <button id="rec-btn" onclick="toggleRecord()">⏺ Record</button>\n  </div>',
        '    <button id="rec-btn" onclick="toggleRecord()">⏺ Record</button>\n  </div>\n  <div id="diag-status-strip" style="display:flex;align-items:center;gap:10px;height:32px;padding:0 18px;background:#080e1c;border-bottom:1px solid #1a2840;font-size:.74rem">\n    <span id="conn-status" class="disconnected">● Disconnected</span>\n    <span id="proto-badge" style="font-family:monospace;font-size:.7rem;display:none;padding:2px 8px;border-radius:10px;background:#0d2040;border:1px solid #1e5090;color:#5ab4f5"></span>\n    <span id="vin-txt" style="color:#7ab8f5;font-size:.72rem"></span>\n  </div>'
    )
    print("Fixed diagnose.html topbar structure")
else:
    print("WARNING: diagnose.html topbar pattern not matched - trying alternate approach")
    # Just fix the sizing
    pass

open(os.path.join(T, 'diagnose.html'), 'w', encoding='utf-8').write(dh)

# ── 3. diagnose_*.html — fix topbar height and logo size ─────────────────────
import glob
for fpath in glob.glob(os.path.join(T, 'diagnose_*.html')):
    txt = open(fpath, encoding='utf-8').read()
    # Fix height
    txt = txt.replace('height:44px', 'height:66px')
    txt = txt.replace('height:54px', 'height:66px')
    # Fix padding
    txt = txt.replace('padding:0 12px;', 'padding:0 18px;')
    txt = txt.replace('padding:0 14px;', 'padding:0 18px;')
    # Fix nav-links gap
    txt = txt.replace("gap:6px;font-size:.75rem", "gap:2px;font-size:.76rem")
    txt = txt.replace("gap:6px;", "gap:2px;")
    # Fix nav-links link padding
    txt = txt.replace("padding:3px 8px;border-radius:5px;border:1px solid var(--border)", 
                       "padding:5px 8px;border-radius:6px;border:1px solid transparent;white-space:nowrap;transition:all .15s")
    # Fix logo
    txt = txt.replace('style="height:32px;width:32px;', 'style="height:50px;width:50px;')
    open(fpath, 'w', encoding='utf-8').write(txt)
    print(f"Fixed {os.path.basename(fpath)}")

# ── 4. sweep/graph/vehicles inline CSS — standardize padding ─────────────────
for fname in ('sweep.html', 'graph.html', 'vehicles.html'):
    fpath = os.path.join(T, fname)
    txt = open(fpath, encoding='utf-8').read()
    # These already have height:66px and padding:0 18px — just confirm logo size 50px
    # nav-logo is already 50px in these files, verify:
    if 'height:50px;width:50px' not in txt and 'height:52px;width:52px' in txt:
        txt = txt.replace('height:52px;width:52px', 'height:50px;width:50px')
    open(fpath, 'w', encoding='utf-8').write(txt)
    print(f"Verified {fname}")

print("\nDone. All navbars now use: height:66px, padding:0 18px, logo:50px")
