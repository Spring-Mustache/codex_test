from __future__ import annotations

import argparse
import json
from html import escape
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

DEFAULT_GEOJSON_URL = (
    "https://raw.githubusercontent.com/johan/world.geo.json/master/countries/VNM.geo.json"
)
DEFAULT_WIDTH = 700
DEFAULT_HEIGHT = 1100
DEFAULT_PADDING = 48
HANOI = (105.8342, 21.0278)
CITY_MARKERS = (
    {"name": "Ha Noi", "coord": HANOI, "dx": 26, "dy": -34, "accent": "#0f766e"},
    {
        "name": "Da Nang",
        "coord": (108.2022, 16.0544),
        "dx": 26,
        "dy": -8,
        "accent": "#2563eb",
    },
    {
        "name": "TP. Ho Chi Minh",
        "coord": (106.6297, 10.8231),
        "dx": -28,
        "dy": 36,
        "accent": "#c2410c",
    },
)
REGION_LABELS = (
    {"name": "Bac Bo", "coord": (105.1, 22.1)},
    {"name": "Duyen hai mien Trung", "coord": (107.3, 16.3)},
    {"name": "Nam Bo", "coord": (106.4, 10.9)},
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create an HTML map for Vietnam without third-party packages."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("vietnam_map.html"),
        help="Output HTML file path.",
    )
    parser.add_argument(
        "--geojson",
        type=Path,
        default=Path("data") / "vietnam.geojson",
        help="Local GeoJSON cache path.",
    )
    parser.add_argument(
        "--geojson-url",
        default=DEFAULT_GEOJSON_URL,
        help="GeoJSON source URL if the local cache does not exist.",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=DEFAULT_WIDTH,
        help="SVG width in pixels.",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=DEFAULT_HEIGHT,
        help="SVG height in pixels.",
    )
    return parser.parse_args()


def download_geojson(url: str, destination: Path) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=30) as response:
        payload = json.load(response)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def load_geojson(local_path: Path, url: str) -> dict:
    if local_path.exists():
        return json.loads(local_path.read_text(encoding="utf-8"))

    try:
        return download_geojson(url, local_path)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(
            "Could not load Vietnam GeoJSON. Check your internet connection or "
            "place a local GeoJSON file at "
            f"{local_path}."
        ) from exc


def extract_rings(geojson: dict) -> list[list[list[float]]]:
    rings: list[list[list[float]]] = []
    features = geojson.get("features")

    if features:
        geometries = [feature["geometry"] for feature in features]
    elif geojson.get("type") == "Feature":
        geometries = [geojson["geometry"]]
    else:
        geometries = [geojson]

    for geometry in geometries:
        geometry_type = geometry["type"]
        coordinates = geometry["coordinates"]

        if geometry_type == "Polygon":
            rings.extend(coordinates)
        elif geometry_type == "MultiPolygon":
            for polygon in coordinates:
                rings.extend(polygon)
        else:
            raise ValueError(f"Unsupported geometry type: {geometry_type}")

    return rings


def create_projector(
    rings: list[list[list[float]]],
    width: int,
    height: int,
    padding: int = DEFAULT_PADDING,
):
    longitudes = [point[0] for ring in rings for point in ring]
    latitudes = [point[1] for ring in rings for point in ring]

    min_lon = min(longitudes)
    max_lon = max(longitudes)
    min_lat = min(latitudes)
    max_lat = max(latitudes)

    lon_range = max_lon - min_lon
    lat_range = max_lat - min_lat
    scale = min((width - padding * 2) / lon_range, (height - padding * 2) / lat_range)

    map_width = lon_range * scale
    map_height = lat_range * scale
    x_offset = (width - map_width) / 2
    y_offset = (height - map_height) / 2

    def project(lon: float, lat: float) -> tuple[float, float]:
        x = x_offset + (lon - min_lon) * scale
        y = height - y_offset - (lat - min_lat) * scale
        return x, y

    return project


def build_path_data(rings: list[list[list[float]]], projector) -> str:
    segments: list[str] = []
    for ring in rings:
        projected_points = [projector(point[0], point[1]) for point in ring]
        commands = [f"M {projected_points[0][0]:.2f} {projected_points[0][1]:.2f}"]
        commands.extend(f"L {x:.2f} {y:.2f}" for x, y in projected_points[1:])
        commands.append("Z")
        segments.append(" ".join(commands))
    return " ".join(segments)


