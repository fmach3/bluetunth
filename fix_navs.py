"""
Standardize navbar across all BlueTunth templates.
- Fixes app name: BlueTunth -> BlueTunth  
- Adds all nav links to every page
- Adds vehicle history links everywhere
"""
import os, re, glob

import os
TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

# The standard nav links HTML (fits inside any existing nav container)
STD_NAV_LINKS = '''    <a href="/">Bluetooth</a>
    <a href="/obd2">OBD2</a>
    <a href="/gauges">Gauges</a>
    <a href="/diagnostics" class="nav-diag">🔬 Diagnostics</a>
    <a href="/sweep">🔁 Sweep</a>
    <a href="/graph">📈 Graph</a>
    <a href="/vehicles">🚗 Vehicles</a>
    <a href="/chat">AI Chat</a>
    <a href="/logs-viewer">Logs</a>
    <a href="/puppet-panel">🎮 Puppet</a>'''

# Standard logo HTML
STD_LOGO = '''  <a href="/" class="logo-link">
    <img src="/static/logo.png" class="nav-logo" alt="BlueTunth" onerror="this.style.display='none'">
    <span class="logo">Blue<span>Tunth</span></span>
  </a>'''

def fix_style_css_nav(content, active_path):
    """Fix nav for templates using external style.css"""
    # Replace nav-links div contents
    new_links = f'<div class="nav-links">\n{STD_NAV_LINKS}\n  </div>'
    content = re.sub(r'<div class="nav-links">.*?</div>', new_links, content, flags=re.DOTALL)
    # Mark the active link
    active_map = {
        '/': 'href="/"',
        '/obd2': 'href="/obd2"',
        '/gauges': 'href="/gauges"',
        '/diagnostics': 'href="/diagnostics"',
        '/sweep': 'href="/sweep"',
        '/graph': 'href="/graph"',
        '/vehicles': 'href="/vehicles"',
        '/chat': 'href="/chat"',
        '/logs-viewer': 'href="/logs-viewer"',
        '/puppet-panel': 'href="/puppet-panel"',
    }
    if active_path in active_map:
        href = active_map[active_path]
        content = content.replace(href + '>', href + ' class="active">', 1)
    return content

def fix_logo_in_nav(content):
    """Replace logo-link block to ensure logo img is present"""
    # If there's already a proper logo-link with img, leave it alone
    if 'class="nav-logo"' in content:
        return content
    # Replace text-only logo-link or add logo img
    content = re.sub(
        r'<a href="/" class="logo-link">\s*<span class="logo">.*?</span>\s*</a>',
        STD_LOGO,
        content, flags=re.DOTALL
    )
    return content

def fix_title_branding(content):
    """Fix 'BlueTunth' -> 'BlueTunth' in titles"""
    content = content.replace('BlueTunth AI Chat', 'BlueTunth AI Chat')
    content = content.replace('BlueTunth Log Viewer', 'BlueTunth Log Viewer')
    content = content.replace('BlueTunth Puppet Panel', 'BlueTunth Puppet Panel')
    content = content.replace('BlueTunth AI', 'BlueTunth AI')
    content = content.replace('>🤖 BlueTunth AI<', '>🤖 BlueTunth AI<')
    content = content.replace('>📋 Log Viewer<', '>📋 BlueTunth Logs<')
    content = content.replace('>🎮 Puppet Panel<', '>🎮 BlueTunth Puppet<')
    return content

def fix_chat_nav(content):
    """ai_chat.html has a text-only logo span, fix it"""
    # Replace the text span logo with proper logo-link
    content = content.replace(
        '<span class="logo">🤖 BlueTunth AI</span>',
        STD_LOGO
    )
    content = content.replace(
        '<span class="logo">🤖 BlueTunth AI</span>',
        STD_LOGO
    )
    return content

def fix_logs_nav(content):
    content = content.replace(
        '<span class="logo">📋 Log Viewer</span>',
        STD_LOGO
    )
    content = content.replace(
        '<span class="logo">📋 BlueTunth Logs</span>',
        STD_LOGO
    )
    return content

def fix_puppet_nav(content):
    content = content.replace(
        '<span class="logo">🎮 Puppet Panel</span>',
        STD_LOGO
    )
    content = content.replace(
        '<span class="logo">🎮 BlueTunth Puppet</span>',
        STD_LOGO
    )
    return content


# ── Inline CSS navbar templates (sweep, graph, vehicles) ─────────────────────
INLINE_NAV_LINKS_FULL = '''    <a href="/">Bluetooth</a>
    <a href="/obd2">OBD2</a>
    <a href="/gauges">Gauges</a>
    <a href="/diagnostics">🔬 Diagnostics</a>
    <a href="/sweep">🔁 Sweep</a>
    <a href="/graph">📈 Graph</a>
    <a href="/vehicles">🚗 Vehicles</a>
    <a href="/chat">AI Chat</a>
    <a href="/logs-viewer">Logs</a>
    <a href="/puppet-panel">🎮 Puppet</a>'''

