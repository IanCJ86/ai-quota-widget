"""Ten UI themes (4 redesigned flagship + 6 preserved classic Codex themes) and 3 layouts.

Importing this module creates no windows or services.
"""

TRANSP_KEY = "#010102"  # never enabled as a click-through colorkey

THEME_ALIASES = {}

DEFAULT_THEME = "obsidian"
DEFAULT_LAYOUT = "micro"

LAYOUT_ORDER = ("micro", "bento", "dock")
LAYOUT_LABELS = {
    "micro": "极简微窗 · 超小巧",
    "bento": "卡片驾驶舱 · Bento",
    "dock": "横向贴边条 · HUD",
}
LAYOUT_SHORT = {
    "micro": "极简",
    "bento": "卡片",
    "dock": "横条",
}
LAYOUT_CHOICES = tuple((LAYOUT_LABELS[k], k) for k in LAYOUT_ORDER)


def resolve_theme(name):
    if name in THEMES:
        return name
    return THEME_ALIASES.get(name, DEFAULT_THEME)


def resolve_layout(name):
    return name if name in LAYOUT_LABELS else DEFAULT_LAYOUT


def _classic_theme(
    tid, label, style, dark, radius, micro_radius,
    bg, bg_top, bg_bot, card, card_top, card_bot, well, btn, btn_hov,
    border, track, fg_text, fg_sub, fg_dim, accent, brands,
    warning, danger, radar_up, radar_down,
    glow_a=None, glow_b=None, specular=None, shadow=None, ink=None, rivet=None,
):
    kimi, glm, codex, antigravity, deepseek = brands
    t = {
        "ID": tid,
        "LABEL": label,
        "SHORT": label,
        "CLASSIC": True,
        "DARK": dark,
        "STYLE": style,
        "RADIUS": radius,
        "MICRO_RADIUS": micro_radius,
        "BG": bg,
        "BG_TOP": bg_top,
        "BG_BOTTOM": bg_bot,
        "GLOW_A": glow_a,
        "GLOW_B": glow_b,
        "BG_CARD": card,
        "BG_CARD_TOP": card_top,
        "BG_CARD_BOT": card_bot,
        "BG_WELL": well,
        "BG_BTN": btn,
        "BG_BTN_HOVER": btn_hov,
        "BORDER": border,
        "SPECULAR": specular,
        "SHADOW": shadow,
        "TRACK": track,
        "FG_TEXT": fg_text,
        "FG_SUB": fg_sub,
        "FG_DIM": fg_dim,
        "ACCENT": accent,
        "WARNING": warning,
        "DANGER": danger,
        "RADAR_UP": radar_up,
        "RADAR_DOWN": radar_down,
        "BRANDS": {
            "Kimi": kimi,
            "GLM": glm,
            "Codex": codex,
            "Antigravity": antigravity,
            "DeepSeek": deepseek,
        },
        "KIMI_SOFT": kimi,
        "GLM_SOFT": glm,
        "CODEX_SOFT": codex,
        "ANTIGRAVITY_SOFT": antigravity,
        "DEEPSEEK_SOFT": deepseek,
    }
    if ink:
        t["INK"] = ink
    if rivet:
        t["RIVET"] = rivet
    return t


