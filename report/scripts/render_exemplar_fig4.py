"""Compose Figure 4 (workbench_showcase.pdf) in Exemplar Slate-Navy-Teal style
using curated 4K PC and Retina Mobile screenshots from 05_界面截图."""
from PIL import Image
import fitz, io, os

GALLERY = r'D:\大三上\课程\计算机导论\旅游助手\ShortTrip-完整交付-20261206\项目材料\05_界面截图'

# 1. (a) 4K PC Weather & Map Workbench (3840 x 2160 -> downsample cleanly to 1600 x 900)
im_pc_map = Image.open(GALLERY + r'\PC端\02_天气主题与行程地图.png').resize((1600, 900), Image.LANCZOS)

# 2. (b) 4K PC Plan Comparison Modal (crop white modal cleanly from 3840 x 2160)
im_pc_cmp = Image.open(GALLERY + r'\PC端\03_方案比较与取舍.png')
# Modal bounds in 3840x2160: centered white card around x=[1195..2645], y=[368..1788]
# Let's detect exact white card bounds automatically!
def find_card_bounds(im, thresh=242):
    w, h = im.size
    px = im.load()
    xs = [x for x in range(w//5, 4*w//5, 2) if px[x, h//2][:3] >= (thresh, thresh, thresh)]
    ys = [y for y in range(h//8, 7*h//8, 2) if px[w//2, y][:3] >= (thresh, thresh, thresh)]
    return (min(xs), min(ys), max(xs), max(ys))

bx0, by0, bx1, by1 = find_card_bounds(im_pc_cmp)
crop_cmp = im_pc_cmp.crop((bx0, by0, bx1, by1)).resize((720, int(720 * (by1 - by0) / (bx1 - bx0))), Image.LANCZOS)

# 3. (c) 4K PC Verified Edit Preview Modal
im_pc_edt = Image.open(GALLERY + r'\PC端\04_修改预览与约束复核.png')
ex0, ey0, ex1, ey1 = find_card_bounds(im_pc_edt)
crop_edt = im_pc_edt.crop((ex0, ey0, ex1, ey1)).resize((720, int(720 * (ey1 - ey0) / (ex1 - ex0))), Image.LANCZOS)

print('Modal aspects -> cmp:', round(crop_cmp.width / crop_cmp.height, 3), 'edt:', round(crop_edt.width / crop_edt.height, 3))

# 4. (d) Mobile Locked-Booking Timeline (860 x 1864, trim 14px right scrollbar track cleanly)
im_mob_02 = Image.open(GALLERY + r'\手机端\02_预约保护与逐日行程.png')
im_mob_02 = im_mob_02.crop((0, 0, im_mob_02.width - 14, im_mob_02.height))

# 5. (e) Mobile Native Amap Live Traffic Route (860 x 1864, trim 14px right scrollbar track)
im_mob_05 = Image.open(GALLERY + r'\手机端\05_高德原生导航.png')
im_mob_05 = im_mob_05.crop((0, 0, im_mob_05.width - 14, im_mob_05.height))

# Match heights seamlessly!
# Mobile aspect: 846 / 1864 = 0.45386
# Let total content height = 780pt (y = [34, 814]):
#   Each mobile phone width = 780 * 0.45386 = 354.0pt!
#   Left column width = 820pt:
#     (a) PC 16:9 height = 820 * 9 / 16 = 461.25pt (y = [34, 495.25])
#     Header gap = 32.75pt -> bottom row y = [528, 814] -> height = 286.0pt!
#     (b) & (c) each width = 403pt, height = 286pt -> aspect = 403 / 286 = 1.409!
#     Let's check crop_cmp and crop_edt aspect: ~1.02 - 1.15; we can crop top-to-button of modal or place cleanly on white card!

def fit_on_card(im, target_w, target_h):
    # If im is slightly taller than target aspect, crop excess bottom whitespace or fit cleanly on white canvas
    canvas = Image.new('RGB', (target_w, target_h), (255, 255, 255))
    scale = min(target_w / im.width, target_h / im.height)
    nw, nh = int(im.width * scale), int(im.height * scale)
    rs = im.resize((nw, nh), Image.LANCZOS)
    canvas.paste(rs, ((target_w - nw) // 2, (target_h - nh) // 2))
    return canvas

# Even better: crop the high-signal top+middle+buttons of cmp & edt or adjust left width so (b) & (c) match modal aspect (~1.12)!
# Let's check: if total height = 820pt (y = [34, 854]):
#   Phone width = 820 * 0.45386 = 372pt (two phones = 744 + 14 gap = 758pt)
#   Left width = 792pt:
#     (a) PC 16:9 height = 792 * 9 / 16 = 445.5pt (y = [34, 479.5])
#     Bottom row y = [512, 854] -> height = 342.0pt!
#     Each of (b), (c) width = 389pt, height = 342pt -> aspect = 389 / 342 = 1.137!!
#     Modal aspect in 3840x2160 is 1450 / 1380 = 1.051 -> almost 1:1 exact fill with zero cropping!!

def img_bytes(im):
    buf = io.BytesIO()
    im.save(buf, format='PNG', optimize=True)
    return buf.getvalue()

W, H = 1590.0, 868.0
doc = fitz.open()
page = doc.new_page(width=W, height=H)

NAVY      = (0.106, 0.212, 0.302)
TEAL      = (0.165, 0.412, 0.525)
TINT_TEAL = (0.890, 0.937, 0.965)
BORDER    = (0.745, 0.805, 0.855)
ZONE_BG   = (0.973, 0.982, 0.990)

page.draw_rect(fitz.Rect(0, 0, W, H), color=None, fill=(1, 1, 1))
page.draw_rect(fitz.Rect(4, 4, W - 4, H - 4), color=BORDER, fill=ZONE_BG, width=0.8, radius=0.015)

f_bold = r'C:\Windows\Fonts\arialbd.ttf'
page.insert_font(fontname='AB', fontfile=f_bold)

def header_with_badge(x, w, y_text, title, badge_txt):
    page.insert_text(fitz.Point(x, y_text), title, fontname='AB', fontsize=15.0, color=NAVY)
    bw = fitz.Font(fontfile=f_bold).text_length(badge_txt, fontsize=10.0) + 14
    bx = x + w - bw
    by = y_text - 13.5
    page.draw_rect(fitz.Rect(bx, by, bx + bw, by + 18), color=BORDER, fill=TINT_TEAL, width=0.65, radius=0.35)
    page.insert_text(fitz.Point(bx + 7, by + 13), badge_txt, fontname='AB', fontsize=10.0, color=TEAL)

# (a) PC 4K Weather & Route Map Workbench
r_a = fitz.Rect(14, 34, 806, 479.5)
header_with_badge(14, 792, 24, '(a) PC weather-themed timeline & route map', 'PC WORKBENCH')
page.insert_image(r_a, stream=img_bytes(im_pc_map), keep_proportion=False)
page.draw_rect(r_a, color=BORDER, width=1.0)

# (b) Candidate Trade-Off Modal
card_b = fit_on_card(crop_cmp, 778, 684)
r_b = fitz.Rect(14, 512, 403, 854)
header_with_badge(14, 389, 502, '(b) Pareto trade-off comparison', 'TRADE-OFF')
page.insert_image(r_b, stream=img_bytes(card_b), keep_proportion=False)
page.draw_rect(r_b, color=BORDER, width=1.0)

# (c) Re-Verified Edit Preview Modal
card_c = fit_on_card(crop_edt, 778, 684)
r_c = fitz.Rect(417, 512, 806, 854)
header_with_badge(417, 389, 502, '(c) Re-verified edit preview', 'EDIT AUDIT')
page.insert_image(r_c, stream=img_bytes(card_c), keep_proportion=False)
page.draw_rect(r_c, color=BORDER, width=1.0)

# (d) Mobile Locked-Booking Timeline
r_d = fitz.Rect(824, 34, 1196, 854)
header_with_badge(824, 372, 24, '(d) Mobile locked-booking view', 'MOBILE UI')
page.insert_image(r_d, stream=img_bytes(im_mob_02), keep_proportion=False)
page.draw_rect(r_d, color=BORDER, width=1.0)

# (e) Mobile Live Traffic & Amap Navigation
r_e = fitz.Rect(1208, 34, 1580, 854)
header_with_badge(1208, 372, 24, '(e) Live Amap traffic & handoff', 'AMAP ACTION')
page.insert_image(r_e, stream=img_bytes(im_mob_05), keep_proportion=False)
page.draw_rect(r_e, color=BORDER, width=1.0)

out_pdf = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\figures\workbench_showcase.pdf'
doc.save(out_pdf, deflate=True)
page.get_pixmap(dpi=150).save(r'C:\Users\c\.gemini\antigravity\brain\049ca1d7-5945-440b-a6f4-bd02d6673eb3\scratch\fig4_curated.png')
print('Saved curated 5-panel workbench_showcase.pdf, size:', round(os.path.getsize(out_pdf)/1024, 1), 'KB')