def fix_inline_nav_links(content, active):
    """Replace the .nav-links div in inline-CSS navbars"""
    new_block = f'<div class="nav-links">\n{INLINE_NAV_LINKS_FULL}\n  </div>'
    content = re.sub(r'<div class="nav-links">.*?</div>', new_block, content, flags=re.DOTALL)
    # Set active
    content = content.replace(f'href="{active}">', f'href="{active}" class="active">', 1)
    return content

def fix_diagnose_sub_nav(content, title_emoji, title_text):
    """Fix the topbar of diagnose_*.html files"""
    # Replace the nav-links to have all routes
    new_nav = f'''    <div id="nav-links">
      <a href="/">Bluetooth</a>
      <a href="/obd2">OBD2</a>
      <a href="/gauges">Gauges</a>
      <a href="/diagnostics">🔬 Diagnostics</a>
      <a href="/sweep">🔁 Sweep</a>
      <a href="/graph">📈 Graph</a>
      <a href="/vehicles">🚗 Vehicles</a>
      <a href="/chat">AI Chat</a>
      <a href="/puppet-panel">🎮 Puppet</a>
    </div>'''
    content = re.sub(r'<div id="nav-links">.*?</div>', new_nav, content, flags=re.DOTALL)
    # Fix logo: replace text span with img + text
    old_logo_pat = r'<span class="tlogo">.*?</span>'
    new_logo = f'<a href="/" style="display:flex;align-items:center;gap:7px;text-decoration:none"><img src="/static/logo.png" style="height:32px;width:32px;object-fit:contain;filter:drop-shadow(0 0 8px rgba(0,212,255,.5))" onerror="this.style.display=\'none\'" alt="BT"><span style="font-size:.9rem;font-weight:900;color:#00d4ff">Blue<span style="color:#e2e8f0">Tunth</span></span></a><span style="font-size:.78rem;color:var(--accent);font-weight:600;margin-left:8px">{title_emoji} {title_text}</span>'
    content = re.sub(old_logo_pat, new_logo, content, count=1)
    # Fix topbar height
    content = content.replace('height:44px', 'height:54px')
    return content

# ── Process files ─────────────────────────────────────────────────────────────

STYLE_CSS_FILES = {
    'index.html': '/',
    'obd2.html': '/obd2',
    'diagnostics.html': '/diagnostics',
    'ai_chat.html': '/chat',
    'logs.html': '/logs-viewer',
    'puppet.html': '/puppet-panel',
}

INLINE_CSS_FILES = {
    'sweep.html': '/sweep',
    'graph.html': '/graph',
    'vehicles.html': '/vehicles',
}

DIAGNOSE_SUB = {
    'diagnose_catalyst.html': ('♻️', 'Catalytic Converter'),
    'diagnose_o2.html': ('⚗️', 'O2 Sensor Response'),
    'diagnose_vacuum.html': ('🌀', 'Vacuum / Intake Leak'),
    'diagnose_maf.html': ('💨', 'MAF Sensor'),
    'diagnose_thermostat.html': ('🌡️', 'Thermostat & Cooling'),
    'diagnose_ignition.html': ('⚡', 'Ignition & Timing'),
    'diagnose_charging.html': ('🔋', 'Battery & Charging'),
    'diagnose_economy.html': ('⛽', 'Fuel Economy'),
    'diagnose_performance.html': ('🏁', 'Performance Check'),
    'diagnose_o2sensor.html': ('⚗️', 'O2 Sensor Response'),
}

changes = []

for fname, active in STYLE_CSS_FILES.items():
    fpath = os.path.join(TEMPLATES, fname)
    if not os.path.exists(fpath): continue
    txt = open(fpath, encoding='utf-8').read()
    txt = fix_title_branding(txt)
    if fname == 'ai_chat.html': txt = fix_chat_nav(txt)
    elif fname == 'logs.html': txt = fix_logs_nav(txt)
    elif fname == 'puppet.html': txt = fix_puppet_nav(txt)
    txt = fix_logo_in_nav(txt)
    txt = fix_style_css_nav(txt, active)
    open(fpath, 'w', encoding='utf-8').write(txt)
    changes.append(f'Updated {fname}')

for fname, active in INLINE_CSS_FILES.items():
    fpath = os.path.join(TEMPLATES, fname)
    if not os.path.exists(fpath): continue
    txt = open(fpath, encoding='utf-8').read()
    txt = fix_inline_nav_links(txt, active)
    open(fpath, 'w', encoding='utf-8').write(txt)
    changes.append(f'Updated {fname}')

for fname, (emoji, title) in DIAGNOSE_SUB.items():
    fpath = os.path.join(TEMPLATES, fname)
    if not os.path.exists(fpath): continue
    txt = open(fpath, encoding='utf-8').read()
    txt = fix_diagnose_sub_nav(txt, emoji, title)
    open(fpath, 'w', encoding='utf-8').write(txt)
    changes.append(f'Updated {fname}')

for c in changes:
    print(c)
print(f'Done. {len(changes)} files updated.')
