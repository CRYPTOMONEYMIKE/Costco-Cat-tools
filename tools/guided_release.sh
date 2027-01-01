#!/bin/bash
# Usage: guided_release.sh <tool-folder-name> <release-name>   e.g. wallet-age wallet-age-telegram-v1-20261229
set -e
T="$1"; R="$2"
REL=/workspace/tools/$T/releases
STAGE=$(mktemp -d /tmp/gr_stage_XXXX)
mkdir -p "$REL"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude="$T/releases" --exclude='.ruff_cache' --exclude="$T/backups_before_change" "$T" | tar xf - -C "$STAGE"
tar czf "$REL/$R.tar.gz" -C "$STAGE" "$T"
rm -rf "$STAGE"
cd "$REL"
sha256sum "$R.tar.gz" > "$R.tar.gz.sha256"
python3 - "$R" <<'PY'
import tarfile, hashlib, sys, base64
R = sys.argv[1]
t = tarfile.open(R + '.tar.gz')
ms = sorted([m for m in t.getmembers() if m.isfile()], key=lambda m: m.name)
out = ['Original tarball: %s.tar.gz' % R, 'SHA-256: ' + hashlib.sha256(open(R + '.tar.gz', 'rb').read()).hexdigest(),
       'Plain-text bundle of every file in the tarball (Gmail blocks archive attachments).', 'File count: %d' % len(ms), '']
for m in ms:
    data = t.extractfile(m).read()
    out.append('===== FILE: %s =====' % m.name)
    try:
        out.append(data.decode('utf-8').rstrip('\n'))
    except UnicodeDecodeError:
        out.append('BASE64 (binary file):')
        out.append(base64.b64encode(data).decode())
    out.append('')
open(R + '-bundle.txt', 'w').write('\n'.join(out) + '\n')
print('files', len(ms))
PY
sha256sum "$R-bundle.txt" > "$R-bundle.txt.sha256"
cat "$R-bundle.txt.sha256" "$R.tar.gz.sha256"; ls -l "$R-bundle.txt"
