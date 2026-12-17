"""Prepare the pinned Java compiler, solver and validator used by the integration check."""
import hashlib
from pathlib import Path
import shutil
import sys
import urllib.request

source, bundle = map(Path, sys.argv[1:])
bundle.mkdir(parents=True, exist_ok=True)
for module, name in [('frontend', 'claferc.jar'), ('solver', 'clafersg.jar')]:
    jars = list((source / module / 'target').glob('*-jar-with-dependencies.jar'))
    if len(jars) != 1:
        raise RuntimeError('Build exactly one packaged ' + module + ' first')
    shutil.copyfile(jars[0], bundle / name)
for launcher in ('frontend/claferc', 'release/claferc.cmd', 'solver/clafersg', 'release/clafersg.cmd'):
    shutil.copy2(source / launcher, bundle / Path(launcher).name)
url = 'https://repo.maven.apache.org/maven2/org/alloytools/org.alloytools.alloy.dist/6.2.0/org.alloytools.alloy.dist-6.2.0.jar'
with urllib.request.urlopen(url, timeout=90) as response:
    validator = response.read()
if hashlib.sha256(validator).hexdigest() != '6037cbeee0e8423c1c468447ed10f5fcf2f2743a2ffc39cb1c81f2905c0fdb9d':
    raise RuntimeError('Alloy validator checksum mismatch')
(bundle / 'alloy6.2.0.jar').write_bytes(validator)