def build_grid_lines(width: int, height: int) -> str:
    elements: list[str] = []
    for y in range(120, height, 170):
        elements.append(
            f'<line x1="0" y1="{y}" x2="{width}" y2="{y}" class="grid-line" />'
        )
    for x in range(110, width, 135):
        elements.append(
            f'<line x1="{x}" y1="0" x2="{x}" y2="{height}" class="grid-line" />'
        )
    return "\n      ".join(elements)


def build_city_markers(projector) -> str:
    markers: list[str] = []
    for marker in CITY_MARKERS:
        x, y = projector(*marker["coord"])
        dx = marker["dx"]
        dy = marker["dy"]
        name = escape(marker["name"])
        accent = marker["accent"]
        label_width = len(marker["name"]) * 8.6 + 28
        label_height = 30
        label_y = y + dy - label_height / 2

        if dx >= 0:
            label_x = x + dx
            text_x = label_x + 14
            text_anchor = "start"
            line_end_x = label_x
        else:
            label_x = x + dx - label_width
            text_x = label_x + label_width - 14
            text_anchor = "end"
            line_end_x = label_x + label_width

        line_mid_x = x + dx * 0.55
        line_mid_y = y + dy * 0.55
        line_end_y = y + dy - 2

        markers.append(
            f"""
      <g class="city-marker">
        <path d="M {x:.2f} {y:.2f} L {line_mid_x:.2f} {line_mid_y:.2f} L {line_end_x:.2f} {line_end_y:.2f}" stroke="{accent}" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round" />
        <circle class="pulse-ring" cx="{x:.2f}" cy="{y:.2f}" r="15" stroke="{accent}" />
        <circle class="marker-dot" cx="{x:.2f}" cy="{y:.2f}" r="5.5" fill="{accent}" />
        <rect class="label-box" x="{label_x:.2f}" y="{label_y:.2f}" width="{label_width:.2f}" height="{label_height}" rx="15" fill="#fffaf3" stroke="{accent}" />
        <text x="{text_x:.2f}" y="{y + dy + 4:.2f}" text-anchor="{text_anchor}" fill="#10243a" font-size="16" font-weight="700">{name}</text>
      </g>""".strip()
        )
    return "\n      ".join(markers)


def build_region_labels(projector) -> str:
    labels: list[str] = []
    for item in REGION_LABELS:
        x, y = projector(*item["coord"])
        name = escape(item["name"])
        width = len(item["name"]) * 7.4 + 26
        labels.append(
            f"""
      <g class="region-label">
        <rect x="{x - width / 2:.2f}" y="{y - 16:.2f}" width="{width:.2f}" height="28" rx="14" />
        <text x="{x:.2f}" y="{y + 4:.2f}" text-anchor="middle">{name}</text>
      </g>""".strip()
        )
    return "\n      ".join(labels)


def build_compass(width: int) -> str:
    x = width - 76
    y = 96
    return f"""
      <g class="compass" transform="translate({x} {y})">
        <circle r="31" />
        <circle r="21" class="compass-inner" />
        <path d="M 0 -24 L 7 0 L 0 24 L -7 0 Z" class="compass-needle" />
        <path d="M 0 -14 L 4 0 L 0 14 L -4 0 Z" class="compass-core" />
        <text x="0" y="-39" text-anchor="middle">N</text>
      </g>""".strip()


