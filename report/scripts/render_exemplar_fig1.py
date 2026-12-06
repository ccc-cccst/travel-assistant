"""Restore and upgrade the original large-font, icon-rich Figure 1 (architecture.pdf)
with typo fix, 12-City Traceable Data Catalog (V20), and PC & Mobile Atlas Workbench closed loop."""
import fitz, math, os

bak = r'd:\大三上\课程\计算机导论\旅游助手\report\archive\architecture_original.pdf'
out_pdf = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\figures\architecture.pdf'
font_reg = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\fonts\texgyretermes-regular.otf'
font_bold = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\fonts\texgyretermes-bold.otf'
font_it = r'd:\大三上\课程\计算机导论\旅游助手\report\latex\fonts\texgyretermes-italic.otf'

src = fitz.open(bak)
out = fitz.open()
W, H = 1607.0, 714.0
page = out.new_page(width=W, height=H)

page.draw_rect(fitz.Rect(0, 0, W, H), color=None, fill=(1, 1, 1))
page.show_pdf_page(fitz.Rect(0, 0, 1607.0, 568.75), src, 0)

page.insert_font(fontname='TR', fontfile=font_reg)
page.insert_font(fontname='TB', fontfile=font_bold)
page.insert_font(fontname='TI', fontfile=font_it)

# 1. Fix typo 'Intercity Transport + A ccommodation' -> 'Intercity Transport + Accommodation'
page.draw_rect(fitz.Rect(1241, 146, 1563, 173), color=None, fill=(0.8196, 0.9176, 0.7412))
page.insert_text(fitz.Point(1245, 165.5), 'Intercity Transport + Accommodation', fontname='TB', fontsize=19.0, color=(0.082, 0.082, 0.082))

def draw_arrow(p1, p2, color=(0.18, 0.22, 0.28), width=2.2, head=8.5):
    page.draw_line(p1, p2, color=color, width=width)
    ang = math.atan2(p2.y - p1.y, p2.x - p1.x)
    a1 = fitz.Point(p2.x - head * math.cos(ang - 0.52), p2.y - head * math.sin(ang - 0.52))
    a2 = fitz.Point(p2.x - head * math.cos(ang + 0.52), p2.y - head * math.sin(ang + 0.52))
    sh = page.new_shape()
    sh.draw_polyline([a1, p2, a2])
    sh.finish(color=color, fill=color, closePath=True, width=1.0)
    sh.commit()

# 2. Inter-column forward arrows
for x1, x2 in [(403.5, 419.5), (802.5, 818.5), (1201.5, 1217.5)]:
    draw_arrow(fitz.Point(x1, 285), fitz.Point(x2, 285), color=(0.15, 0.15, 0.15), width=2.4, head=7.5)

dark = (0.082, 0.082, 0.082)

# 3. Bottom Left Card: 12-City Traceable Data Catalog (V20)
page.draw_rect(fitz.Rect(20.88, 582.0, 802.08, 678.0), color=dark, fill=(0.910, 0.965, 0.965), width=0.9, radius=0.06)
page.draw_rect(fitz.Rect(35.3, 566.0, 418.0, 595.5), color=dark, fill=(0.149, 0.769, 0.776), width=0.9, radius=0.18)

page.insert_text(fitz.Point(50, 587.0), '12-City Traceable Data Catalog (V20)', fontname='TB', fontsize=19.2, color=dark)
page.insert_text(fitz.Point(38, 617), 'Unified Entity & Schedule Records', fontname='TB', fontsize=16.5, color=dark)
page.insert_text(fitz.Point(38, 638), 'Attractions, restaurants, hotels, intercity trains/flights,', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))
page.insert_text(fitz.Point(38, 657), 'split opening windows (midday closures) & snapshot fares.', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))

page.draw_line(fitz.Point(418, 602), fitz.Point(418, 668), color=(0.55, 0.72, 0.74), width=1.0)
page.insert_text(fitz.Point(434, 617), 'Provenance & Grounding Support', fontname='TB', fontsize=16.5, color=dark)
page.insert_text(fitz.Point(434, 638), 'Canonical IDs, alias resolution & coordinates,', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))
page.insert_text(fitz.Point(434, 657), 'source hashes & timestamps shared by search & audit.', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))

