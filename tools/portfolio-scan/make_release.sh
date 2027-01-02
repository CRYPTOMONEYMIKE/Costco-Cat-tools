#!/bin/bash
# Build the Portfolio Rug-Exposure Scan release tarball, SHA-256 and plain-text bundle.
set -e
R=portfolio-scan-telegram-v1-20261225
REL=/workspace/tools/portfolio-scan/releases
STAGE=$(mktemp -d /workspace/ps_rel_stage_XXXX)
mkdir -p "$STAGE/portfolio-scan"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='portfolio-scan/releases' --exclude='portfolio-scan/reference/node_modules' --exclude='portfolio-scan/reference/tsconfig.tsbuildinfo' --exclude='.parity_fx.json' portfolio-scan | tar xf - -C "$STAGE"
tar czf "$REL/$R.tar.gz" -C "$STAGE" portfolio-scan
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
