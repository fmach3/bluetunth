"""One-time fix: backfill vin=NULL diagnostic_reports that belong to sessions with a known VIN."""
import sqlite3
conn = sqlite3.connect('data/bluetunth.db')
cur = conn.execute("""
    UPDATE diagnostic_reports
    SET vin = (
        SELECT ss.vin FROM scan_sessions ss
        WHERE ss.id = diagnostic_reports.session_id AND ss.vin IS NOT NULL
    )
    WHERE vin IS NULL AND session_id IS NOT NULL
""")
print(f"Backfilled {cur.rowcount} report(s)")
conn.commit()
conn.close()
