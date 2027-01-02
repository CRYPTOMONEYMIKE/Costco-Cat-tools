#!/bin/bash
# Build the Sandwich Check release tarball, SHA-256 and plain-text bundle.
set -e
R=sandwich-check-telegram-v1-20261225
REL=/workspace/tools/sandwich-check/releases
STAGE=$(mktemp -d /workspace/sc_rel_stage_XXXX)
mkdir -p "$STAGE/sandwich-check"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='sandwich-check/releases' --exclude='sandwich-check/make_release.sh' sandwich-check | tar xf - -C "$STAGE"
mkdir -p "$STAGE/sandwich-check/web_src_v2"
tar cf - -C /workspace/tools --exclude='node_modules' --exclude='dist' sandwich-check-reference-web-v2 | tar xf - -C "$STAGE/sandwich-check/web_src_v2" --strip-components=1
tar czf "$REL/$R.tar.gz" -C "$STAGE" sandwich-check
rm -rf "$STAGE"
cd "$REL"
sha256sum "$R.tar.gz" > "$R.tar.gz.sha256"
python3 - "$R" <<'EOF'
import tarfile, hashlib, sys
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
        import base64
        out.append('BASE64 (binary file):')
        out.append(base64.b64encode(data).decode())
    out.append('')
open(R + '-bundle.txt', 'w').write('\n'.join(out) + '\n')
print('files', len(ms))
EOF
