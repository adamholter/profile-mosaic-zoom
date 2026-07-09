#!/usr/bin/env python3
"""Build the static assets for the profile-mosaic zoom video.

The pipeline intentionally uses one worker and bounded-size working images.  It
never recursively scans Downloads, never modifies a source file, and decodes
files by their content signature rather than trusting their suffix.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Sequence

import numpy as np
from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError


GRID_SIZE = 51
TILE_SIZE = 64
CENTER_TILE_SIZE = 512
SOURCE_LIMIT = 1600
PROFILE_OUTPUT_SIZE = 1080

PROFILE_FILENAME = "mypfp.png"
VIDEO_FILENAME = "firstvid.mp4"
CENTER_FILENAMES = (
    "aw0l7u.jpg",
    "linkedin-gpt-56-sol.jpg",
    "1735810840998.jpeg",
    "HLwV_VoaMAAYc6s.png",
    "pelican_bicycle_cat_preview.png",
    "5b83531ed53040d18b96390452858c08.png",
    "8b0ad55c-10db-4892-9a77-a853879f23d2.png",
    "download (2).webp",
)

# Pillow protects against accidental decompression bombs; keep a conservative
# explicit ceiling as an additional source filter.
MAX_SOURCE_PIXELS = 80_000_000
MAX_SOURCE_BYTES = 250 * 1024 * 1024
MIN_SOURCE_SIDE = 256
MAX_ASPECT_RATIO = 5.0

ImageFile.LOAD_TRUNCATED_IMAGES = False
Image.MAX_IMAGE_PIXELS = MAX_SOURCE_PIXELS


@dataclass(frozen=True)
class SourceRecord:
    path: Path
    digest: str
    width: int
    height: int
    brightness: float
    cache_index: int
    mtime_ns: int


def parse_args() -> argparse.Namespace:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "public" / "assets" / "generated",
    )
    parser.add_argument(
        "--video-output",
        type=Path,
        default=project_root / "public" / "assets" / VIDEO_FILENAME,
    )
    parser.add_argument("--limit", type=int, default=SOURCE_LIMIT)
    parser.add_argument("--grid-size", type=int, default=GRID_SIZE)
    parser.add_argument("--tile-size", type=int, default=TILE_SIZE)
    parser.add_argument("--center-tile-size", type=int, default=CENTER_TILE_SIZE)
    return parser.parse_args()


def sniff_raster_signature(path: Path) -> str | None:
    """Return a likely raster type using only magic bytes.

    Pillow remains the authority on whether the image is actually decodable.
    HEIF/AVIF are attempted when the local Pillow build has a supporting plugin.
    """
    try:
        with path.open("rb") as handle:
            head = handle.read(32)
    except OSError:
        return None

    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if head.startswith(b"BM"):
        return "bmp"
    if head.startswith(b"\x00\x00\x01\x00"):
        return "ico"
    if head.startswith(b"8BPS"):
        return "psd"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in {b"avif", b"avis", b"heic", b"heix", b"hevc", b"mif1"}:
            return "heif"
    return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def newest_top_level_rasters(downloads: Path) -> list[Path]:
    candidates: list[tuple[int, str, Path]] = []
    for path in downloads.iterdir():
        try:
            stat = path.stat()
        except OSError:
            continue
        if (
            not path.is_file()
            or path.name.startswith(".")
            or stat.st_size == 0
            or stat.st_size > MAX_SOURCE_BYTES
            or sniff_raster_signature(path) is None
        ):
            continue
        # Descending timestamp, then a stable case-insensitive filename tie-break.
        candidates.append((-stat.st_mtime_ns, path.name.casefold(), path))
    candidates.sort(key=lambda item: (item[0], item[1], item[2].name))
    return [item[2] for item in candidates]


def resolve_top_level_file(downloads: Path, filename: str) -> Path:
    exact = downloads / filename
    if exact.is_file():
        return exact
    matches = sorted(
        (path for path in downloads.iterdir() if path.is_file() and path.name.casefold() == filename.casefold()),
        key=lambda path: path.name,
    )
    if not matches:
        raise FileNotFoundError(f"Required Downloads asset not found: {filename}")
    return matches[0]


def validate_source_dimensions(width: int, height: int) -> None:
    if min(width, height) < MIN_SOURCE_SIDE:
        raise ValueError("image is too small")
    if width * height > MAX_SOURCE_PIXELS:
        raise ValueError("image exceeds pixel limit")
    if max(width, height) / min(width, height) > MAX_ASPECT_RATIO:
        raise ValueError("image is too panoramic")


def open_oriented_rgb(path: Path, decode_hint: int) -> tuple[Image.Image, tuple[int, int]]:
    """Decode one image, downsampling during JPEG decode when possible."""
    with Image.open(path) as opened:
        original_size = opened.size
        validate_source_dimensions(*original_size)
        if getattr(opened, "is_animated", False):
            raise ValueError("animated images are excluded")
        # JPEG's draft mode substantially reduces peak RAM for large screenshots.
        opened.draft("RGB", (decode_hint * 2, decode_hint * 2))
        oriented = ImageOps.exif_transpose(opened)
        oriented.load()
        if oriented.mode in {"RGBA", "LA"} or (
            oriented.mode == "P" and "transparency" in oriented.info
        ):
            rgba = oriented.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            rgb = Image.alpha_composite(background, rgba).convert("RGB")
            rgba.close()
            background.close()
        else:
            rgb = oriented.convert("RGB")
        if oriented is not opened:
            oriented.close()
    return rgb, original_size


def square_thumbnail(image: Image.Image, size: int) -> Image.Image:
    width, height = image.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    cropped = image.crop((left, top, left + side, top + side))
    try:
        return cropped.resize((size, size), Image.Resampling.LANCZOS)
    finally:
        cropped.close()


def luma(array: np.ndarray) -> float:
    # Rec. 709 coefficients are sufficient for the black-and-white target.
    return float(
        np.mean(
            array[..., 0].astype(np.float32) * 0.2126
            + array[..., 1].astype(np.float32) * 0.7152
            + array[..., 2].astype(np.float32) * 0.0722,
            dtype=np.float64,
        )
    )


def tone_match(array: np.ndarray, source_luma: float, target_luma: float) -> np.ndarray:
    """Move a tile's mean toward its target while retaining its image detail."""
    work = array.astype(np.float32)
    if target_luma < source_luma and source_luma > 0.001:
        work *= target_luma / source_luma
    elif target_luma > source_luma and source_luma < 254.999:
        work += (255.0 - work) * ((target_luma - source_luma) / (255.0 - source_luma))
    return np.clip(work, 0, 255).astype(np.uint8)