# Every primary text/dim/warning/danger/brand color is calibrated for WCAG AA (>= 4.5:1)
# against BG_CARD. Each theme drives distinct geometry, framing, meter rendering, and font style.
THEMES = {
    # ---- 4 Redesigned Flagship Styles ----
    "obsidian": {
        "ID": "obsidian",
        "LABEL": "暗夜流体 · 玻璃流光",
        "SHORT": "暗夜流体",
        "DARK": True,
        "STYLE": "glass",
        "RADIUS": 14,
        "MICRO_RADIUS": 8,
        "BG": "#090D16",
        "BG_TOP": "#0E1526",
        "BG_BOTTOM": "#070A12",
        "GLOW_A": (56, 139, 253, 42),
        "GLOW_B": (34, 211, 238, 28),
        "BG_CARD": "#121826",
        "BG_CARD_TOP": "#182135",
        "BG_CARD_BOT": "#101624",
        "BG_WELL": "#0C111C",
        "BG_BTN": "#1A2236",
        "BG_BTN_HOVER": "#273452",
        "BORDER": "#25314D",
        "SPECULAR": (255, 255, 255, 32),
        "SHADOW": (0, 0, 0, 95),
        "TRACK": "#1E2940",
        "FG_TEXT": "#F8FAFC",
        "FG_SUB": "#CBD5E1",
        "FG_DIM": "#94A3B8",
        "ACCENT": "#7DD3FC",
        "WARNING": "#FBBF24",
        "DANGER": "#FB7185",
        "RADAR_UP": "#FB7185",
        "RADAR_DOWN": "#34D399",
        "BRANDS": {
            "Kimi": "#60A5FA",
            "GLM": "#C084FC",
            "Codex": "#2DD4BF",
            "Antigravity": "#38BDF8",
            "DeepSeek": "#818CF8",
        },
        "KIMI_SOFT": "#60A5FA",
        "GLM_SOFT": "#C084FC",
        "CODEX_SOFT": "#2DD4BF",
        "ANTIGRAVITY_SOFT": "#38BDF8",
        "DEEPSEEK_SOFT": "#818CF8",
    },
    "porcelain": {
        "ID": "porcelain",
        "LABEL": "瑞士白瓷 · 网格标尺",
        "SHORT": "瑞士白瓷",
        "DARK": False,
        "STYLE": "swiss",
        "RADIUS": 4,
        "MICRO_RADIUS": 3,
        "BG": "#F2EFE9",
        "BG_TOP": "#F6F4EF",
        "BG_BOTTOM": "#ECE8E0",
        "GLOW_A": None,
        "GLOW_B": None,
        "BG_CARD": "#FFFFFF",
        "BG_CARD_TOP": "#FFFFFF",
        "BG_CARD_BOT": "#FCFBF9",
        "BG_WELL": "#F3F1EC",
        "BG_BTN": "#E6E2D8",
        "BG_BTN_HOVER": "#D5CFC2",
        "BORDER": "#D2CCC0",
        "INK": "#161614",
        "SPECULAR": None,
        "SHADOW": (20, 18, 14, 16),
        "TRACK": "#E3DFD6",
        "FG_TEXT": "#141413",
        "FG_SUB": "#3A3935",
        "FG_DIM": "#5B5850",
        "ACCENT": "#1D4ED8",
        "WARNING": "#B45309",
        "DANGER": "#B91C1C",
        "RADAR_UP": "#B91C1C",
        "RADAR_DOWN": "#047857",
        "BRANDS": {
            "Kimi": "#1D4ED8",
            "GLM": "#7E22CE",
            "Codex": "#0F766E",
            "Antigravity": "#0369A1",
            "DeepSeek": "#3730A3",
        },
        "KIMI_SOFT": "#1D4ED8",
        "GLM_SOFT": "#7E22CE",
        "CODEX_SOFT": "#0F766E",
        "ANTIGRAVITY_SOFT": "#0369A1",
        "DEEPSEEK_SOFT": "#3730A3",
    },
    "amber": {
        "ID": "amber",
        "LABEL": "黑金仪盘 · 硬件刻度",
        "SHORT": "黑金仪盘",
        "DARK": True,
        "STYLE": "instrument",
        "RADIUS": 8,
        "MICRO_RADIUS": 4,
        "BG": "#0E0F12",
        "BG_TOP": "#14151A",
        "BG_BOTTOM": "#0B0C0E",
        "GLOW_A": (245, 158, 11, 20),
        "GLOW_B": None,
        "BG_CARD": "#18191E",
        "BG_CARD_TOP": "#1E1F26",
        "BG_CARD_BOT": "#14151A",
        "BG_WELL": "#0B0C0F",
        "BG_BTN": "#23242C",
        "BG_BTN_HOVER": "#31333E",
        "BORDER": "#34322E",
        "RIVET": "#52493A",
        "SPECULAR": (245, 198, 108, 42),
        "SHADOW": (0, 0, 0, 120),
        "TRACK": "#26262E",
        "FG_TEXT": "#F6F3EA",
        "FG_SUB": "#D6D1C4",
        "FG_DIM": "#A09A8E",
        "ACCENT": "#F59E0B",
        "WARNING": "#FBBF24",
        "DANGER": "#F87171",
        "RADAR_UP": "#F87171",
        "RADAR_DOWN": "#34D399",
        "BRANDS": {
            "Kimi": "#93C5FD",
            "GLM": "#D8B4FE",
            "Codex": "#F5B942",
            "Antigravity": "#5EEAD4",
            "DeepSeek": "#A5B4FC",
        },
        "KIMI_SOFT": "#93C5FD",
        "GLM_SOFT": "#D8B4FE",
        "CODEX_SOFT": "#F5B942",
        "ANTIGRAVITY_SOFT": "#5EEAD4",
        "DEEPSEEK_SOFT": "#A5B4FC",
    },
    "terminal": {
        "ID": "terminal",
        "LABEL": "极客终端 · 矩阵 HUD",
        "SHORT": "极客终端",
        "DARK": True,
        "STYLE": "terminal",
        "RADIUS": 2,
        "MICRO_RADIUS": 1,
        "BG": "#05090C",
        "BG_TOP": "#070D12",
        "BG_BOTTOM": "#04070A",
        "GLOW_A": None,
        "GLOW_B": None,
        "BG_CARD": "#0A1117",
        "BG_CARD_TOP": "#0B131A",
        "BG_CARD_BOT": "#090F14",
        "BG_WELL": "#060B10",
        "BG_BTN": "#0E1A24",
        "BG_BTN_HOVER": "#162A3A",
        "BORDER": "#183042",
        "BRACKET": "#38BDF8",
        "SPECULAR": None,
        "SHADOW": None,
        "TRACK": "#122330",
        "FG_TEXT": "#E2F4FF",
        "FG_SUB": "#9BD2EB",
        "FG_DIM": "#6CA0B8",
        "ACCENT": "#38BDF8",
        "WARNING": "#FACC15",
        "DANGER": "#FB7185",
        "RADAR_UP": "#FB7185",
        "RADAR_DOWN": "#4ADE80",
        "BRANDS": {
            "Kimi": "#60A5FA",
            "GLM": "#C084FC",
            "Codex": "#2DD4BF",
            "Antigravity": "#38BDF8",
            "DeepSeek": "#A78BFA",
        },
        "KIMI_SOFT": "#60A5FA",
        "GLM_SOFT": "#C084FC",
        "CODEX_SOFT": "#2DD4BF",
        "ANTIGRAVITY_SOFT": "#38BDF8",
        "DEEPSEEK_SOFT": "#A78BFA",
    },
    # ---- 6 Preserved Classic Codex Themes ----
    "dark": _classic_theme(
        "dark", "月之暗面", "glass", True, 12, 7,
        "#0C1017", "#101622", "#090C12", "#151B26", "#1A2230", "#131822",
        "#0F141D", "#1B2332", "#263247", "#253145", "#232E40",
        "#F1F5F9", "#CBD5E1", "#97A6BD", "#9EC5FF",
        ("#82BCFF", "#C7A8FF", "#74E5BA", "#6EE7F9", "#99B8FF"),
        "#F6BE58", "#FF8787", "#FF9FA8", "#7EE2B8",
        glow_a=(130, 188, 255, 24), specular=(255, 255, 255, 24), shadow=(0, 0, 0, 88),
    ),
    "light": _classic_theme(
        "light", "月之亮面", "glass", False, 12, 7,
        "#EDF2F8", "#F4F7FB", "#E6EDF6", "#FFFFFF", "#FFFFFF", "#F8FAFD",
        "#F1F5FA", "#E2EAF4", "#D0DDEC", "#D3DFEC", "#E4ECF5",
        "#122033", "#334155", "#516075", "#1F57A4",
        ("#1D57A8", "#6B3FA0", "#0E7054", "#0B6B84", "#2F4FB0"),
        "#945300", "#BE2436", "#B54D58", "#2F7A58",
        glow_a=(59, 130, 246, 14), specular=(255, 255, 255, 210), shadow=(18, 32, 51, 20),
    ),
    "steam": _classic_theme(
        "steam", "蒸汽算力机", "instrument", True, 8, 4,
        "#1A140F", "#211912", "#140F0B", "#282018", "#30261C", "#231B14",
        "#19130E", "#35291E", "#463728", "#9E7B45", "#3D3023",
        "#FFEDC2", "#E6D2A8", "#CFB791", "#F0BE67",
        ("#F4D18B", "#E9BE8C", "#D4DD8C", "#98E0D0", "#F3D595"),
        "#FFC16B", "#FF9482", "#FF9FA8", "#7EE2B8",
        glow_a=(240, 190, 103, 24), specular=(240, 190, 103, 56), shadow=(0, 0, 0, 110),
        rivet="#B38D52",
    ),
    "fuel": _classic_theme(
        "fuel", "Token 加油站", "instrument", True, 8, 4,
        "#0C1921", "#10212B", "#091319", "#142630", "#19303D", "#11212A",
        "#0C1A22", "#1C3543", "#264759", "#2C4957", "#203A47",
        "#F4F8E8", "#D2E2D8", "#A9C1CB", "#DFF26D",
        ("#9EDCFF", "#D0BEFF", "#DFF26D", "#78F0E4", "#A8D4FF"),
        "#FFD178", "#FF988C", "#FF9FA8", "#7EE2B8",
        glow_a=(223, 242, 109, 20), specular=(223, 242, 109, 44), shadow=(0, 0, 0, 105),
        rivet="#4B7487",
    ),
    "ink": _classic_theme(
        "ink", "电子墨水账本", "swiss", False, 4, 3,
        "#EAE4D8", "#EFEAE0", "#E3DDD0", "#F7F3EA", "#F9F6EE", "#F3EEE4",
        "#ECE7DC", "#DFD9CC", "#CFC8B8", "#C2BCB0", "#DED8CB",
        "#1F2421", "#3B4039", "#52574D", "#2F3B31",
        ("#27496D", "#573B6E", "#255240", "#1D5563", "#2F4169"),
        "#7D4E08", "#A12B2B", "#B54D58", "#2F7A58",
        shadow=(31, 36, 33, 14), ink="#2F3B31",
    ),
    "glass": _classic_theme(
        "glass", "毛玻璃", "glass", True, 14, 8,
        "#121622", "#171D2E", "#0E121C", "#1B2133", "#212940", "#171D2D",
        "#131826", "#232B42", "#2F3A59", "#2D3752", "#28324A",
        "#F3F6FC", "#CBD5E1", "#9AA8C2", "#7CC4FF",
        ("#7CB8FF", "#C4A5FF", "#6EE7B7", "#67E8F9", "#93B4FF"),
        "#FBBF24", "#FB7185", "#FF9FA8", "#7EE2B8",
        glow_a=(124, 196, 255, 32), glow_b=(196, 165, 255, 20),
        specular=(255, 255, 255, 36), shadow=(0, 0, 0, 95),
    ),
}

