#!/bin/bash
# Build the Fee Meter release tarball, SHA-256 and plain-text bundle.
set -e
R=fee-meter-telegram-v1-20261225
REL=/workspace/tools/fee-meter/releases
STAGE=$(mktemp -d /workspace/fm_rel_stage_XXXX)
mkdir -p "$STAGE/fee-meter"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='fee-meter/releases' --exclude='fee-meter/make_release.sh' fee-meter | tar xf - -C "$STAGE"
mkdir -p "$STAGE/fee-meter/web_src_v2"
tar cf - -C /workspace/tools/fee-meter-reference-web-v2 --exclude='node_modules' --exclude='dist' . | tar xf - -C "$STAGE/fee-meter/web_src_v2"
tar czf "$REL/$R.tar.gz" -C "$STAGE" fee-meter
rm -rf "$STAGE"
cd "$REL"
sha256sum "$R.tar.gz" > "$R.tar.gz.sha256"
python3 - "$R" <<'EOF'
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
EOF
