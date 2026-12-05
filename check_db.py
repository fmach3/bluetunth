import sqlite3, json
conn = sqlite3.connect('data/bluetunth.db')
conn.row_factory = sqlite3.Row

print('=== scan_sessions (last 10) ===')
for r in conn.execute('SELECT * FROM scan_sessions ORDER BY id DESC LIMIT 10').fetchall():
    print(dict(r))

print()
print('=== dtc_history (last 10) ===')
for r in conn.execute('SELECT * FROM dtc_history ORDER BY id DESC LIMIT 10').fetchall():
    print(dict(r))

print()
print('=== diagnostic_reports (last 10) ===')
for r in conn.execute('SELECT * FROM diagnostic_reports ORDER BY id DESC LIMIT 10').fetchall():
    print(dict(r))

print()
print('=== vehicles ===')
for r in conn.execute('SELECT * FROM vehicles').fetchall():
    print(dict(r))

# Check if tables exist
print()
print('=== tables in DB ===')
for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
    print(r[0])