def process_sources(
    paths: Sequence[Path],
    limit: int,
    tile_size: int,
    cache_path: Path,
    excluded_hashes: set[str],
) -> tuple[list[SourceRecord], np.memmap, dict[str, int]]:
    cache = np.lib.format.open_memmap(
        cache_path,
        mode="w+",
        dtype=np.uint8,
        shape=(limit, tile_size, tile_size, 3),
    )
    records: list[SourceRecord] = []
    seen_hashes: set[str] = set()
    stats = {"scanned": 0, "duplicate": 0, "decode_or_filter_failed": 0}

    for path in paths:
        if len(records) >= limit:
            break
        stats["scanned"] += 1
        try:
            digest = sha256_file(path)
            if digest in excluded_hashes or digest in seen_hashes:
                stats["duplicate"] += 1
                continue
            seen_hashes.add(digest)
            rgb, original_size = open_oriented_rgb(path, tile_size)
            try:
                tile = square_thumbnail(rgb, tile_size)
            finally:
                rgb.close()
            try:
                tile_array = np.asarray(tile, dtype=np.uint8)
                brightness = luma(tile_array)
                cache[len(records)] = tile_array
            finally:
                tile.close()
            records.append(
                SourceRecord(
                    path=path,
                    digest=digest,
                    width=original_size[0],
                    height=original_size[1],
                    brightness=brightness,
                    cache_index=len(records),
                    mtime_ns=path.stat().st_mtime_ns,
                )
            )
        except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError):
            stats["decode_or_filter_failed"] += 1
        if stats["scanned"] % 100 == 0:
            print(
                f"Scanned {stats['scanned']} candidates; retained {len(records)} unique images",
                file=sys.stderr,
                flush=True,
            )

    if not records:
        raise RuntimeError("No eligible source images could be decoded")
    cache.flush()
    return records, cache, stats


def normalize_profile(profile_path: Path, grid_size: int) -> tuple[Image.Image, np.ndarray]:
    decode_hint = max(PROFILE_OUTPUT_SIZE, grid_size)
    rgb, _ = open_oriented_rgb(profile_path, decode_hint)
    try:
        square = square_thumbnail(rgb, PROFILE_OUTPUT_SIZE)
    finally:
        rgb.close()
    try:
        gray = ImageOps.autocontrast(square.convert("L"), cutoff=0.25)
        normalized = gray.convert("RGB")
        target_small = gray.resize((grid_size, grid_size), Image.Resampling.LANCZOS)
        target = np.asarray(target_small, dtype=np.float32)
        target_small.close()
        gray.close()
    finally:
        square.close()
    return normalized, target


