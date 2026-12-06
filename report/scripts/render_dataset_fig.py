"""Build crisp, large-font Figure 2 (dataset_distribution.pdf) showing the V20
geolocated spatial distributions and entity breakdowns for Xi'an, Xiamen, and Guangzhou."""
from PIL import Image
import fitz, io, os, shutil

SRC_DIR = r'C:\Users\c\.gemini\antigravity\brain\049ca1d7-5945-440b-a6f4-bd02d6673eb3\scratch\dataset_maps'
MAT_DIR = r'd:\大三上\课程\计算机导论\旅游助手\report\materials\dataset_maps'
os.makedirs(MAT_DIR, exist_ok=True)

mapping = {
    'image12.png': 'xian_v20.png',
    'image13.png': 'xiamen_v20.png',
    'image14.png': 'guangzhou_v20.png',
}
for k, v in mapping.items():
    s = os.path.join(SRC_DIR, k)
    d = os.path.join(MAT_DIR, v)
    if os.path.exists(s):
        shutil.copy2(s, d)

im_xian = Image.open(os.path.join(MAT_DIR, 'xian_v20.png')).convert('RGB')
im_xiamen = Image.open(os.path.join(MAT_DIR, 'xiamen_v20.png')).convert('RGB')
im_gz = Image.open(os.path.join(MAT_DIR, 'guangzhou_v20.png')).convert('RGB')

