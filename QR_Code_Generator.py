import argparse
import csv
import os
from pathlib import Path
from typing import Optional, List, Tuple

import qrcode
from qrcode.constants import ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q, ERROR_CORRECT_H
from PIL import Image
import segno


ECC_MAP = {"L": ERROR_CORRECT_L, "M": ERROR_CORRECT_M, "Q": ERROR_CORRECT_Q, "H": ERROR_CORRECT_H}
SEGNO_ECC = {"L": "low", "M": "medium", "Q": "quartile", "H": "high"}


def ensure_out_dir(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def generate_png_qr(
    data: str,
    out_path: Path,
    box_size: int = 10,
    border: int = 4,
    ecc: str = "M",
    fill_color: str = "black",
    back_color: str = "white",
    logo_path: Optional[Path] = None,
    logo_scale: float = 0.2,
) -> Path:
    """
    Create a PNG QR code using qrcode + Pillow. Optionally overlay a center logo.
    """
    ecc_const = ECC_MAP.get(ecc.upper(), ERROR_CORRECT_M)

    qr = qrcode.QRCode(error_correction=ecc_const, box_size=box_size, border=border)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_color, back_color=back_color).convert("RGBA")

    if logo_path and logo_path.exists():
        try:
            logo = Image.open(logo_path).convert("RGBA")
            # compute logo size (as fraction of QR image size)
            img_w, img_h = img.size
            factor = logo_scale
            # keep aspect ratio
            max_logo_w = int(img_w * factor)
            max_logo_h = int(img_h * factor)
            logo.thumbnail((max_logo_w, max_logo_h), Image.LANCZOS)
            # center position
            lx = (img_w - logo.width) // 2
            ly = (img_h - logo.height) // 2
            img.paste(logo, (lx, ly), logo)
        except Exception as e:
            print(f"[!] Warning: could not overlay logo: {e}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


def generate_svg_qr(
    data: str,
    out_path: Path,
    scale: int = 10,
    border: int = 4,
    ecc: str = "M",
) -> Path:
    """
    Create an SVG QR using segno (fast and crisp vector output).
    """
    seg_ecc = SEGNO_ECC.get(ecc.upper(), "medium")
    qr = segno.make(data, error=seg_ecc)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # scale controls the size of each module in pixels if exported to PNG; for SVG it's a unit size.
    qr.save(out_path, scale=scale, border=border)
    return out_path


def read_csv_data(csv_path: Path, data_col: str = "data", name_col: Optional[str] = None) -> List[Tuple[str, Optional[str]]]:
    rows = []
    with csv_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            data = r.get(data_col)
            if data is None:
                continue
            name = r.get(name_col) if name_col else None
            rows.append((data, name))
    return rows


def read_txt_lines(txt_path: Path) -> List[str]:
    with txt_path.open(encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    return lines


def sanitize_filename(s: str) -> str:
    # simple sanitization for filenames
    keepchars = (" ", ".", "_", "-")
    return "".join(c for c in s if c.isalnum() or c in keepchars).rstrip()


def batch_generate(
    items: List[Tuple[str, Optional[str]]],
    out_dir: Path,
    fmt: str,
    box_size: int,
    border: int,
    ecc: str,
    fill_color: str,
    back_color: str,
    logo_path: Optional[Path],
    logo_scale: float,
):
    out_dir = ensure_out_dir(out_dir)
    for idx, (data, name) in enumerate(items, 1):
        safe_name = None
        if name:
            safe_name = sanitize_filename(name)
        else:
            # create a filename from the first 30 chars of data
            safe_name = sanitize_filename(data[:30]) or f"qr_{idx}"
        filename = f"{safe_name}.{fmt.lower()}"
        out_path = out_dir / filename

        try:
            if fmt.lower() == "png":
                generate_png_qr(data, out_path, box_size=box_size, border=border, ecc=ecc, fill_color=fill_color, back_color=back_color, logo_path=logo_path, logo_scale=logo_scale)
            elif fmt.lower() == "svg":
                generate_svg_qr(data, out_path, scale=box_size, border=border, ecc=ecc)
            else:
                print(f"[!] Unsupported format: {fmt}. Skipping.")
                continue
            print(f"[+] Saved: {out_path}")
        except Exception as e:
            print(f"[!] Failed to generate for item #{idx}: {e}")


def parse_args():
    p = argparse.ArgumentParser(description="QR Code Generator (single or batch).")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--text", type=str, help="Text or URL to encode (single).")
    group.add_argument("--csv", type=str, help="CSV file for batch. Must contain a column named 'data' by default.")
    group.add_argument("--txt", type=str, help="Text file with one line per QR (batch).")
    p.add_argument("--out", type=str, default="./qrcodes", help="Output directory (default: ./qrcodes)")
    p.add_argument("--format", type=str, choices=["png", "svg"], default="png", help="Output format (png or svg)")
    p.add_argument("--name", type=str, help="Output filename for single generation (e.g. myqr.png). If omitted, auto-generated.")
    p.add_argument("--box-size", type=int, default=10, help="Box size (pixel size of each module for PNG; scale for SVG)")
    p.add_argument("--border", type=int, default=4, help="Border size (default 4)")
    p.add_argument("--ecc", type=str, choices=["L", "M", "Q", "H"], default="M", help="Error correction level")
    p.add_argument("--fill-color", type=str, default="black", help="Fill color for PNG (default black)")
    p.add_argument("--back-color", type=str, default="white", help="Background color for PNG (default white)")
    p.add_argument("--logo", type=str, help="Path to logo image to overlay at center (PNG/JPG). Only for PNG output.")
    p.add_argument("--logo-scale", type=float, default=0.2, help="Fractional size of logo relative to QR (default 0.2)")
    p.add_argument("--csv-data-col", type=str, default="data", help="CSV column that contains the text (default 'data')")
    p.add_argument("--csv-name-col", type=str, default=None, help="CSV column to use as filename (optional)")
    p.add_argument("--open", action="store_true", help="Open generated images after creation (platform-dependent)")
    return p.parse_args()


def maybe_open_file(path: Path):
    try:
        import webbrowser
        webbrowser.open(path.as_uri())
    except Exception:
        print(f"[!] Could not open {path} automatically.")


def main():
    args = parse_args()
    out_dir = Path(args.out)
    fmt = args.format.lower()
    logo_path = Path(args.logo) if args.logo else None

    if args.text:
        data = args.text
        # determine filename
        if args.name:
            name = args.name
        else:
            # auto create name from text
            base = sanitize_filename(data[:30]) or "qr"
            name = f"{base}.{fmt}"
        out_path = out_dir / name
        ensure_out_dir(out_dir)
        try:
            if fmt == "png":
                generate_png_qr(data, out_path, box_size=args.box_size, border=args.border, ecc=args.ecc, fill_color=args.fill_color, back_color=args.back_color, logo_path=logo_path, logo_scale=args.logo_scale)
            else:
                generate_svg_qr(data, out_path, scale=args.box_size, border=args.border, ecc=args.ecc)
            print(f"[+] Saved: {out_path}")
            if args.open:
                maybe_open_file(out_path)
        except Exception as e:
            print(f"[!] Error generating QR: {e}")

    elif args.csv:
        csv_path = Path(args.csv)
        if not csv_path.exists():
            print(f"[!] CSV not found: {csv_path}")
            return
        items = read_csv_data(csv_path, data_col=args.csv_data_col, name_col=args.csv_name_col)
        if not items:
            print("[!] No items found in CSV (check the data column).")
            return
        batch_generate(items, out_dir, fmt, args.box_size, args.border, args.ecc, args.fill_color, args.back_color, logo_path, args.logo_scale)

    elif args.txt:
        txt_path = Path(args.txt)
        if not txt_path.exists():
            print(f"[!] Text file not found: {txt_path}")
            return
        lines = read_txt_lines(txt_path)
        items = [(line, None) for line in lines]
        batch_generate(items, out_dir, fmt, args.box_size, args.border, args.ecc, args.fill_color, args.back_color, logo_path, args.logo_scale)

    else:
        print("No input provided. Use --text, --csv or --txt.")


if __name__ == "__main__":
    main()