teal_arrow = (0.07, 0.45, 0.47)
draw_arrow(fitz.Point(255, 566), fitz.Point(255, 548.5), color=teal_arrow, width=2.2, head=7.5)
draw_arrow(fitz.Point(610, 582), fitz.Point(610, 548.5), color=teal_arrow, width=2.2, head=7.5)
page.draw_line(fitz.Point(760, 582), fitz.Point(760, 558), color=teal_arrow, width=2.0)
page.draw_line(fitz.Point(760, 558), fitz.Point(865, 558), color=teal_arrow, width=2.0)
draw_arrow(fitz.Point(865, 558), fitz.Point(865, 548.5), color=teal_arrow, width=2.2, head=7.5)

# 4. Bottom Right Card: PC & Mobile Atlas Workbench
page.draw_rect(fitz.Rect(819.36, 582.0, 1585.44, 678.0), color=dark, fill=(0.945, 0.929, 0.973), width=0.9, radius=0.06)
page.draw_rect(fitz.Rect(834.0, 566.0, 1228.0, 595.5), color=dark, fill=(0.737, 0.659, 0.898), width=0.9, radius=0.18)

page.insert_text(fitz.Point(849, 587.0), 'PC & Mobile Atlas Workbench', fontname='TB', fontsize=19.2, color=dark)
page.insert_text(fitz.Point(836, 617), 'Cross-Device Inspection & Action', fontname='TB', fontsize=16.5, color=dark)
page.insert_text(fitz.Point(836, 638), 'PC & mobile timeline/map, weather theme, 18 archives,', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))
page.insert_text(fitz.Point(836, 657), 'explicit trade-offs & official Amap route handoff.', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))

page.draw_line(fitz.Point(1216, 602), fitz.Point(1216, 668), color=(0.72, 0.66, 0.82), width=1.0)
page.insert_text(fitz.Point(1232, 617), 'Interactive Edit & Recovery', fontname='TB', fontsize=16.5, color=dark)
page.insert_text(fitz.Point(1232, 638), 'Manual / AI edits (time shift, meal/hotel swap,', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))
page.insert_text(fitz.Point(1232, 657), 'route reorder) lock bookings & re-verify previews.', fontname='TR', fontsize=15.0, color=(0.14, 0.14, 0.14))

green_arrow = (0.22, 0.46, 0.14)
draw_arrow(fitz.Point(1402, 547.5), fitz.Point(1402, 581.0), color=green_arrow, width=2.4, head=8.0)

# Clean outer-margin return feedback loop
purp = (0.38, 0.25, 0.62)
page.draw_line(fitz.Point(1402, 678), fitz.Point(1402, 700), color=purp, width=2.1, dashes='[6 3] 0')
page.draw_line(fitz.Point(1402, 700), fitz.Point(8.5, 700), color=purp, width=2.1, dashes='[6 3] 0')
page.draw_line(fitz.Point(8.5, 700), fitz.Point(8.5, 415), color=purp, width=2.1, dashes='[6 3] 0')
draw_arrow(fitz.Point(8.5, 415), fitz.Point(20.0, 415), color=purp, width=2.2, head=7.0)

page.draw_rect(fitz.Rect(515, 689, 1085, 709), color=None, fill=(1, 1, 1))
page.insert_text(fitz.Point(524, 703.5), 'User / AI edits & constraint revisions return for re-planning and independent re-verification', fontname='TI', fontsize=14.8, color=purp)

out.save(out_pdf, deflate=True)
page.get_pixmap(dpi=160).save(r'C:\Users\c\.gemini\antigravity\brain\049ca1d7-5945-440b-a6f4-bd02d6673eb3\scratch\fig1_restored.png')
print('Saved crisp large-font architecture.pdf, size:', round(os.path.getsize(out_pdf)/1024, 1), 'KB')
