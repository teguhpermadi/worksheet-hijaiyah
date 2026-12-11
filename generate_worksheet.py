#!/usr/bin/env python3
"""Generate printable Hijaiyah worksheets as an A4 PDF."""

from __future__ import annotations

import argparse
import os
import random
from functools import lru_cache
from pathlib import Path

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


LETTERS = [
    ("ا", "Alif"),
    ("ب", "Ba"),
    ("ت", "Ta"),
    ("ث", "Tsa"),
    ("ج", "Jim"),
    ("ح", "Ha"),
    ("خ", "Kha"),
    ("د", "Dal"),
    ("ذ", "Dzal"),
    ("ر", "Ra"),
    ("ز", "Zai"),
    ("س", "Sin"),
    ("ش", "Syin"),
    ("ص", "Shad"),
    ("ض", "Dhad"),
    ("ط", "Tha"),
    ("ظ", "Zha"),
    ("ع", "Ain"),
    ("غ", "Ghain"),
    ("ف", "Fa"),
    ("ق", "Qaf"),
    ("ك", "Kaf"),
    ("ل", "Lam"),
    ("م", "Mim"),
    ("ن", "Nun"),
    ("ه", "Ha"),
    ("و", "Wau"),
    ("ي", "Ya"),
]

BLACK = colors.HexColor("#171717")
GRAY = colors.HexColor("#B8B8B8")
LIGHT_GRAY = colors.HexColor("#D4D4D4")
PAGE_W, PAGE_H = A4
FIND_GROUP_SIZE = 7
DOT_STEP = 14
DOT_RADIUS = 1.55


def shape_arabic(text: str) -> str:
    return get_display(arabic_reshaper.reshape(text))