def build_html(geojson: dict, width: int, height: int) -> str:
    rings = extract_rings(geojson)
    projector = create_projector(rings, width, height)
    path_data = build_path_data(rings, projector)
    grid_lines = build_grid_lines(width, height)
    city_markers = build_city_markers(projector)
    region_labels = build_region_labels(projector)
    compass = build_compass(width)

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ban do Viet Nam</title>
  <style>
    :root {{
      --ink: #10243a;
      --muted: #5b6c7b;
      --cream: #fffaf3;
      --sand: #f4e6d3;
      --sea: #d5eef3;
      --sea-deep: #79bdd0;
      --panel: rgba(255, 250, 243, 0.88);
      --line: rgba(16, 36, 58, 0.12);
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      padding: 28px 18px;
      min-height: 100vh;
      background:
        radial-gradient(circle at 12% 15%, rgba(255, 219, 178, 0.95), transparent 28%),
        radial-gradient(circle at 88% 18%, rgba(167, 224, 232, 0.9), transparent 24%),
        linear-gradient(135deg, #fff7ed 0%, #f8f1e7 42%, #edf8f9 100%);
      font-family: "Trebuchet MS", "Segoe UI", sans-serif;
      color: var(--ink);
    }}

    body::before {{
      content: "";
      position: fixed;
      inset: auto auto 4% 6%;
      width: 240px;
      height: 240px;
      border-radius: 50%;
      background: rgba(255, 255, 255, 0.38);
      filter: blur(12px);
      pointer-events: none;
    }}

    main {{
      width: min(1120px, 100%);
      margin: 0 auto;
      padding: 22px;
      display: grid;
      grid-template-columns: minmax(280px, 340px) minmax(0, 1fr);
      gap: 22px;
      border-radius: 30px;
      border: 1px solid rgba(255, 255, 255, 0.7);
      background: rgba(255, 255, 255, 0.56);
      box-shadow: 0 28px 70px rgba(15, 23, 42, 0.12);
      backdrop-filter: blur(14px);
      animation: rise 680ms ease-out;
    }}

    .story {{
      display: grid;
      gap: 16px;
      align-content: start;
    }}

    .eyebrow {{
      display: inline-flex;
      width: fit-content;
      padding: 8px 14px;
      border-radius: 999px;
      background: rgba(255, 250, 243, 0.9);
      border: 1px solid rgba(16, 36, 58, 0.08);
      letter-spacing: 0.12em;
      text-transform: uppercase;
      font-size: 0.76rem;
      color: #8c4d2f;
    }}

    h1 {{
      margin: 0;
      font-size: clamp(2.4rem, 4vw, 4.2rem);
      line-height: 0.95;
      font-family: "Palatino Linotype", "Book Antiqua", Georgia, serif;
      letter-spacing: -0.04em;
    }}

    .lede {{
      margin: 0;
      color: var(--muted);
      line-height: 1.7;
      font-size: 1rem;
    }}

    .chip-grid {{
      display: grid;
      gap: 12px;
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }}

    .stat-card {{
      padding: 14px 15px;
      border-radius: 20px;
      background: linear-gradient(180deg, rgba(255, 250, 243, 0.95), rgba(248, 241, 231, 0.88));
      border: 1px solid rgba(16, 36, 58, 0.08);
      box-shadow: 0 10px 24px rgba(148, 83, 36, 0.06);
    }}

    .stat-card span {{
      display: block;
      margin-bottom: 6px;
      font-size: 0.76rem;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #91614b;
    }}

    .stat-card strong {{
      display: block;
      font-size: 1.02rem;
      line-height: 1.35;
    }}

    .note {{
      padding: 16px 18px;
      border-radius: 22px;
      background: var(--panel);
      border: 1px solid rgba(16, 36, 58, 0.08);
    }}

    .note h2 {{
      margin: 0;
      font-size: 1rem;
      letter-spacing: 0.02em;
    }}

    .note ul {{
      margin: 12px 0 0;
      padding-left: 18px;
      color: var(--muted);
      line-height: 1.6;
    }}

    .map-panel {{
      position: relative;
      overflow: hidden;
      padding: 20px;
      border-radius: 28px;
      background:
        linear-gradient(180deg, rgba(255, 255, 255, 0.88), rgba(255, 250, 243, 0.72));
      border: 1px solid rgba(16, 36, 58, 0.08);
      box-shadow: 0 22px 44px rgba(15, 23, 42, 0.1);
    }}

    .map-panel::before {{
      content: "";
      position: absolute;
      inset: -18% auto auto -12%;
      width: 220px;
      height: 220px;
      border-radius: 50%;
      background: rgba(255, 224, 187, 0.44);
      filter: blur(18px);
      pointer-events: none;
    }}

    .map-header {{
      position: relative;
      z-index: 1;
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      gap: 16px;
      margin-bottom: 16px;
    }}

    .map-kicker {{
      margin: 0 0 6px;
      font-size: 0.8rem;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #7d5d4f;
    }}

    .map-title {{
      margin: 0;
      font-size: clamp(1.45rem, 2.1vw, 2rem);
      font-family: "Palatino Linotype", "Book Antiqua", Georgia, serif;
    }}

    .stamp {{
      padding: 10px 14px;
      border-radius: 14px;
      border: 1px solid rgba(125, 93, 79, 0.25);
      color: #7d5d4f;
      background: rgba(255, 250, 243, 0.82);
      font-size: 0.82rem;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      transform: rotate(-5deg);
    }}

    svg {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 24px;
      border: 1px solid rgba(16, 36, 58, 0.08);
      background: linear-gradient(180deg, #ecfbff, #d9eef4 100%);
    }}

    .caption {{
      margin: 14px 2px 0;
      color: var(--muted);
      font-size: 0.95rem;
    }}

    .grid-line {{
      stroke: rgba(16, 36, 58, 0.08);
      stroke-width: 1;
    }}

    .region-label rect {{
      fill: rgba(255, 250, 243, 0.68);
      stroke: rgba(16, 36, 58, 0.12);
      backdrop-filter: blur(6px);
    }}

    .region-label text {{
      fill: rgba(16, 36, 58, 0.84);
      font-size: 14px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }}

    .pulse-ring {{
      fill: none;
      stroke-width: 2;
      opacity: 0.32;
      animation: pulse 2.8s ease-out infinite;
      transform-origin: center;
    }}

    .marker-dot {{
      stroke: rgba(255, 255, 255, 0.9);
      stroke-width: 2;
    }}

    .label-box {{
      fill: rgba(255, 250, 243, 0.92);
      stroke-width: 1.4;
      box-shadow: 0 12px 24px rgba(15, 23, 42, 0.08);
    }}

    .water-label {{
      font-size: 30px;
      letter-spacing: 0.24em;
      fill: rgba(14, 86, 109, 0.24);
      text-transform: uppercase;
      font-weight: 700;
    }}

    .water-label-small {{
      font-size: 15px;
      letter-spacing: 0.12em;
      fill: rgba(14, 86, 109, 0.34);
      text-transform: uppercase;
    }}

    .compass circle {{
      fill: rgba(255, 250, 243, 0.72);
      stroke: rgba(16, 36, 58, 0.16);
    }}

    .compass-inner {{
      fill: rgba(121, 189, 208, 0.18);
    }}

    .compass-needle {{
      fill: #c2410c;
      stroke: rgba(16, 36, 58, 0.16);
    }}

    .compass-core {{
      fill: #0f766e;
    }}

    .compass text {{
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.18em;
      fill: rgba(16, 36, 58, 0.72);
    }}

    @keyframes pulse {{
      0% {{
        transform: scale(0.92);
        opacity: 0.45;
      }}

      70% {{
        transform: scale(1.42);
        opacity: 0;
      }}

      100% {{
        transform: scale(1.42);
        opacity: 0;
      }}
    }}

    @keyframes rise {{
      from {{
        opacity: 0;
        transform: translateY(18px);
      }}

      to {{
        opacity: 1;
        transform: translateY(0);
      }}
    }}

    @media (max-width: 920px) {{
      main {{
        grid-template-columns: 1fr;
      }}

      .chip-grid {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }}
    }}

    @media (max-width: 640px) {{
      body {{
        padding: 18px 12px;
      }}

      main {{
        padding: 14px;
        gap: 14px;
      }}

      .chip-grid {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <main>
    <section class="story">
      <span class="eyebrow">Du lieu dia ly | SVG local</span>
      <h1>Ban do Viet Nam</h1>
      <p class="lede">Ban do duoc lam lai theo phong cach poster sang, nhan vao duong cong chu S, mat bien huong dong va cac thanh pho dau moi tu Bac vao Nam.</p>

      <div class="chip-grid">
        <div class="stat-card">
          <span>Hinh dang</span>
          <strong>Duong cong chu S mem va cao</strong>
        </div>
        <div class="stat-card">
          <span>Thu do</span>
          <strong>Ha Noi</strong>
        </div>
        <div class="stat-card">
          <span>Diem nhan</span>
          <strong>Ha Noi | Da Nang | TP. Ho Chi Minh</strong>
        </div>
        <div class="stat-card">
          <span>Chat lieu</span>
          <strong>SVG tinh sinh tu GeoJSON</strong>
        </div>
      </div>

      <section class="note">
        <h2>Thanh pho noi bat</h2>
        <ul>
          <li>Ha Noi duoc danh dau nhu tam diem chinh o phia Bac.</li>
          <li>Da Nang tao diem can bang cho trung tam duyen hai.</li>
          <li>TP. Ho Chi Minh neo phan cuoi ban do o mien Nam.</li>
        </ul>
      </section>

      <section class="note">
        <h2>Cam hung hinh anh</h2>
        <ul>
          <li>Nen nuoc xanh nhat tao cam giac thoang va nhan vao bo bien.</li>
          <li>Mau dat chuyen sac am, de ban do van noi bat khi xem tren desktop lan mobile.</li>
          <li>Cac nhan vung va compass nho giup tong the giong mot tam poster du lich hien dai.</li>
        </ul>
      </section>
    </section>

    <section class="map-panel">
      <div class="map-header">
        <div>
          <p class="map-kicker">Duong bo bien | Bien Dong</p>
          <h2 class="map-title">Poster dia ly toi gian</h2>
        </div>
        <div class="stamp">SVG</div>
      </div>

      <svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Ban do Viet Nam">
        <defs>
          <linearGradient id="seaGradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#eefbfd" />
            <stop offset="55%" stop-color="#d7f0f5" />
            <stop offset="100%" stop-color="#abd9e5" />
          </linearGradient>
          <linearGradient id="landGradient" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stop-color="#de6a4d" />
            <stop offset="52%" stop-color="#c94f4a" />
            <stop offset="100%" stop-color="#8f2e3f" />
          </linearGradient>
          <radialGradient id="sunGlow" cx="30%" cy="18%" r="32%">
            <stop offset="0%" stop-color="#fff5d7" stop-opacity="0.95" />
            <stop offset="100%" stop-color="#fff5d7" stop-opacity="0" />
          </radialGradient>
          <pattern id="landTexture" width="18" height="18" patternUnits="userSpaceOnUse" patternTransform="rotate(18)">
            <line x1="0" y1="0" x2="0" y2="18" stroke="#ffffff" stroke-opacity="0.08" stroke-width="3" />
          </pattern>
          <clipPath id="landClip">
            <path d="{path_data}" />
          </clipPath>
          <filter id="landShadow" x="-10%" y="-10%" width="130%" height="130%">
            <feDropShadow dx="0" dy="18" stdDeviation="18" flood-color="#14324a" flood-opacity="0.18" />
          </filter>
        </defs>

        <rect width="{width}" height="{height}" fill="url(#seaGradient)" />
        <circle cx="184" cy="150" r="168" fill="url(#sunGlow)" />
        <circle cx="{width - 100}" cy="{height - 170}" r="120" fill="#ffffff" opacity="0.14" />
        {grid_lines}
        <text class="water-label" x="86" y="164">Bien Dong</text>
        <text class="water-label-small" x="90" y="196">South China Sea</text>

        <path d="{path_data}" fill="none" stroke="#f8fafc" stroke-opacity="0.58" stroke-width="18" />
        <g filter="url(#landShadow)">
          <g clip-path="url(#landClip)">
            <rect width="{width}" height="{height}" fill="url(#landGradient)" />
            <rect width="{width}" height="{height}" fill="url(#landTexture)" />
            <ellipse cx="330" cy="220" rx="160" ry="120" fill="#ffd3bb" opacity="0.18" />
            <ellipse cx="470" cy="710" rx="130" ry="210" fill="#f59f7a" opacity="0.14" />
          </g>
        </g>
        <path d="{path_data}" fill="none" stroke="#7f1d36" stroke-width="3.2" />
        <path d="{path_data}" fill="none" stroke="#ffd8bb" stroke-opacity="0.78" stroke-width="1.2" />

        {region_labels}
        {city_markers}
        {compass}
      </svg>

      <p class="caption">Rendered locally from GeoJSON with pure Python and inline SVG styling.</p>
    </section>
  </main>
</body>
</html>
"""


def build_map(geojson: dict, output_path: Path, width: int, height: int) -> Path:
    html = build_html(geojson, width, height)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path.resolve()


def main() -> None:
    args = parse_args()
    geojson = load_geojson(args.geojson, args.geojson_url)
    output_path = build_map(geojson, args.output, args.width, args.height)
    print(f"Map created successfully: {output_path}")


if __name__ == "__main__":
    main()
