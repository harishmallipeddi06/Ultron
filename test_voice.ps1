# Ultron Voice Test Script
# Run this to verify TTS and STT are working

Write-Host "=== Ultron Voice System Test ===" -ForegroundColor Cyan
Write-Host ""

# Test 1: Check if desktop app is running
Write-Host "1. Checking desktop app..." -ForegroundColor Yellow
$process = Get-Process -Name "python*" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*ultron_desktop*" }
if ($process) {
    Write-Host "   ✓ Desktop app running (PID: $($process.Id))" -ForegroundColor Green
} else {
    Write-Host "   ✗ Desktop app NOT running" -ForegroundColor Red
    Write-Host "   Run: .venv\Scripts\pythonw.exe -m ultron.ultron_desktop --open" -ForegroundColor Gray
}
Write-Host ""

# Test 2: Check OmniRoute
Write-Host "2. Checking OmniRoute..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "http://localhost:20128/v1/models" -Method Get -ErrorAction Stop
    Write-Host "   ✓ OmniRoute responding" -ForegroundColor Green
    Write-Host "   Models: $($response.data.Count) available" -ForegroundColor Gray
} catch {
    Write-Host "   ✗ OmniRoute NOT responding" -ForegroundColor Red
}
Write-Host ""

# Test 3: Check Ultron API
Write-Host "3. Checking Ultron API..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -Method Get -ErrorAction Stop
    Write-Host "   ✓ Ultron API responding: $($response.status)" -ForegroundColor Green
} catch {
    Write-Host "   ✗ Ultron API NOT responding" -ForegroundColor Red
}
Write-Host ""

# Test 4: Check Ollama
Write-Host "4. Checking Ollama..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -Method Get -ErrorAction Stop
    $models = $response.models | ForEach-Object { $_.name }
    Write-Host "   ✓ Ollama responding" -ForegroundColor Green
    Write-Host "   Models: $($models -join ', ')" -ForegroundColor Gray
} catch {
    Write-Host "   ✗ Ollama NOT responding" -ForegroundColor Red
}
Write-Host ""

# Test 5: Edge TTS test
Write-Host "5. Testing Edge TTS..." -ForegroundColor Yellow
try {
    python -c "import edge_tts; print('   ✓ edge-tts available')" 2>&1 | Out-Host
} catch {
    Write-Host "   ✗ edge-tts NOT available" -ForegroundColor Red
}
Write-Host ""

# Test 6: faster-whisper test
Write-Host "6. Testing faster-whisper..." -ForegroundColor Yellow
try {
    python -c "from faster_whisper import WhisperModel; print('   ✓ faster-whisper available')" 2>&1 | Out-Host
} catch {
    Write-Host "   ✗ faster-whisper NOT available" -ForegroundColor Red
}
Write-Host ""

# Test 7: openWakeWord test
Write-Host "7. Testing openWakeWord..." -ForegroundColor Yellow
try {
    python -c "import openwakeword; print('   ✓ openWakeWord available')" 2>&1 | Out-Host
} catch {
    Write-Host "   ✗ openWakeWord NOT available" -ForegroundColor Red
}
Write-Host ""

Write-Host "=== Test Complete ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "If all green: Say 'Ultron' to the floating orb!" -ForegroundColor Green
Write-Host "If red items: Check logs at ~/.openjarvis/desktop.log" -ForegroundColor Yellow