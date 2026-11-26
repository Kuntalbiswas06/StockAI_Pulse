# Windows 11 PowerShell: creates .env with random secrets. Run from the project root:  powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
if (Test-Path .env) { Write-Host ".env already exists - not overwriting"; exit 0 }
function Rand($n) { -join ((48..57 + 65..90 + 97..122) | Get-Random -Count $n | ForEach-Object { [char]$_ }) }
$env_text = Get-Content .env.example -Raw
$env_text = $env_text -replace "API_KEY=.*", "API_KEY=$(Rand 40)"
$env_text = $env_text -replace "MONGO_INITDB_ROOT_PASSWORD=.*", "MONGO_INITDB_ROOT_PASSWORD=$(Rand 24)"
$env_text = $env_text -replace "REDIS_PASSWORD=.*", "REDIS_PASSWORD=$(Rand 24)"
Set-Content .env $env_text -NoNewline
Write-Host "Created .env. Now edit it: set SEC_USER_AGENT to your name + email (SEC requires it), and add Telegram / Gmail settings."