def nearest_diverse_source(
    target: float,
    cell_index: int,
    sorted_brightness: Sequence[float],
    sorted_record_indexes: Sequence[int],
) -> int:
    """Choose deterministically among the eight closest brightness matches."""
    insertion = bisect_left(sorted_brightness, target)
    lo = max(0, insertion - 12)
    hi = min(len(sorted_brightness), insertion + 12)
    nearby = list(range(lo, hi))
    nearby.sort(
        key=lambda index: (
            abs(sorted_brightness[index] - target),
            sorted_record_indexes[index],
        )
    )
    shortlist = nearby[: min(8, len(nearby))]
    # Coordinate-derived selection avoids obvious repetition in large flat areas.
    chosen = shortlist[((cell_index + 1) * 2654435761) % len(shortlist)]
    return sorted_record_indexes[chosen]


def center_layout(grid_size: int) -> dict[tuple[int, int], str | None]:
    middle = grid_size // 2
    positions = [
        (middle - 1, middle - 1),
        (middle, middle - 1),
        (middle + 1, middle - 1),
        (middle - 1, middle),
        (middle + 1, middle),
        (middle - 1, middle + 1),
        (middle, middle + 1),
        (middle + 1, middle + 1),
    ]
    layout = dict(zip(positions, CENTER_FILENAMES, strict=True))
    layout[(middle, middle)] = None
    return layout


def load_named_tile(path: Path, size: int) -> np.ndarray:
    rgb, _ = open_oriented_rgb(path, size)
    try:
        tile = square_thumbnail(rgb, size)
    finally:
        rgb.close()
    try:
        return np.asarray(tile, dtype=np.uint8).copy()
    finally:
        tile.close()


def build_center_overlay(downloads: Path, size: int) -> tuple[Image.Image, list[dict[str, object]]]:
    overlay = Image.new("RGBA", (size * 3, size * 3), (0, 0, 0, 0))
    slots = [(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)]
    manifest_items: list[dict[str, object]] = []
    for filename, (x, y) in zip(CENTER_FILENAMES, slots, strict=True):
        path = resolve_top_level_file(downloads, filename)
        array = load_named_tile(path, size)
        tile = Image.fromarray(array, "RGB").convert("RGBA")
        overlay.paste(tile, (x * size, y * size), tile)
        tile.close()
        manifest_items.append({"filename": filename, "x": x, "y": y})
    manifest_items.insert(4, {"filename": VIDEO_FILENAME, "x": 1, "y": 1, "transparent": True})
    return overlay, manifest_items


