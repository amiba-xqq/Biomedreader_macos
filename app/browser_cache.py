"""Clear only regenerable caches owned by the in-app browser profiles."""

import os
import shutil
import stat
from pathlib import Path


QT_CACHE_ROOTS = ('website_cache', 'article_web_cache')
QT_PROFILE_ROOTS = ('website_session', 'article_web_session')
WEBVIEW_ROOT = Path('preprint_webview_session') / 'EBWebView'
CACHE_NAMES = (
    'Cache', 'Code Cache', 'GPUCache', 'DawnCache', 'DawnGraphiteCache',
    'DawnWebGPUCache', 'ShaderCache', 'GrShaderCache', 'GraphiteDawnCache',
    'Media Cache', 'Shared Dictionary',
)


def browser_busy(window):
    website = window.results.website
    article = window.ai_manager.article_reader
    return bool(website.active or article.active or article.queue)


def release_browser_handles(window):
    """Destroy idle Qt pages before removing their on-disk caches."""
    from shiboken6 import delete

    website = window.results.website
    article = window.ai_manager.article_reader
    website.end_search()
    for browser in (website, article):
        dialog = browser.dialog
        if dialog is not None:
            # The page is a child of the view and must be destroyed before the profile.
            delete(browser.view)
            delete(dialog)
            browser.dialog = browser.view = browser.profile = None


def checked_entry(path):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode)
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('包含链接或重解析点')
    return info


def cache_size(root, relative):
    path = root
    for part in relative.parts:
        path = path / part
        if not stat.S_ISDIR(checked_entry(path).st_mode):
            raise ValueError('预期位置不是缓存文件夹')
    if path.resolve() != root / relative:
        raise ValueError('缓存文件夹路径异常')

    def walk_error(error):
        raise error

    size = 0
    for directory, dirs, files in os.walk(path, followlinks=False, onerror=walk_error):
        for name in dirs + files:
            item = checked_entry(Path(directory) / name)
            if stat.S_ISREG(item.st_mode):
                size += item.st_size
    return size


def clean_browser_cache(directory):
    root = Path(directory).resolve(strict=True)
    targets = [Path(name) for name in QT_CACHE_ROOTS]
    targets += [Path(profile) / name for profile in QT_PROFILE_ROOTS for name in CACHE_NAMES]
    # Older 2.3.1 builds may have left caches from the experimental native browser.
    targets += [profile / name for profile in (WEBVIEW_ROOT, WEBVIEW_ROOT / 'Default') for name in CACHE_NAMES]

    report = dict(bytes_removed=0, directories_removed=0, warnings=[])
    for relative in targets:
        try:
            size = cache_size(root, relative)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            report['warnings'].append(f'已跳过内置浏览器缓存 {relative.as_posix()}（{error}）。')
            continue
        try:
            shutil.rmtree(root / relative)
        except OSError:
            report['warnings'].append(f'内置浏览器缓存 {relative.as_posix()} 未完全清除。请关闭其它刊禾窗口后重试。')
        else:
            report['bytes_removed'] += size
            report['directories_removed'] += 1
    return report
