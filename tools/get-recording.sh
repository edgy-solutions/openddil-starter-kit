#!/usr/bin/env bash
# Fetch a recording into the kit's data/ and check it against the sums committed in this kit.
#
#   bash tools/get-recording.sh                      # the default recording, recording-rev45-20261128
#   bash tools/get-recording.sh recording-rev30      # the older recording
#
# Needs gh (logged in), tar and sha256sum. On Windows, run it in Git Bash.
# The sums come from this kit, not from the release: SHA256SUMS for the default
# recording, SHA256SUMS.<release> for any other. A release with no sums file here is refused.
set -euo pipefail

default=recording-rev45-20261128
release="${1:-$default}"
repo="${KIT_REPO:-edgy-solutions/openddil-starter-kit}"

cd "$(dirname "$0")/.."

if [ "$release" = "$default" ]; then
  sums=SHA256SUMS
else
  sums="SHA256SUMS.$release"
fi
if [ ! -f "$sums" ]; then
  echo "get-recording: no $sums in this kit, so $release can't be checked; refusing" >&2
  exit 2
fi
if [ -e data ]; then
  echo "get-recording: data/ already exists. Move it aside first, so two recordings don't mix." >&2
  exit 2
fi

echo "get-recording: downloading $release"
gh release download "$release" --repo "$repo" --pattern 'data-*.tar' --clobber

# Extract only the tarballs the sums name, so a stray tarball from another download isn't unpacked.
tars=$(sed -n 's/^[0-9a-f]\{64\} [ *]\(data-[^/]*\.tar\)$/\1/p' "$sums")
if [ -z "$tars" ]; then
  echo "get-recording: $sums names no tarball; refusing" >&2
  exit 2
fi
for t in $tars; do
  tar -xf "$t"
done

echo "get-recording: checking against $sums"
if sha256sum -c --quiet "$sums"; then
  echo "get-recording: $release OK, $(grep -c . "$sums") files checked. The tarballs can be deleted."
else
  echo "get-recording: CHECK FAILED. Don't trust this data: delete data/ and the tarballs, and download again." >&2
  exit 1
fi
