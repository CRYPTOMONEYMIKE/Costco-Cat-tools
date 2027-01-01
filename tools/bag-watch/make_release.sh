#!/bin/bash
set -e
R=bag-watch-telegram-v1-20261229
REL=/workspace/tools/bag-watch/releases
STAGE=$(mktemp -d /tmp/bw_rel_stage_XXXX)
mkdir -p "$REL"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='bag-watch/releases' --exclude='.ruff_cache' bag-watch | tar xf - -C "$STAGE"
tar czf "$REL/$R.tar.gz" -C "$STAGE" bag-watch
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
ls -l
