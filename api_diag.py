"""
MAF snapshot check using working endpoint
"""
import requests, json, time
OBD = 'http://localhost:5000/api/obd2'
SID = 'default'

print("=== MAF / Airflow readings (5x, 2s apart) ===\n")
maf_vals, rpm_vals, load_vals = [], [], []

for i in range(5):
    r = requests.get(OBD + '/snapshot', params={'session_id': SID}, timeout=12)
    s = r.json().get('snapshot', {})
    maf  = s.get('0110', {}).get('value')
    rpm  = s.get('010C', {}).get('value')
    load = s.get('0104', {}).get('value')
    iat  = s.get('010F', {}).get('value')
    ltft = s.get('0107', {}).get('value')
    stft = s.get('0106', {}).get('value')
    print(f"  [{i+1}] MAF={maf} g/s | RPM={rpm} | Load={load}% | IAT={iat}C | STFT={stft}% | LTFT={ltft}%")
    if maf:  maf_vals.append(maf)
    if rpm:  rpm_vals.append(rpm)
    if load: load_vals.append(load)
    time.sleep(2)

print()
if maf_vals:
    avg_maf = sum(maf_vals)/len(maf_vals)
    avg_rpm = sum(rpm_vals)/len(rpm_vals) if rpm_vals else 0
    print(f"Avg MAF:  {avg_maf:.2f} g/s")
    print(f"Avg RPM:  {avg_rpm:.0f}")
    if avg_rpm > 0:
        ratio = avg_maf / (avg_rpm / 1000)
        print(f"MAF/RPM:  {ratio:.3f} g/s per 1000rpm")
        # 2.0T TFSI at idle: expect ~2.5-4.0 g/s at 700-800rpm
        if avg_maf < 2.0:
            print("STATUS: MAF LOW - restriction or failing MAF sensor")
        elif avg_maf > 5.0:
            print("STATUS: MAF HIGH for idle RPM - sensor or leak issue")
        else:
            print("STATUS: MAF in normal idle range")
    print()
    print("KEY DIAGNOSTIC:")
    print(f"  LTFT +22.7% with MAF ~{avg_maf:.1f} g/s means the ECU sees lean")
    print(f"  but the MAF is reading 'normal'. This is the classic post-MAF leak signature.")
    print(f"  Restriction (blocked filter) would show: LOW MAF + lean LTFT")
    print(f"  Post-MAF air leak shows:                 NORMAL MAF + lean LTFT")
    print(f"  Airbox SEAL leak (at filter housing) shows: NORMAL MAF + lean LTFT")
