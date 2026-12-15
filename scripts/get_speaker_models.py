"""Set up optional speaker grouping for the Voice tab: puts the browser runtime and two small models in
frontend/public/speaker-models/ (not committed; Vite copies it into the build).

    python scripts/get_speaker_models.py                 # download (about 37 MB), check SHA-256, make the int8 model
    python scripts/get_speaker_models.py --from DIR      # use files you already have (same names), still checked

Everything is free to download and use:
  onnxruntime-web 1.22.0   MIT          https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz
  Silero VAD (v4 ONNX)     MIT          k2-fsa/sherpa-onnx release "asr-models"
  CAM++ (WeSpeaker, VoxCeleb)           k2-fsa/sherpa-onnx release "speaker-recongition-models" (sic)
      Model card tag: apache-2.0. Its VoxCeleb training data is CC BY 4.0 "for research purposes"; check this
      before a public deployment (docs/diarization-evaluation.md, licences).
The int8 copy (8.4 MB instead of 28 MB) is made with onnxruntime's quantize_dynamic if onnx and onnxruntime are
installed (pip install onnx onnxruntime); otherwise the full model is used. Without this folder the Voice tab
works as before and says speaker grouping is not set up.
"""
import argparse
import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend' / 'public' / 'speaker-models'
B = 'https://github.com/k2-fsa/sherpa-onnx/releases/download'
FILES = {
    'onnxruntime-web-1.22.0.tgz': ('https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz',
                                   'e293551f9d36d003e293d0f2937fee7b3dfdcef76d71d1449b55e2d4157c7aea'),
    'silero_vad.onnx': (f'{B}/asr-models/silero_vad.onnx',
                        '9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6'),
    'wespeaker_en_voxceleb_CAM++.onnx': (f'{B}/speaker-recongition-models/wespeaker_en_voxceleb_CAM%2B%2B.onnx',
                                         '00eddc01af58afef93d870df1138e41711619b4b7c1c505b48106ee003daa833'),
}
RUNTIME = ['ort.wasm.min.mjs', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm']


def fetch(name, source_dir):
    url, sha = FILES[name]
    if source_dir:
        hits = list(Path(source_dir).rglob(name))
        if not hits:
            sys.exit(f'{name} was not found under {source_dir}.')
        data = hits[0].read_bytes()
    else:
        print(f'Downloading {name} …')
        with urllib.request.urlopen(url, timeout=120) as r:   # nosec: fixed https URLs, checked by SHA-256 below
            data = r.read()
    if hashlib.sha256(data).hexdigest() != sha:
        sys.exit(f'{name} does not match its expected SHA-256; nothing was installed.')
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--from', dest='source', help='folder that already holds the three files')
    ap.add_argument('--full', action='store_true', help='keep the full-size CAM++ model (no int8 copy)')
    args = ap.parse_args()
    blobs = {n: fetch(n, args.source) for n in FILES}
    tmp = OUT.with_name('speaker-models.tmp')
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(blobs['onnxruntime-web-1.22.0.tgz']), mode='r:gz') as tar:
        for f in RUNTIME:
            (tmp / f).write_bytes(tar.extractfile(f'package/dist/{f}').read())
        licence = json.loads(tar.extractfile('package/package.json').read()).get('license')
    (tmp / 'NOTICE.txt').write_text(f'onnxruntime-web 1.22.0, licence {licence}, (c) Microsoft Corporation: '
                                    'https://github.com/microsoft/onnxruntime\nSilero VAD, MIT: https://github.com/snakers4/silero-vad\n'
                                    'CAM++ (WeSpeaker, VoxCeleb), apache-2.0 model card: https://github.com/wenet-e2e/wespeaker\n', encoding='utf-8')
    (tmp / 'silero_vad.onnx').write_bytes(blobs['silero_vad.onnx'])
    embedding = 'campplus_en.onnx'
    (tmp / embedding).write_bytes(blobs['wespeaker_en_voxceleb_CAM++.onnx'])
    if not args.full:
        try:
            from onnxruntime.quantization import QuantType, quantize_dynamic
            quantize_dynamic(str(tmp / embedding), str(tmp / 'campplus_en_int8.onnx'), weight_type=QuantType.QUInt8)
            (tmp / embedding).unlink()
            embedding = 'campplus_en_int8.onnx'
        except ImportError:
            print('onnx/onnxruntime not installed: using the full-size model (28 MB).')
    manifest = {'runtime': {'module': 'ort.wasm.min.mjs', 'version': '1.22.0'}, 'vad': 'silero_vad.onnx', 'embedding': embedding,
                'download_bytes': (tmp / 'silero_vad.onnx').stat().st_size + (tmp / embedding).stat().st_size,
                'licences': {'onnxruntime-web': 'MIT', 'silero_vad': 'MIT',
                             'campplus': 'apache-2.0 model card; VoxCeleb data CC BY 4.0 for research purposes (check before public use)'}}
    (tmp / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    shutil.rmtree(OUT, ignore_errors=True)
    tmp.rename(OUT)
    size = sum(f.stat().st_size for f in OUT.iterdir()) / 1e6
    print(f'Speaker grouping is set up in {OUT.relative_to(ROOT)} ({size:.1f} MB). Rebuild the frontend to include it.')


if __name__ == '__main__':
    main()
