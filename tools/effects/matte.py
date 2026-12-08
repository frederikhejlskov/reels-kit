#!/usr/bin/env python3
"""Stream RGB video frames through the person matte model."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys

TOOLS = Path(__file__).resolve().parents[2] / '.tools'
WEIGHTS = os.environ.get('REELS_MATTE_WEIGHTS', str(TOOLS / 'models/matanyone2.pth'))
os.environ.setdefault('TORCH_HOME', str(TOOLS / 'cache/torch'))
os.environ['HF_HOME'] = str(TOOLS / 'cache/huggingface')
os.environ['HF_HUB_CACHE'] = str(TOOLS / 'cache/huggingface/hub')
os.environ['HUGGINGFACE_HUB_CACHE'] = os.environ['HF_HUB_CACHE']
os.environ['HF_ASSETS_CACHE'] = str(TOOLS / 'cache/huggingface/assets')
os.environ['HF_XET_CACHE'] = str(TOOLS / 'cache/huggingface/xet')
os.environ['HF_DATASETS_CACHE'] = str(TOOLS / 'cache/huggingface/datasets')
os.environ['HF_MODULES_CACHE'] = str(TOOLS / 'cache/huggingface/modules')
os.environ['TRANSFORMERS_CACHE'] = str(TOOLS / 'cache/huggingface/transformers')


def matte(frames, mask, max_size=720):
    import numpy as np
    import torch
    import torch.nn.functional as F
    from matanyone2.inference.inference_core import InferenceCore
    from hydra import compose, initialize_config_module
    from omegaconf import open_dict
    from matanyone2.model.matanyone2 import MatAnyone2
    from matanyone2.utils.inference_utils import gen_dilate, gen_erosion
    from matanyone2.utils.device import safe_autocast

    if max_size <= 0:
        raise ValueError('max size must be positive')
    if mask.ndim == 3:
        mask = mask[:, :, 3] if mask.shape[2] == 4 else mask[:, :, 0]
    if not np.any(mask):
        raise ValueError('empty mask')
    frames = iter(frames)
    first = next(frames)
    h, w = first.shape[:2]
    if mask.shape != (h, w):
        raise ValueError('mask size must match the video')
    scale = min(1.0, max_size / min(h, w))
    size = (int(h * scale), int(w * scale))
    device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')
    with torch.inference_mode(), safe_autocast():
        with initialize_config_module(config_module='matanyone2.config', version_base='1.3.2'):
            cfg = compose(config_name='eval_matanyone_config')
        with open_dict(cfg):
            cfg.weights = WEIGHTS
            cfg.model.pretrained_resnet = False
        model = MatAnyone2(cfg, single_object=True).to(device).eval()
        model.load_weights(torch.load(cfg.weights, map_location=device))
        processor = InferenceCore(model, cfg=model.cfg)
        initial = gen_erosion(gen_dilate(mask, 10, 10), 10, 10)
        initial = torch.from_numpy(initial).float().to(device)[None, None]
        initial = F.interpolate(initial, size=size, mode='nearest')[0, 0]

        def image(frame):
            x = torch.from_numpy(np.ascontiguousarray(frame)).permute(2, 0, 1).float()[None]
            if size != (h, w):
                x = F.interpolate(x, size=size, mode='area')
            return (x[0] / 255.).to(device)

        x = image(first)
        processor.step(x, initial, objects=[1])
        for _ in range(10):
            processor.step(x, first_frame_pred=True)
        result = processor.step(x, first_frame_pred=True)
        def alpha(output):
            a = processor.output_prob_to_mask(output)[None, None]
            if size != (h, w):
                a = F.interpolate(a, size=(h, w), mode='bilinear', align_corners=False)
            return (a[0, 0].clamp(0, 1).cpu().numpy() * 255).round().astype(np.uint8)
        yield alpha(result)
        del result, x, first, initial
        for frame in frames:
            x = image(frame)
            result = processor.step(x)
            yield alpha(result)
            del frame, x, result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('video', nargs='?')
    parser.add_argument('mask', nargs='?')
    parser.add_argument('out', nargs='?')
    parser.add_argument('--max-size', type=int, default=720)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.max_size <= 0 or (not args.check and not all((args.video, args.mask, args.out))) or (args.check and any((args.video, args.mask, args.out))):
        parser.error('provide a video, mask and output folder')
    if args.check:
        with contextlib.redirect_stdout(sys.stderr):
            import numpy as np
            frame = np.zeros((64, 64, 3), dtype=np.uint8)
            mask = np.zeros((64, 64), dtype=np.uint8)
            mask[16:48, 16:48] = 255
            next(matte(iter([frame]), mask, 720))
        print('OK')
        return 0
    import numpy as np
    from PIL import Image
    with Image.open(args.mask) as im:
        mask = np.asarray(im.getchannel('A') if 'A' in im.getbands() else im.convert('L'))
    if not np.any(mask):
        print('The first frame mask is empty.', file=sys.stderr)
        return 3
    probe = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:stream_side_data=rotation', '-of', 'json', args.video], text=True)
    stream = json.loads(probe)['streams'][0]
    w, h = stream['width'], stream['height']
    rotation = next((item['rotation'] for item in stream.get('side_data_list', []) if 'rotation' in item), 0)
    if abs(abs(float(rotation)) % 180 - 90) < 0.01:
        w, h = h, w
    proc = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', args.video, '-map', '0:v:0', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    def frames():
        size = w * h * 3
        while True:
            data = bytearray()
            while len(data) < size:
                chunk = proc.stdout.read(size - len(data))
                if not chunk:
                    break
                data.extend(chunk)
            if not data:
                break
            if len(data) != size:
                raise RuntimeError('incomplete video frame')
            yield np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)
    try:
        Path(args.out).mkdir(parents=True, exist_ok=True)
        for i, alpha in enumerate(matte(frames(), mask, args.max_size)):
            Image.fromarray(alpha).save(Path(args.out) / f'{i:04d}.png')
        if proc.wait():
            raise RuntimeError('video decoding failed')
    finally:
        proc.stdout.close()
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
    return 0


if __name__ == '__main__':
    sys.exit(main())
