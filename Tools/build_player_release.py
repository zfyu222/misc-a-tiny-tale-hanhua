"""Build the Windows release ZIP using the validated PAK and caption-only installer."""

import argparse
import json
from pathlib import Path
import sys


PROJECT = Path(__file__).resolve().parents[1]
WORKSPACE = PROJECT.parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--pak', type=Path, required=True)
    parser.add_argument('--download-url', required=True)
    parser.add_argument('--release-date', required=True)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    inputs = args.inputs.resolve()
    runtime = args.runtime.resolve()
    links = json.loads((PROJECT / 'Dispatch/release_links.json').read_text(encoding='utf-8-sig'))
    wrapper = inputs / 'video-install.ps1'
    wrapper.write_text((PROJECT / 'Tools/install_player_release.ps1').read_text(encoding='utf-8-sig'),
                       encoding='utf-8-sig')
    helpers = {
        'video-install.ps1': wrapper,
        'format-tools.json': PROJECT / 'Tools/release_ffmpeg.json',
        'caption-data.zip': inputs / 'caption-data.zip',
        'third-party.txt': PROJECT / 'Tools/release-third-party.txt',
    }
    if not (runtime / 'RenderCaptions.exe').is_file():
        raise FileNotFoundError('Build the portable caption renderer before packaging.')
    for path in sorted(runtime.rglob('*')):
        if path.is_file():
            helpers[f'RenderCaptions/{path.relative_to(runtime).as_posix()}'] = path
    for path in helpers.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    sys.path.insert(0, str(WORKSPACE / '.agents/skills/game-release-patch/scripts'))
    from create_release_patch import main as create

    target = 'MiscATinyTale/Content/Paks/MiscATinyTale_SC_P.pak'
    sys.argv = [
        'create_release_patch.py', '--project', str(PROJECT), '--version', '1.0',
        '--game-name', '奇妙小故事', '--chinese-name', '奇妙小故事',
        '--english-name', 'Misc. A Tiny Tale',
        '--introduction', '这是一款 3D 平台跳跃冒险游戏。两个小机器人巴迪和袋仔在村落间探索、收集金齿轮和散落的零件，帮居民解决难题，并追查一场爆炸的来龙去脉。',
        '--coverage', '简体中文剧情对话、任务、菜单、设置、教程、场景贴图及 10 段原声中文字幕过场。',
        '--game-version', '1.0.5 (Build 19456627)', '--platform', 'Steam Windows',
        '--steam-url', 'https://store.steampowered.com/app/1308940/',
        '--download-url', args.download_url, '--mirror-url', links['mirror_url'],
        '--share-name', links['share_name'], '--release-date', args.release_date,
        '--install', '解压到 MiscATinyTale.exe 所在文件夹，双击“安装汉化.cmd”。',
        '--upgrade', '覆盖解压新版补丁后，双击“安装汉化.cmd”。',
        '--uninstall', '双击“卸载汉化.cmd”。',
        '--installer-config', str(inputs / 'installer-config.json'),
        '--installer-entry', 'video-install.ps1',
        '--include', f'{args.pak.resolve()}={target}',
    ]
    for destination, source in helpers.items():
        sys.argv.extend(('--installer-auxiliary', f'{source}=汉化工具/{destination}'))
    if args.dry_run:
        sys.argv.append('--dry-run')
    return create()


if __name__ == '__main__':
    raise SystemExit(main())
