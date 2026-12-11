# Upload the built site to S3 and invalidate CloudFront.
# Usage: .\chainmessages\deploy.ps1 -Bucket my-bucket -DistributionId E123ABC [-Profile name]
param(
    [Parameter(Mandatory)] [string] $Bucket,
    [Parameter(Mandatory)] [string] $DistributionId,
    [string] $Profile = ""
)
$ErrorActionPreference = "Stop"
$site = Join-Path $PSScriptRoot "site"
if (-not (Test-Path (Join-Path $site "index.html"))) { throw "Run python -m chainmessages.build_site first." }
$common = @()
if ($Profile) { $common += @("--profile", $Profile) }

aws s3 sync $site "s3://$Bucket" --delete --cache-control "public,max-age=300" @common
if ($LASTEXITCODE) { throw "s3 sync failed" }
aws cloudfront create-invalidation --distribution-id $DistributionId --paths "/*" @common
if ($LASTEXITCODE) { throw "invalidation failed" }
