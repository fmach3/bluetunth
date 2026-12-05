@echo off
echo Setting WinUSB device permissions for non-admin access...
echo This requires Administrator. Click Yes on UAC prompt.
powershell -Command "Start-Process powershell -ArgumentList '-Command ""$dev = Get-PnpDevice | Where-Object {$_.InstanceId -like ''*VID_0783*''}; $devpath = (Get-PnpDeviceProperty -InputObject $dev -KeyName DEVPKEY_Device_PDOName).Data; Write-Host Device: $devpath; $sddl = ''D:P(A;;GA;;;WD)''; $cmd = [string]::Format(''Set-DeviceSecurityDescriptor -DevicePath """"{0}"""" -SDDL """"{1}"""" '',  $devpath, $sddl); Write-Host $cmd""' -Verb RunAs -Wait"
echo Done. Try connecting now without admin rights.
pause