def atomic_save_image(image: Image.Image, final_path: Path, **save_options: object) -> None:
    final_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = final_path.suffix or ".tmp"
    with tempfile.NamedTemporaryFile(dir=final_path.parent, suffix=suffix, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        image.save(temporary, **save_options)
        os.replace(temporary, final_path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".mp4", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copyfile(source, temporary)
        shutil.copystat(source, temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def iso_mtime(mtime_ns: int) -> str:
    return datetime.fromtimestamp(mtime_ns / 1_000_000_000, tz=timezone.utc).isoformat()


def main() -> int:
    args = parse_args()
    downloads = args.downloads.expanduser().resolve()
    output = args.output.expanduser().resolve()
    video_output = args.video_output.expanduser().resolve()
    if args.grid_size < 3 or args.grid_size % 2 == 0:
        raise ValueError("--grid-size must be an odd integer of at least 3")
    if args.limit < 1 or args.tile_size < 8 or args.center_tile_size < args.tile_size:
        raise ValueError("invalid limit or tile dimensions")

    profile_path = resolve_top_level_file(downloads, PROFILE_FILENAME)
    video_path = resolve_top_level_file(downloads, VIDEO_FILENAME)
    center_paths = [resolve_top_level_file(downloads, filename) for filename in CENTER_FILENAMES]
    excluded_hashes = {sha256_file(profile_path), *(sha256_file(path) for path in center_paths)}

    output.mkdir(parents=True, exist_ok=True)
    candidates = [path for path in newest_top_level_rasters(downloads) if path != profile_path]
    print(f"Found {len(candidates)} signature-matched top-level raster candidates", file=sys.stderr)

    with tempfile.TemporaryDirectory(prefix="mosaic-assets-", dir=output) as temporary_dir:
        temporary = Path(temporary_dir)
        records, tile_cache, processing_stats = process_sources(
            candidates,
            args.limit,
            args.tile_size,
            temporary / "tiles.npy",
            excluded_hashes,
        )
        normalized_profile, target_brightness = normalize_profile(profile_path, args.grid_size)
        overlay, overlay_items = build_center_overlay(downloads, args.center_tile_size)

        atlas_size = args.grid_size * args.tile_size
        atlas = Image.new("RGB", (atlas_size, atlas_size), (255, 255, 255))
        sorted_indexes = sorted(range(len(records)), key=lambda i: (records[i].brightness, records[i].digest))
        sorted_brightness = [records[index].brightness for index in sorted_indexes]
        reserved = center_layout(args.grid_size)
        cell_manifest: list[dict[str, object]] = []

        for y in range(args.grid_size):
            for x in range(args.grid_size):
                cell_index = y * args.grid_size + x
                target = float(target_brightness[y, x])
                reserved_filename = reserved.get((x, y), "not-reserved")
                if reserved_filename == "not-reserved":
                    record_index = nearest_diverse_source(
                        target, cell_index, sorted_brightness, sorted_indexes
                    )
                    record = records[record_index]
                    source_array = np.asarray(tile_cache[record.cache_index])
                    rendered = tone_match(source_array, record.brightness, target)
                    source_name: str | None = record.path.name
                    source_digest: str | None = record.digest
                    source_brightness: float | None = round(record.brightness, 3)
                elif reserved_filename is None:
                    rendered = np.full((args.tile_size, args.tile_size, 3), round(target), dtype=np.uint8)
                    source_name = VIDEO_FILENAME
                    source_digest = None
                    source_brightness = None
                else:
                    source_path = resolve_top_level_file(downloads, reserved_filename)
                    source_array = load_named_tile(source_path, args.tile_size)
                    actual_brightness = luma(source_array)
                    rendered = tone_match(source_array, actual_brightness, target)
                    source_name = reserved_filename
                    source_digest = sha256_file(source_path)
                    source_brightness = round(actual_brightness, 3)

                tile = Image.fromarray(rendered, "RGB")
                atlas.paste(tile, (x * args.tile_size, y * args.tile_size))
                tile.close()
                cell_manifest.append(
                    {
                        "x": x,
                        "y": y,
                        "target_brightness": round(target, 3),
                        "source": source_name,
                        "source_sha256": source_digest,
                        "source_brightness": source_brightness,
                        "reserved_center": (x, y) in reserved,
                    }
                )

        atlas_path = output / "mosaic-atlas.jpg"
        overlay_path = output / "center-overlay.png"
        profile_output_path = output / "profile-normalized.jpg"
        profile_original_path = output / "profile-original.jpg"
        atomic_save_image(
            atlas,
            atlas_path,
            format="JPEG",
            quality=89,
            subsampling=0,
            optimize=False,
        )
        atomic_save_image(
            overlay,
            overlay_path,
            format="PNG",
            compress_level=3,
        )
        atomic_save_image(
            normalized_profile,
            profile_output_path,
            format="JPEG",
            quality=95,
            subsampling=0,
            optimize=False,
        )
        atomic_copy(profile_path, profile_original_path)
        atomic_copy(video_path, video_output)

        manifest = {
            "version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "deterministic_order": "mtime_ns descending, filename ascending",
            "source_scope": "top-level input directory (local path intentionally omitted)",
            "source_selection": {
                "top_level_only": True,
                "requested_limit": args.limit,
                "retained": len(records),
                "filters": {
                    "signature_decodable_rasters_only": True,
                    "exact_sha256_deduplication": True,
                    "min_side": MIN_SOURCE_SIDE,
                    "max_aspect_ratio": MAX_ASPECT_RATIO,
                    "max_pixels": MAX_SOURCE_PIXELS,
                    "max_bytes": MAX_SOURCE_BYTES,
                },
                **processing_stats,
            },
            "grid": {
                "columns": args.grid_size,
                "rows": args.grid_size,
                "tile_size": args.tile_size,
                "atlas_width": atlas_size,
                "atlas_height": atlas_size,
                "center_cell": {"x": args.grid_size // 2, "y": args.grid_size // 2},
                "brightness_matching": "nearest-eight deterministic selection plus per-tile tonal correction",
            },
            "assets": {
                "mosaic_atlas": atlas_path.name,
                "center_overlay": overlay_path.name,
                "profile_normalized": profile_output_path.name,
                "profile_original": profile_original_path.name,
                "video": os.path.relpath(video_output, output),
            },
            "profile_source": {"normalized_size": PROFILE_OUTPUT_SIZE},
            "video_source": {"copied_bytes": video_path.stat().st_size},
            "center_overlay": {
                "tile_size": args.center_tile_size,
                "width": args.center_tile_size * 3,
                "height": args.center_tile_size * 3,
                "items": overlay_items,
            },
            "sources": [
                {
                    "index": index,
                    "width": record.width,
                    "height": record.height,
                    "brightness": round(record.brightness, 3),
                }
                for index, record in enumerate(records)
            ],
            "cells": [
                {
                    "x": cell["x"],
                    "y": cell["y"],
                    "target_brightness": cell["target_brightness"],
                    "reserved_center": cell["reserved_center"],
                }
                for cell in cell_manifest
            ],
        }
        manifest_path = output / "manifest.json"
        temporary_manifest = temporary / "manifest.json"
        temporary_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary_manifest, manifest_path)

        atlas.close()
        overlay.close()
        normalized_profile.close()
        del tile_cache

    print(
        f"Built {args.grid_size}x{args.grid_size} mosaic from {len(records)} unique images at {output}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
