$files = Get-ChildItem (Join-Path $PSScriptRoot 'templates\diagnose_*.html')

$newNavHtml = @'
    <div id="nav-links">
      <a href="/">Bluetooth</a>
      <a href="/obd2">OBD2</a>
      <a href="/gauges">Gauges</a>
      <a href="/diagnostics" style="color:#a78bfa;border-color:#4c1d95">Diagnostics</a>
      <a href="/sweep">Sweep</a>
      <a href="/graph">Graph</a>
      <a href="/vehicles">Vehicles</a>
      <a href="/chat">AI Chat</a>
      <a href="/logs-viewer">Logs</a>
      <a href="/puppet-panel">Puppet</a>
    </div>
'@

$oldNavPattern = '    <div id="nav-links">\s*<a href="/gauges">Gauges</a>\s*<a href="/obd2">Scanner</a>\s*</div>'

foreach ($f in $files) {
    $content = Get-Content $f.FullName -Raw

    # Fix titles and branding
    $content = $content -replace 'BlueTunth', 'BlueTunth'

    # Update nav CSS gap and size
    $content = $content -replace '#nav-links\{display:flex;gap:8px;font-size:\.78rem\}', '#nav-links{display:flex;gap:2px;flex-wrap:wrap;font-size:.72rem}'
    $content = $content -replace 'padding:3px 8px;border-radius:5px;border:1px solid var\(--border\)\}', 'padding:3px 7px;border-radius:5px;border:1px solid var(--border);white-space:nowrap}'

    # Replace old nav links block
    $content = [regex]::Replace($content, $oldNavPattern, $newNavHtml, [System.Text.RegularExpressions.RegexOptions]::Singleline)

    Set-Content $f.FullName $content -NoNewline
    Write-Host "Done: $($f.Name)"
}
