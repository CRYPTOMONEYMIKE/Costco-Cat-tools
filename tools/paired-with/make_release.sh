#!/bin/bash
# Build the Paired-With Check release tarball, SHA-256 and plain-text bundle.
set -e
R=paired-with-telegram-v1-20261226
REL=/workspace/tools/paired-with/releases
STAGE=$(mktemp -d /workspace/pairedwith_rel_stage_XXXX)
mkdir -p "$STAGE/paired-with" "$REL"
tar cf - -C /workspace/tools --exclude='__pycache__' --exclude='paired-with/releases' --exclude='paired-with/telegram_live' paired-with | tar xf - -C "$STAGE"
mkdir -p "$STAGE/paired-with/telegram_live"
for f in paired_with_tg.py test_paired_with_tg.py bot.py free_tools_menu.py config.json; do cp /workspace/telegram/$f "$STAGE/paired-with/telegram_live/$f"; done
tar czf "$REL/$R.tar.gz" -C "$STAGE" paired-with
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