def crop_polygon_clean(im, x0, y0, x1, y1, out_w=756, out_h=500):
    """Crop around the city polygon on white background and fit cleanly to (out_w, out_h)."""
    sub = im.crop((x0, y0, x1, y1))
    canvas = Image.new('RGB', (out_w, out_h), (255, 255, 255))
    scale = min((out_w - 16) / sub.width, (out_h - 16) / sub.height)
    nw, nh = int(sub.width * scale), int(sub.height * scale)
    rs = sub.resize((nw, nh), Image.LANCZOS)
    canvas.paste(rs, ((out_w - nw) // 2, (out_h - nh) // 2))
    return canvas

# Tight crops around each city's GeoAtlas polygon (excluding outer grey frame & empty side margins)
# In 1600x900: map white card is [315..1558, 140..872]; lat/lon labels sit near x=355/1515, y=180/855.
# Cropping [395..1495, 185..835] for Xi'an, [585..1260, 195..845] for Xiamen, [645..1165, 195..845] for Guangzhou
# makes Xiamen & Guangzhou polygons 60% larger and crystal clear!
c_xian   = crop_polygon_clean(im_xian,   400, 192, 1495, 832)
c_xiamen = crop_polygon_clean(im_xiamen, 595, 195, 1255, 845)
c_gz     = crop_polygon_clean(im_gz,     650, 195, 1155, 845)

def to_png_bytes(im):
    b = io.BytesIO()
    im.save(b, format='PNG', optimize=True)
    return b.getvalue()

# Canvas width = 1188 pt (= 3.0x of 396pt LaTeX textwidth -> 24pt font = 8.0pt printed!)
W, H = 1188.0, 446.0
doc = fitz.open()
page = doc.new_page(width=W, height=H)

NAVY      = (0.106, 0.212, 0.302)
TEAL      = (0.165, 0.412, 0.525)
TINT_TEAL = (0.898, 0.941, 0.969)
ROW_ALT   = (0.953, 0.973, 0.988)
BORDER    = (0.745, 0.805, 0.855)
ZONE_BG   = (0.976, 0.984, 0.992)
DARK      = (0.12, 0.15, 0.18)
MUTED     = (0.30, 0.35, 0.40)

# Exact layer dot colors matching V20 GeoAtlas scatter plots
COL_POI   = (0.231, 0.157, 0.800)  # Purple
COL_REST  = (0.651, 0.110, 0.110)  # Crimson
COL_ATTR  = (0.784, 0.294, 0.067)  # Burnt Orange
COL_HOTEL = (0.114, 0.408, 0.722)  # Royal Blue
COL_METRO = (0.082, 0.498, 0.329)  # Emerald Green

f_reg  = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\fonts\texgyretermes-regular.otf'
f_bold = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\fonts\texgyretermes-bold.otf'
page.insert_font(fontname='TR', fontfile=f_reg)
page.insert_font(fontname='TB', fontfile=f_bold)
font_b = fitz.Font(fontfile=f_bold)

page.draw_rect(fitz.Rect(0, 0, W, H), color=None, fill=(1, 1, 1))
page.draw_rect(fitz.Rect(3, 3, W - 3, H - 3), color=BORDER, fill=ZONE_BG, width=0.9, radius=0.015)

# Top 3 map panels: x widths = 378 each, gaps = 13
panels = [
    (13,  "(a) Xi'an",     "6,901 pts", c_xian),
    (405, "(b) Xiamen",    "8,221 pts", c_xiamen),
    (797, "(c) Guangzhou", "3,986 pts", c_gz),
]
for px, title, badge, img_c in panels:
    # Header (25pt = 8.3pt printed!)
    page.insert_text(fitz.Point(px + 2, 27), title, fontname='TB', fontsize=25.0, color=NAVY)
    bw = font_b.text_length(badge, fontsize=18.5) + 18
    bx = px + 378 - bw
    page.draw_rect(fitz.Rect(bx, 8.5, bx + bw, 31.5), color=BORDER, fill=TINT_TEAL, width=0.8, radius=0.35)
    page.insert_text(fitz.Point(bx + 9, 25.5), badge, fontname='TB', fontsize=18.5, color=TEAL)

    r_map = fitz.Rect(px, 36, px + 378, 286)
    page.insert_image(r_map, stream=to_png_bytes(img_c), keep_proportion=False)
    page.draw_rect(r_map, color=BORDER, width=1.0)

# Bottom-Left Card: V20 Geolocated Entity Breakdown Table
r_tbl = fitz.Rect(13, 298, 728, 434)
page.draw_rect(r_tbl, color=BORDER, fill=(1, 1, 1), width=1.0, radius=0.03)
page.draw_rect(fitz.Rect(13, 298, 728, 329), color=None, fill=TINT_TEAL)
page.draw_line(fitz.Point(13, 329), fitz.Point(728, 329), color=BORDER, width=0.9)

cols_x = [25, 184, 314, 448, 562]
headers = ['Expanded City', 'Attractions', 'Restaurants', 'Hotels', 'Metro / POIs']
for cx, htxt in zip(cols_x, headers):
    page.insert_text(fitz.Point(cx, 320), htxt, fontname='TB', fontsize=20.5, color=NAVY)

rows = [
    ("Xi'an (New)",    "591", "487",   "706",   "545 / 4,572"),
    ("Xiamen (New)",   "755", "2,055", "1,191", "102 / 4,118"),
    ("Guangzhou",      "676", "932",   "799",   "339 / 1,240"),
]
for idx, rvals in enumerate(rows):
    y_top = 329 + idx * 34.5
    if idx % 2 == 1:
        page.draw_rect(fitz.Rect(14, y_top, 727, y_top + 34.5), color=None, fill=ROW_ALT)
    y_base = y_top + 24.0
    page.insert_text(fitz.Point(cols_x[0], y_base), rvals[0], fontname='TB', fontsize=20.0, color=DARK)
    for j in range(1, 5):
        page.insert_text(fitz.Point(cols_x[j] + 6, y_base), rvals[j], fontname='TR', fontsize=20.5, color=DARK)

# Bottom-Right Card: Map Layers & Curation Schema
r_leg = fitz.Rect(741, 298, 1175, 434)
page.draw_rect(r_leg, color=BORDER, fill=(1, 1, 1), width=1.0, radius=0.03)
page.draw_rect(fitz.Rect(741, 298, 1175, 329), color=None, fill=TINT_TEAL)
page.draw_line(fitz.Point(741, 329), fitz.Point(1175, 329), color=BORDER, width=0.9)
page.insert_text(fitz.Point(754, 320), 'Map Layers & V20 Curation Schema', fontname='TB', fontsize=20.5, color=NAVY)

legend_items = [
    (758, 350, COL_ATTR,  'Attractions'),
    (902, 350, COL_REST,  'Restaurants'),
    (1050, 350, COL_HOTEL, 'Hotels'),
    (758, 377, COL_METRO, 'Metro Stations'),
    (938, 377, COL_POI,   'General POIs'),
]
for lx, ly, lcol, ltxt in legend_items:
    page.draw_circle(fitz.Point(lx, ly - 6), 5.5, color=lcol, fill=lcol)
    page.insert_text(fitz.Point(lx + 11, ly), ltxt, fontname='TB', fontsize=19.5, color=DARK)

page.draw_line(fitz.Point(753, 390), fitz.Point(1163, 390), color=(0.86, 0.90, 0.93), width=0.8)
page.insert_text(fitz.Point(754, 410), '12-City V20: 4,751 attr., 7,181 rest., 5,660 hotels', fontname='TB', fontsize=18.2, color=TEAL)
page.insert_text(fitz.Point(754, 428), 'Split hours (11–14h, 17–21:30h) & SHA-256 digests', fontname='TR', fontsize=17.2, color=MUTED)

out_pdf = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\figures\dataset_distribution.pdf'
doc.save(out_pdf, deflate=True)
page.get_pixmap(dpi=160).save(r'C:\Users\c\.gemini\antigravity\brain\049ca1d7-5945-440b-a6f4-bd02d6673eb3\scratch\fig2_dataset.png')
print('Saved dataset_distribution.pdf, size:', round(os.path.getsize(out_pdf)/1024, 1), 'KB')
