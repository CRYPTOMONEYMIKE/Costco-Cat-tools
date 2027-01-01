#!/bin/bash
# Build the LP Owner Check release tarball, SHA-256 and plain-text bundle.
set -e
R=lp-owners-telegram-v1-20261226
REL=/workspace/tools/lp-owners/releases
STAGE=$(mktemp -d /workspace/lpown_rel_stage_XXXX)
mkdir -p "$STAGE/lp-owners" "$REL"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='lp-owners/releases' --exclude='lp-owners/telegram_live' lp-owners | tar xf - -C "$STAGE"
mkdir -p "$STAGE/lp-owners/telegram_live"
for f in lp_owners_tg.py test_lp_owners_tg.py bot.py free_tools_menu.py config.json; do cp /workspace/telegram/$f "$STAGE/lp-owners/telegram_live/$f"; done
tar czf "$REL/$R.tar.gz" -C "$STAGE" lp-owners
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
cat *.sha256
