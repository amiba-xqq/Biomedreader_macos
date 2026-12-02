"""Channel positions shared by the TIFF parameter form and analysis scripts."""
import json
from pathlib import Path


def channel_layout(meta, name):
    try:
        channels = sorted((int(item['channel']), str(item['lut_name']).strip().lower())
                          for item in meta['channels'])
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError(f'{name} 缺少有效的通道元数据。请重新导出合并图与独立通道。') from error
    if not 2 <= len(channels) <= 6 or sum(color == 'blue' for _, color in channels) != 1:
        raise ValueError(f'{name} 需要 2–6 个通道，其中一个必须是蓝色 DAPI。')
    if any(number < 1 or not color for number, color in channels) or len(dict(channels)) != len(channels):
        raise ValueError(f'{name} 的通道编号或颜色无效。')
    return channels


def scan_layout(directory, test, cancelled):
    import tifffile
    from ddrimage_output import generated_images

    root = Path(directory).expanduser().resolve()
    if not root.is_dir():
        raise ValueError('请选择有效的 TIFF 母文件夹。')
    outputs = generated_images(root)
    folders = sorted((p for p in root.iterdir() if p.is_dir() and not p.name.startswith('.')),
                     key=lambda p: p.name.casefold())
    layout = None
    for folder in folders[:1] if test else folders:
        if folder.resolve().parent != root:
            raise ValueError('请选择不含目录链接的 TIFF 母文件夹。')
        for path in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
            if cancelled.is_set():
                return None
            if (path in outputs or not path.is_file() or path.suffix.lower() != '.tif'
                    or path.name.lower().endswith(('foci.tif', 'level.tif'))):
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f'无法读取链接文件 {path.name}。')
            with tifffile.TiffFile(path) as tif:
                meta = json.loads(tif.pages[0].description or '{}')
                pages = len(tif.pages)
            if not isinstance(meta, dict):
                raise ValueError(f'{path.name} 缺少通道元数据。')
            if 'exported_channel' in meta:
                continue
            actual = channel_layout(meta, path.name)
            if layout is not None and layout != actual:
                raise ValueError('图片的通道编号或颜色不一致，请按相同的通道布局分开统计。')
            for number, _ in actual:
                if cancelled.is_set():
                    return None
                channel_path = path.with_name(f'{path.stem}_channel{number}.tif')
                if channel_path.is_symlink() or not channel_path.resolve().is_relative_to(root):
                    raise ValueError(f'无法读取链接文件 {channel_path.name}。')
                if not channel_path.is_file():
                    raise ValueError(f'{path.name} 缺少通道 {number} 的独立 TIFF。')
                with tifffile.TiffFile(channel_path) as tif:
                    info = json.loads(tif.pages[0].description or '{}')
                    if len(tif.pages) != pages or not isinstance(info, dict) or info.get('exported_channel') != number:
                        raise ValueError(f'{channel_path.name} 的页数或通道编号与合并图不一致。')
            layout = actual
            if test:
                return layout
    if layout is None:
        raise ValueError('未找到合并 TIFF。请选择包含各分组子文件夹的母文件夹。')
    return layout


def image_parameters(channels, settings, dapi_adjust, protein_adjustments, thresholds=()):
    adjustments, limits = {}, {}
    if settings is not None:
        if {str(number): color for number, color in channels} != {
                key: value['color'] for key, value in settings.items()}:
            raise ValueError('图片通道布局已变化，请重新选择输入文件夹。')
    protein_index = 0
    for number, color in channels:
        is_dapi = color == 'blue'
        default = dapi_adjust if is_dapi else protein_adjustments[protein_index]
        setting = settings[str(number)] if settings is not None else {}
        adjustments[number] = {**default, **setting.get('adjust', {})}
        if not is_dapi:
            if thresholds:
                limits[number] = setting.get('threshold', thresholds[protein_index])
            protein_index += 1
    return adjustments, limits


def colorize_adjusted(rgb, intensity, color):
    import numpy as np
    from PIL import ImageColor

    peak = rgb.max(axis=-1, keepdims=True)
    # Pixels raised from black have no original hue. Use the channel tint for them.
    brightest = rgb.reshape(-1, 3)[peak.argmax()]
    if not brightest.any():
        try:
            brightest = np.asarray(ImageColor.getrgb(color))[:3]
        except ValueError:
            brightest = np.ones(3)
    tint = brightest / max(1, brightest.max())
    hue = np.divide(rgb, peak, out=np.broadcast_to(tint, rgb.shape).copy(), where=peak > 0)
    return np.rint(hue * intensity[..., None]).astype(np.uint8)
