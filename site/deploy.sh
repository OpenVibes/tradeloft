#!/bin/sh
# Deploys the landing page to Vercel (project "tradeloft"), production by default.
# The page itself is ../tradeloft_server/web/landing, because every server shows it at "/" too. This folder only adds
# Vercel's settings.
#   ./deploy.sh            production: https://tradeloft-app.vercel.app
#   ./deploy.sh preview    a preview URL to check first
# The repo is private, so this does not use Vercel's Git integration. It copies the site to a temporary
# folder outside the repo and deploys from there, so no git metadata is sent with the upload.
# Sign in once with: npx vercel login
set -e
cd "$(dirname "$0")"
PAGE=../tradeloft_server/web/landing
VERCEL="npx --yes vercel@68.9.0"
PROJECT="${VERCEL_PROJECT:-tradeloft}"
SCOPE="${VERCEL_SCOPE:-team-exe-website}"

# Refuse to publish private details. The real values live outside the repo, one regex per line
# (PRIVATE_PATTERNS overrides the path); without that file only generic patterns are checked.
PATTERNS="${PRIVATE_PATTERNS:-$HOME/.config/openvibes/private-patterns.txt}"
private_hits() {
  if [ -r "$PATTERNS" ]; then
    grep -rIEn -f "$PATTERNS" --exclude=deploy.sh . "$PAGE"
  else
    echo "deploy.sh: $PATTERNS not found; checking generic patterns only." >&2
    grep -rIEn '100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]+\.[0-9]+|@gmail\.com|/Users/[a-z]|/home/[a-z]' --exclude=deploy.sh . "$PAGE"
  fi
}
if private_hits ; then
  echo "deploy.sh: the site contains private details (above); not deploying." >&2
  exit 1
fi

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT
rsync -a --exclude .DS_Store "$PAGE/" "$STAGE/"
cp vercel.json "$STAGE/"
cd "$STAGE"
$VERCEL link --yes --project "$PROJECT" --scope "$SCOPE" >/dev/null
if [ "$1" = "preview" ]; then
  $VERCEL deploy --yes --scope "$SCOPE"
else
  $VERCEL deploy --prod --yes --scope "$SCOPE"
fi
