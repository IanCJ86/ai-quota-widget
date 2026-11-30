"""Render public README assets from synthetic data, never personal accounts.

Run: python tests/render_readme.py
Uses the real GUI on a private desktop; default screenshots are native 200%
DPI (configurable), not enlarged bitmaps. No desktop switching or real
tray/network queries.
"""
from render_themes import capture, UITests, monitor, patch
from pathlib import Path
import argparse
import time
from PIL import Image


def save_theme_gif(frames, path):
    # GIF logical canvas must fit the largest theme; otherwise taller skins
    # lose their bottom controls when the first frame happens to be shorter.
    size = (max(f.width for f in frames), max(f.height for f in frames))
    padded = []
    try:
        for frame in frames:
            canvas = Image.new('RGB', size, frame.getpixel((0, 0)))
            canvas.paste(frame, (0, 0))
            padded.append(canvas)
        padded[0].save(path, save_all=True, append_images=padded[1:],
                       duration=1400, loop=0, disposal=2)
    finally:
        for canvas in padded:
            canvas.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'docs' / 'images')
    parser.add_argument('--dpi-percent', type=int, choices=(100, 150, 200, 300, 400),
                        default=200, help='Native UI rendering scale; no bitmap enlargement')
    args = parser.parse_args()
    output = args.output
    dpi = 96 * args.dpi_percent // 100
    output.mkdir(parents=True, exist_ok=True)
    fixture = UITests()
    with patch.object(monitor.ctypes.windll.user32, 'GetDpiForSystem', return_value=dpi):
        fixture.setUp()
    frames = []
    try:
        with patch.object(monitor.ctypes.windll.user32, 'GetDpiForWindow', return_value=dpi):
            app = fixture.app
            app.show_antigravity.set(True)
            app._apply_visibility(persist=False)
            monitor.CFG.update(
                kimi_plan_name='Andante', codex_plan_name='Pro 20x',
                antigravity_plan_name='Pro',
                renew_kimi='10-15', renew_codex='10-20', renew_antigravity='10-28',
            )
            app.root.attributes('-alpha', 1.0)
            now = time.time()
            from datetime import datetime, timezone
            import quota_antigravity as ag
            ag_reset = ag.parse_ag_reset({
                'data': {
                    'latest_reset': {
                        'reset_type': 'full', 'scope': 'all',
                        'announced_at': datetime.fromtimestamp(now - 2 * 86400, tz=timezone.utc).isoformat(),
                        'verification': 'provisional',
                    }
                },
                'meta': {'generated_at': datetime.fromtimestamp(now - 120, tz=timezone.utc).isoformat()},
            }, now=now)
            fixtures = {
                'kimi': dict(k_plan='Andante', k5_pct=62, k5_reset=now+7200,
                             kw_pct=85, kw_reset=now+86400*4),
                'codex': dict(c_plan='Pro', cw_pct=72, cw_reset=now+86400*5,
                              cr_credit_count=1, cr_credit_expiry=now+86400*20),
                'antigravity': dict(a_plan='Pro', a5_pct=86, a5_reset=now+10800, a5_disabled=False,
                                    aw_pct=94, aw_reset=now+86400*5,
                                    a3p_pct=68, a3p_reset=now+86400*3, a3p5_pct=42,
                                    a_credits=42.0, a_credits_enabled=True),
                'ag_reset': ag_reset,
                'deepseek': dict(ds_balance=128.50, ds_spend=2.35, ds_currency='CNY',
                                 ds_spend_day=monitor.date.today().isoformat()),
                'main': dict(cr_main_phase='quiet', cr_main24=None, cr_main48=None,
                             cr_main_updated=now-120, cr_main_at=now),
                'tokens': dict(ds_tokens_day=monitor.date.today().isoformat(),
                               ds_tokens_total=12500000),
            }
            with patch.object(monitor, 'available_sources', return_value={
                'kimi': True, 'codex': True, 'glm': False, 'deepseek': True,
                'antigravity': True, 'main': True, 'ag_reset': True, 'tokens': True,
            }):
                for source, data in fixtures.items():
                    app._on_result(source, {'ok': True, 'data': data}, {})
                # Default hero preview: Obsidian + Micro
                app._set_layout('micro')
                app._set_theme('obsidian')
                app.root.update(); app._fit(); app.root.update()
                capture(app.root, output / 'hero.png')
                # Dock preview: Obsidian + Dock
                app._set_layout('dock')
                app._set_theme('obsidian')
                app.root.update(); app._fit(); app.root.update()
                capture(app.root, output / 'dock.png')
                # Bento previews across all 4 flagship + 6 classic themes
                app._set_layout('bento')
                for theme in ('obsidian', 'porcelain', 'amber', 'terminal',
                              'dark', 'light', 'steam', 'fuel', 'ink', 'glass'):
                    app._set_theme(theme)
                    app.root.update(); app._fit(); app.root.update()
                    path = output / (theme + '.png')
                    capture(app.root, path)
                    if theme in ('obsidian', 'porcelain', 'amber', 'terminal'):
                        with Image.open(path) as image:
                            frames.append(image.convert('RGB'))
                save_theme_gif(frames, output / 'themes.gif')
                print('Rendered micro hero, dock, 4 flagship + 6 classic themes with synthetic data')
    finally:
        fixture.tearDown()
        for frame in frames:
            frame.close()


if __name__ == '__main__':
    main()