def find_font(bold: bool = False) -> Path:
    candidates = (
        [
            Path(r"C:\Windows\Fonts\arialbd.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/Library/Fonts/Arial Bold.ttf"),
        ]
        if bold
        else [
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/Library/Fonts/Arial.ttf"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "Font TTF dengan dukungan Arab tidak ditemukan. "
        "Gunakan --regular-font dan --bold-font untuk menentukan nama font atau lokasinya."
    )


def normalized_font_name(value: str) -> str:
    return "".join(character for character in value.casefold() if character.isalnum())


@lru_cache(maxsize=1)
def local_font_files() -> tuple[Path, ...]:
    project_dir = Path(__file__).resolve().parent
    font_dirs = [
        project_dir / "fonts",
        Path.cwd() / "fonts",
        Path.home() / ".fonts",
        Path.home() / ".local" / "share" / "fonts",
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        Path("/Library/Fonts"),
        Path("/System/Library/Fonts"),
        Path.home() / "Library" / "Fonts",
    ]
    if os.name == "nt":
        windows_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        font_dirs.extend(
            [
                windows_dir / "Fonts",
                Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
            ]
        )

    files = set()
    for directory in font_dirs:
        if directory.is_dir():
            files.update(
                path for path in directory.rglob("*") if path.is_file() and path.suffix.casefold() == ".ttf"
            )
    return tuple(sorted(files, key=lambda path: str(path).casefold()))


def resolve_font(font_name_or_path: str | None, default: Path, purpose: str) -> Path:
    if not font_name_or_path:
        return default

    requested_path = Path(font_name_or_path).expanduser()
    if requested_path.is_file():
        return requested_path
    if requested_path.is_absolute() or requested_path.parent != Path("."):
        raise FileNotFoundError(f"File font untuk {purpose} tidak ditemukan: {requested_path}")

    requested_name = normalized_font_name(requested_path.stem)
    if not requested_name:
        raise FileNotFoundError(f"Nama font untuk {purpose} tidak valid: {font_name_or_path!r}")

    name_variants = {requested_name}
    if "bold" in requested_name:
        name_variants.add(requested_name.replace("bold", "bd"))

    matches = [
        path
        for path in local_font_files()
        if any(normalized_font_name(path.stem).startswith(name) for name in name_variants)
    ]
    if matches:
        def match_priority(path: Path) -> tuple[int, str]:
            stem = normalized_font_name(path.stem)
            suffix = stem[len(requested_name) :]
            preferred_style = suffix.startswith(("regular", "normal", "book", "medium"))
            return (0 if stem in name_variants else 1 if preferred_style else 2, str(path).casefold())

        return min(matches, key=match_priority)

    raise FileNotFoundError(
        f"Font {font_name_or_path!r} untuk {purpose} tidak ditemukan. "
        "Gunakan nama file/family font yang terpasang, atau berikan path ke file TTF."
    )


def register_fonts(font_path: Path, bold_path: Path) -> None:
    pdfmetrics.registerFont(TTFont("Worksheet", str(font_path)))
    pdfmetrics.registerFont(TTFont("Worksheet-Bold", str(bold_path)))


def draw_centered(
    canvas: Canvas,
    text: str,
    center_x: float,
    baseline_y: float,
    font: str,
    size: float,
    color: colors.Color = BLACK,
) -> None:
    canvas.setFont(font, size)
    canvas.setFillColor(color)
    canvas.drawCentredString(center_x, baseline_y, text)


def draw_heading(canvas: Canvas, title: str, subtitle: str) -> None:
    draw_centered(canvas, title.upper(), PAGE_W / 2, PAGE_H - 66, "Worksheet-Bold", 24)
    draw_centered(canvas, subtitle, PAGE_W / 2, PAGE_H - 94, "Worksheet", 13)


def rounded_box(
    canvas: Canvas,
    x: float,
    y: float,
    width: float,
    height: float,
    radius: float = 10,
) -> None:
    canvas.setStrokeColor(BLACK)
    canvas.setLineWidth(1.3)
    canvas.roundRect(x, y, width, height, radius, stroke=1, fill=0)


def draw_arabic_glyph(
    canvas: Canvas,
    character: str,
    center_x: float,
    center_y: float,
    width: float,
    height: float,
    font_path: Path,
    outline: bool = False,
) -> None:
    pixel_ratio = 4
    image_width = max(1, round(width * pixel_ratio))
    image_height = max(1, round(height * pixel_ratio))
    font = ImageFont.truetype(str(font_path), 1200)
    bounds = font.getbbox(character)
    glyph_width = bounds[2] - bounds[0]
    glyph_height = bounds[3] - bounds[1]
    if glyph_width <= 0 or glyph_height <= 0:
        raise ValueError(
            f"Font {font_path.name!r} tidak memiliki glyph Arab untuk huruf {character!r}."
        )
    padding = 12
    glyph = Image.new("L", (glyph_width + padding * 2, glyph_height + padding * 2), 0)
    ImageDraw.Draw(glyph).text(
        (padding - bounds[0], padding - bounds[1]),
        character,
        font=font,
        fill=255,
    )

    max_glyph_width = round(image_width * 0.86)
    max_glyph_height = round(image_height * 0.86)
    scale = min(max_glyph_width / glyph.width, max_glyph_height / glyph.height)
    glyph = glyph.resize(
        (max(1, round(glyph.width * scale)), max(1, round(glyph.height * scale))),
        Image.Resampling.LANCZOS,
    )
    mask = Image.new("L", (image_width, image_height), 0)
    mask.paste(glyph, ((image_width - glyph.width) // 2, (image_height - glyph.height) // 2))

    if outline:
        outer = mask.filter(ImageFilter.MaxFilter(11))
        inner = mask.filter(ImageFilter.MinFilter(11))
        mask = ImageChops.subtract(outer, inner)

    image = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    image.putalpha(mask)
    canvas.drawImage(
        ImageReader(image),
        center_x - width / 2,
        center_y - height / 2,
        width=width,
        height=height,
        mask="auto",
    )


@lru_cache(maxsize=256)
def dotted_glyph_points(
    character: str, font_path: str, font_size: int, step: int
) -> tuple[tuple[int, int], ...]:
    font = ImageFont.truetype(font_path, font_size)
    bounds = font.getbbox(character)
    padding = step * 2
    image = Image.new(
        "L",
        (bounds[2] - bounds[0] + padding * 2, bounds[3] - bounds[1] + padding * 2),
        0,
    )
    draw = ImageDraw.Draw(image)
    draw.text((padding - bounds[0], padding - bounds[1]), character, font=font, fill=255)
    pixels = image.load()
    return tuple(
        (x, y)
        for y in range(step // 2, image.height, step)
        for x in range(step // 2, image.width, step)
        if pixels[x, y] > 80
    )


def draw_dotted_glyph(
    canvas: Canvas,
    character: str,
    center_x: float,
    center_y: float,
    width: float,
    height: float,
    font_path: Path,
) -> None:
    points = dotted_glyph_points(character, str(font_path), 300, DOT_STEP)
    if not points:
        raise ValueError(f"Tidak dapat membuat pola titik untuk huruf {character!r}.")

    image_font = ImageFont.truetype(str(font_path), 300)
    bounds = image_font.getbbox(character)
    padding = 20
    image_width = bounds[2] - bounds[0] + padding * 2
    image_height = bounds[3] - bounds[1] + padding * 2
    scale = min(width / image_width, height / image_height)
    origin_x = center_x - image_width * scale / 2
    origin_y = center_y - image_height * scale / 2

    canvas.setFillColor(BLACK)
    for x, y in points:
        canvas.circle(
            origin_x + (x + 0.5) * scale,
            origin_y + (image_height - y - 0.5) * scale,
            max(DOT_RADIUS, 1.65 * scale),
            stroke=0,
            fill=1,
        )


def draw_intro_page(canvas: Canvas, letter: str, name: str, arabic_font_path: Path) -> None:
    draw_centered(
        canvas,
        f"HALO, INI HURUF {name.upper()}!",
        PAGE_W / 2,
        PAGE_H - 70,
        "Worksheet-Bold",
        23,
    )
    center_x = PAGE_W / 2
    box_width, box_height = 260, 440
    box_x, box_y = center_x - box_width / 2, 220
    rounded_box(canvas, box_x, box_y, box_width, box_height, 18)
    draw_arabic_glyph(
        canvas,
        letter,
        center_x,
        box_y + box_height / 2,
        210,
        340,
        arabic_font_path,
        outline=True,
    )
    draw_centered(canvas, name, center_x, 170, "Worksheet-Bold", 34)
    draw_centered(canvas, f"Warnai huruf {name}!", center_x, 137, "Worksheet", 19)
    canvas.showPage()


def draw_writing_page(
    canvas: Canvas,
    letter: str,
    name: str,
    arabic_font_path: Path,
    dotted_font_path: Path,
) -> None:
    draw_heading(
        canvas,
        f"Ayo Menulis Huruf {name}!",
        "Tebalkan huruf, lalu coba tulis sendiri!",
    )
    center_x = PAGE_W / 2
    box_width, box_height = 128, 132
    box_x = center_x - box_width / 2
    box_y = PAGE_H - 258
    rounded_box(canvas, box_x, box_y, box_width, box_height, 12)
    draw_arabic_glyph(
        canvas,
        letter,
        center_x,
        box_y + box_height / 2,
        96,
        96,
        arabic_font_path,
    )
    draw_centered(canvas, "Contoh", center_x, box_y - 24, "Worksheet-Bold", 16)

    left, right = 54, PAGE_W - 54
    columns = 5
    cell_width = (right - left) / columns
    row_centers = [PAGE_H - 372, PAGE_H - 516]
    for row_y in row_centers:
        for column in range(columns):
            draw_dotted_glyph(
                canvas,
                letter,
                left + cell_width * (column + 0.5),
                row_y,
                cell_width * 0.65,
                84,
                dotted_font_path,
            )

    canvas.setStrokeColor(LIGHT_GRAY)
    canvas.setLineWidth(1)
    canvas.setDash(4, 3)
    for y in [PAGE_H - 640, PAGE_H - 700, PAGE_H - 760, PAGE_H - 820]:
        canvas.line(left, y, right, y)
    canvas.setDash()
    canvas.showPage()


def find_letter_group(letter: str) -> list[str]:
    letter_index = next(
        (index for index, (character, _) in enumerate(LETTERS) if character == letter),
        None,
    )
    if letter_index is None:
        raise ValueError(f"Huruf tidak terdaftar: {letter!r}.")
    group_start = letter_index // FIND_GROUP_SIZE * FIND_GROUP_SIZE
    return [
        character
        for character, _ in LETTERS[group_start : group_start + FIND_GROUP_SIZE]
    ]


def draw_find_page(
    canvas: Canvas,
    letter: str,
    name: str,
    arabic_font_path: Path,
    rng: random.Random,
) -> None:
    draw_heading(
        canvas,
        f"Temukan Huruf {name}!",
        f"Cari dan lingkari semua huruf {name}!",
    )
    card_width, card_height = 130, 130
    card_x, card_y = 68, PAGE_H - 252
    rounded_box(canvas, card_x, card_y, card_width, card_height, 10)
    draw_arabic_glyph(
        canvas,
        letter,
        card_x + card_width / 2,
        card_y + card_height / 2,
        92,
        92,
        arabic_font_path,
    )
    canvas.setFont("Worksheet-Bold", 17)
    canvas.setFillColor(BLACK)
    canvas.drawString(card_x + card_width + 16, card_y + 73, "Cari huruf ini")

    distractors = [character for character in find_letter_group(letter) if character != letter]
    cells = [letter] * 5 + [distractors[index % len(distractors)] for index in range(11)]
    rng.shuffle(cells)
    grid_left, grid_top = 38, PAGE_H - 286
    cell_size, gap = 115, 9
    grid_width = 4 * cell_size + 3 * gap
    grid_left = (PAGE_W - grid_width) / 2
    for index, character in enumerate(cells):
        row, column = divmod(index, 4)
        x = grid_left + column * (cell_size + gap)
        y = grid_top - (row + 1) * cell_size - row * gap
        rounded_box(canvas, x, y, cell_size, cell_size, 9)
        draw_arabic_glyph(
            canvas,
            character,
            x + cell_size / 2,
            y + cell_size / 2,
            84,
            84,
            arabic_font_path,
        )
    canvas.showPage()


def parse_letter(value: str) -> tuple[str, str]:
    normalized = value.strip().casefold()
    for character, name in LETTERS:
        if value.strip() == character or normalized == name.casefold():
            return character, name
    names = ", ".join(name for _, name in LETTERS)
    raise argparse.ArgumentTypeError(
        f"Huruf tidak dikenal: {value!r}. Gunakan karakter Arab atau nama: {names}."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Buat worksheet PDF hijaiyah: pengenalan, latihan menulis, dan pencarian huruf."
    )
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("worksheet_hijaiyah.pdf")
    )
    parser.add_argument(
        "-l",
        "--letter",
        help="Buat worksheet untuk satu huruf, misalnya Alif. Default: semua huruf.",
    )
    parser.add_argument("--seed", type=int, default=2026, help="Seed acak untuk halaman pencarian.")
    parser.add_argument(
        "--regular-font",
        "--font",
        dest="font",
        help=(
            "Nama family font lokal (misalnya Arial) atau path file TTF untuk teks dan huruf biasa "
            "(harus mendukung Arab)."
        ),
    )
    parser.add_argument(
        "--bold-font",
        help="Nama family font lokal atau path file TTF tebal (harus mendukung Arab).",
    )
    parser.add_argument(
        "--arabic-font",
        help=(
            "Nama family font lokal atau path file TTF khusus untuk bentuk glyph Arab. "
            "Default: gunakan --dotted-font jika diisi, selain itu --bold-font."
        ),
    )
    parser.add_argument(
        "--dotted-font",
        help=(
            "Nama family font lokal (misalnya Codystar) atau path file TTF untuk bentuk "
            "huruf latihan dotted (harus mendukung Arab). Jika diisi, font ini juga dipakai "
            "untuk huruf Arab solid kecuali --arabic-font ditentukan."
        ),
    )
    args = parser.parse_args()

    try:
        regular_default = find_font() if args.font is None else Path()
        font_path = resolve_font(args.font, regular_default, "reguler")
        bold_default = font_path if args.font else find_font(bold=True)
        bold_path = resolve_font(args.bold_font, bold_default, "tebal")
        requested_dotted_font = resolve_font(args.dotted_font, font_path, "dotted")
        arabic_default = requested_dotted_font if args.dotted_font else bold_path
        arabic_font_path = resolve_font(args.arabic_font, arabic_default, "Arab")
        dotted_font_path = (
            requested_dotted_font if args.dotted_font else
            arabic_font_path if args.arabic_font else font_path
        )
    except FileNotFoundError as error:
        parser.error(str(error))
    try:
        letters = [parse_letter(args.letter)] if args.letter else LETTERS
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    register_fonts(font_path, bold_path)
    canvas = Canvas(str(args.output), pagesize=A4, pageCompression=1)
    canvas.setTitle("Worksheet Belajar Huruf Hijaiyah")
    canvas.setAuthor("Generator Worksheet Hijaiyah")
    rng = random.Random(args.seed)

    for character, name in letters:
        draw_intro_page(canvas, character, name, arabic_font_path)
        draw_writing_page(
            canvas, character, name, arabic_font_path, dotted_font_path
        )
        draw_find_page(canvas, character, name, arabic_font_path, rng)

    canvas.save()
    print(f"PDF berhasil dibuat: {args.output.resolve()} ({len(letters) * 3} halaman)")


if __name__ == "__main__":
    main()
