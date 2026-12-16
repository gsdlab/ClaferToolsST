"""Prepare the pinned Java compiler and validator used by the integration check."""
import hashlib
from pathlib import Path
import shutil
import sys
import urllib.request

source, bundle = map(Path, sys.argv[1:])
bundle.mkdir(parents=True, exist_ok=True)
jars = list((source / 'frontend/target').glob('*-jar-with-dependencies.jar'))
if len(jars) != 1:
    raise RuntimeError('Build exactly one packaged Java compiler first')
shutil.copyfile(jars[0], bundle / 'claferc.jar')
url = 'https://repo.maven.apache.org/maven2/org/alloytools/org.alloytools.alloy.dist/6.2.0/org.alloytools.alloy.dist-6.2.0.jar'
with urllib.request.urlopen(url, timeout=90) as response:
    validator = response.read()
if hashlib.sha256(validator).hexdigest() != '6037cbeee0e8423c1c468447ed10f5fcf2f2743a2ffc39cb1c81f2905c0fdb9d':
    raise RuntimeError('Alloy validator checksum mismatch')
(bundle / 'alloy6.2.0.jar').write_bytes(validator)
