#!/bin/bash
# Build the Nonce Guard release tarball, SHA-256 and plain-text bundle.
set -e
R=nonce-guard-telegram-v1-20261225
REL=/workspace/tools/nonce-guard/releases
STAGE=$(mktemp -d /workspace/ng_rel_stage_XXXX)
mkdir -p "$STAGE/nonce-guard"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='nonce-guard/releases' --exclude='nonce-guard/make_release.sh' nonce-guard | tar xf - -C "$STAGE"
mkdir -p "$STAGE/nonce-guard/web_src_v2"
tar cf - -C /workspace/tools --exclude='node_modules' --exclude='dist' --exclude='nonce-guard-reference-web-v2/tests' --exclude='nonce-guard-v2-source-bundle.txt' nonce-guard-reference-web-v2 | tar xf - -C "$STAGE/nonce-guard/web_src_v2" --strip-components=1
tar czf "$REL/$R.tar.gz" -C "$STAGE" nonce-guard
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
    out.append('===== FILE: %s =====' % m.name)
    out.append(t.extractfile(m).read().decode('utf-8').rstrip('\n'))
    out.append('')
open(R + '-bundle.txt', 'w').write('\n'.join(out) + '\n')
print('files', len(ms))
EOF