FLAGSHIP_THEMES = ("obsidian", "porcelain", "amber", "terminal")
CLASSIC_THEMES = ("dark", "light", "steam", "fuel", "ink", "glass")
THEME_ORDER = FLAGSHIP_THEMES + CLASSIC_THEMES
THEME_CHOICES = tuple((THEMES[k]["LABEL"], k) for k in THEME_ORDER)

# Fallback module-level constants for dialogs and menus.
BG = THEMES[DEFAULT_THEME]["BG"]
BG_CARD = THEMES[DEFAULT_THEME]["BG_CARD"]
FG_DIM = THEMES[DEFAULT_THEME]["FG_DIM"]
FG_TEXT = THEMES[DEFAULT_THEME]["FG_TEXT"]
KIMI_BLUE = THEMES[DEFAULT_THEME]["KIMI_SOFT"]
CODEX_NEUTRAL = THEMES[DEFAULT_THEME]["CODEX_SOFT"]
KIMI_BLUE_SOFT = KIMI_BLUE
CODEX_NEUTRAL_SOFT = CODEX_NEUTRAL
GLM_PURPLE = THEMES[DEFAULT_THEME]["GLM_SOFT"]
GLM_PURPLE_SOFT = GLM_PURPLE
ANTIGRAVITY_CYAN = THEMES[DEFAULT_THEME]["ANTIGRAVITY_SOFT"]
ANTIGRAVITY_SOFT = ANTIGRAVITY_CYAN
DEEPSEEK_BLUE = THEMES[DEFAULT_THEME]["DEEPSEEK_SOFT"]
DEEPSEEK_SOFT = DEEPSEEK_BLUE

FONT_FAMILY = "Microsoft YaHei UI"
FONT_TITLE = (FONT_FAMILY, 9, "bold")
FONT_TEXT = (FONT_FAMILY, 8)
FONT_VALUE = (FONT_FAMILY, 8, "bold")
FONT_STATUS = (FONT_FAMILY, 8)
FONT_HINT = (FONT_FAMILY, 8)
MONEY_PAD = "\u2002"
TITLE_MAX_PX = 220
TITLE_RESERVE_MAX = 40
TITLE_GAP = 8
TITLE_SLACK = 6

PLAN_PRESETS = {
    "kimi": ["Andante", "Moderato", "Allegretto", "Allegro"],
    "codex": ["Go", "Plus", "Pro 5x", "Pro 20x"],
    "glm": ["Lite", "Pro", "Max"],
    "antigravity": ["Free", "Plus", "Pro", "Ultra"],
}
PLAN_CFG_KEY = {
    "kimi": "kimi_plan_name",
    "codex": "codex_plan_name",
    "glm": "glm_plan_name",
    "antigravity": "antigravity_plan_name",
}
