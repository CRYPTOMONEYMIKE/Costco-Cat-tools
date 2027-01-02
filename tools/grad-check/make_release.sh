#!/bin/bash
# Build the Graduation Health Check release tarball, SHA-256 and plain-text bundle.
set -e
R=grad-check-telegram-v1-20261225
REL=/workspace/tools/grad-check/releases
STAGE=$(mktemp -d /workspace/lpw_rel_stage_XXXX)
mkdir -p "$STAGE/grad-check" "$REL"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='grad-check/releases' grad-check | tar xf - -C "$STAGE"
mkdir -p "$STAGE/grad-check/telegram_live"
for f in grad_check_tg.py test_grad_check_tg.py bot.py free_tools_menu.py config.json; do cp /workspace/telegram/$f "$STAGE/grad-check/telegram_live/$f"; done
tar czf "$REL/$R.tar.gz" -C "$STAGE" grad-check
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
