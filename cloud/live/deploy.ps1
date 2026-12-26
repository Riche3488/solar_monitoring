param(
    [string]$Project = 'solar-monitoring-eb12a',
    [string]$Region = 'asia-northeast3',
    [string]$ImageTag = (Get-Date -Format 'yyyyMMdd-HHmmss')
)

$ErrorActionPreference = 'Stop'
$job = 'solar-live-collector'
$schedule = 'solar-live-daylight'
$collectorAccount = "$job@$Project.iam.gserviceaccount.com"
$schedulerAccount = "solar-live-scheduler@$Project.iam.gserviceaccount.com"
$image = "$Region-docker.pkg.dev/$Project/solar-monitoring/live-collector:$ImageTag"
$projectFlag = "--project=$Project"
$regionFlag = "--region=$Region"
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path

function Invoke-Gcloud {
    & gcloud @args
    if ($LASTEXITCODE -ne 0) { throw "gcloud exited with code $LASTEXITCODE" }
}

$tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$stage = [IO.Path]::GetFullPath((Join-Path $tempRoot ('solar-live-' + [guid]::NewGuid().ToString('N'))))
if ([IO.Path]::GetDirectoryName($stage) -ne $tempRoot.TrimEnd([IO.Path]::DirectorySeparatorChar)) {
    throw 'Build context must be a direct child of the temporary directory'
}
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    # Upload only collector source and build inputs. Local credential files stay out of Cloud Build.
    foreach ($file in @('get_past_data.py', 'scripts/live_monitor.py', 'cloud/live/Dockerfile',
            'cloud/live/requirements.txt', 'cloud/live/cloudbuild.yaml')) {
        $destination = Join-Path $stage $file
        New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $root $file) -Destination $destination
    }
    Invoke-Gcloud builds submit $stage $projectFlag $regionFlag `
        "--config=$(Join-Path $stage 'cloud/live/cloudbuild.yaml')" "--substitutions=_IMAGE=$image" --quiet
}
finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}

Invoke-Gcloud run jobs deploy $job $projectFlag $regionFlag "--image=$image" `
    "--service-account=$collectorAccount" --cpu=1 --memory=1Gi --tasks=1 --max-retries=0 --task-timeout=100s `
    '--set-secrets=HES_USERNAME=solar-hes-username:latest,HES_PASSWORD=solar-hes-password:latest,SOLAR_SITE_LOCATIONS=solar-site-locations:latest' --quiet
Invoke-Gcloud run jobs add-iam-policy-binding $job $projectFlag $regionFlag `
    "--member=serviceAccount:$schedulerAccount" --role=roles/run.invoker --quiet

# Limit scheduler activity to the hours that can contain daylight in Korea.
# The collector also checks each site's actual sunrise and sunset before opening Chromium.
$uri = "https://run.googleapis.com/v2/projects/$Project/locations/$Region/jobs/${job}:run"
$existing = Invoke-Gcloud scheduler jobs list $projectFlag "--location=$Region" '--format=value(name)' |
    Where-Object { $_.EndsWith("/jobs/$schedule") }
$operation = if ($existing) { 'update' } else { 'create' }
Invoke-Gcloud scheduler jobs $operation http $schedule $projectFlag "--location=$Region" `
    '--schedule=*/20 5-20 * * *' --time-zone=Asia/Seoul "--uri=$uri" --http-method=POST `
    "--oauth-service-account-email=$schedulerAccount" --max-retry-attempts=0 --quiet
