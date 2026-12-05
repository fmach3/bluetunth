from obd2.decoder import OBD2Decoder

tests = [
    ('010C', '410C0B98'),    # RPM expected ~742
    ('010D', '410D00'),      # Speed expected 0
    ('0105', '41055A'),      # Coolant expected 50C
    ('0111', '41111A'),      # Throttle expected ~10%
    ('0104', '41041C'),      # Load expected ~10.98%
    ('0142', '41423600'),    # Battery expected 13.8V approx
    ('010F', '410F32'),      # IAT expected 10C
    ('010C', '41 0C 0B 98'), # Space-separated (backwards compat)
]
for pid, raw in tests:
    result = OBD2Decoder.decode_pid(pid, raw)
    v = result.get('value')
    u = result.get('unit', '')
    e = result.get('error')
    print('%s | %-25s => value=%-8s %s error=%s' % (pid, repr(raw), v, u, e))
