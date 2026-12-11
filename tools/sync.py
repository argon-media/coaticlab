#!/usr/bin/env python3
"""
Sync the CoaticLab site from a Claude Design export.

Usage:
    python3 tools/sync.py /path/to/unzipped-export-dir

The export is a multi-page Claude Design project: each page is a standalone
`.dc.html` rendered client-side by `support.js`. This script copies the pages,
components, runtime and assets into the repo, rewrites the in-page `goto()`
FILES map to clean URLs, regenerates vercel.json rewrites, and re-applies the
repo-only overrides that the design source does not (yet) contain.

Repo-only overrides applied here (keep in sync with README):
  1. Header logo -> real link to "/" (design ships href="#")
  2. Home: process video forced muted (design ships muted=0)
  3. Home: Instagram tiles -> the real @coaticlab images in assets/instagram/
  4. Home: remove the "Learn About Us" button from the family section

If a future export already contains one of these, its counter prints 0 and the
override can be retired from this script.
"""
import os, re, sys, json, glob, shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
if not EX or not os.path.isdir(EX):
    sys.exit('usage: python3 tools/sync.py /path/to/unzipped-export-dir')

# page key -> (source file in export, output file in repo, clean URL)
PAGES = [
    ('home',        'Home.dc.html',             'index.html',              '/'),
    ('ppf',         'PPF.dc.html',              'ppf.dc.html',             '/ppf'),
    ('ceramic',     'Ceramic Coatings.dc.html', 'ceramic.dc.html',         '/ceramic'),
    ('tint',        'Window Tint.dc.html',      'tint.dc.html',            '/tint'),
    ('commercial',  'Commercial Tint.dc.html',  'commercial-tint.dc.html', '/commercial-tint'),
    ('correction',  'Paint Correction.dc.html', 'correction.dc.html',      '/correction'),
    ('trifecta',    'Trifecta Package.dc.html', 'trifecta.dc.html',        '/trifecta'),
    ('tesla',       'Tesla.dc.html',            'tesla.dc.html',           '/tesla'),
    ('about',       'About.dc.html',            'about.dc.html',           '/about'),
    ('projects',    'Projects.dc.html',         'projects.dc.html',        '/projects'),
    ('reviews',     'Reviews.dc.html',          'reviews.dc.html',         '/reviews'),
    ('contact',     'Contact.dc.html',          'contact.dc.html',         '/contact'),
]

# The standalone Gallery page was merged into Projects (Sep 2026 export: the nav's
# "Gallery" link now maps to Projects.dc.html, which carries "Fresh From The Studio").
# Keep the nav.gallery key working by aliasing it to the Projects clean URL.
CLEAN_MAP = ('var FILES = {' + ','.join(f"{k}:'{url}'" for k, _s, _d, url in PAGES)
             + ",gallery:'/projects'}")
FILES_RE = re.compile(r'var FILES = \{[^}]*\}')
IG_RE = re.compile(r'(href="https://www\.instagram\.com/p/([A-Za-z0-9_-]+)/"[^>]*>\s*<img src=")assets/[A-Za-z0-9._-]+(")')
LEARN_RE = re.compile(r'\s*<a href="#" onClick="\{\{ nav\.about \}\}"[^>]*>Learn About Us</a>')

print(f'export: {EX}\nrepo:   {REPO}\n')
for key, src, dest, _url in PAGES:
    p = os.path.join(EX, src)
    if not os.path.isfile(p):
        print(f'  !! missing in export: {src}  (skipped)')
        continue
    s = open(p, encoding='utf-8').read()

    if not FILES_RE.search(s):
        print(f'  !! no goto FILES map in {src}')
    s = FILES_RE.sub(CLEAN_MAP, s)

    n_logo = s.count('href="#" onClick="{{ nav.home }}"')
    s = s.replace('href="#" onClick="{{ nav.home }}"', 'href="/" onClick="{{ nav.home }}"')

    # repo-only mobile overrides: load mobile-overrides.css right after the design's
    # mobile.css so our mobile-only fixes win (design's mobile.css is never edited).
    if 'mobile.css' in s and 'mobile-overrides.css' not in s:
        s = s.replace('<link rel="stylesheet" href="mobile.css">',
                      '<link rel="stylesheet" href="mobile.css">\n'
                      '  <link rel="stylesheet" href="mobile-overrides.css">', 1)

    # favicon: drop the design's external (coaticlab.com) icon links and self-host
    s = re.sub(r'\s*<link[^>]*href="https://www\.coaticlab\.com/[^"]*cropped-coatic-labs[^"]*"[^>]*>', '', s)
    VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1">'
    if 'favicon-32.png' not in s:
        s = s.replace(VIEWPORT, VIEWPORT +
            '\n<link rel="icon" type="image/png" sizes="32x32" href="/assets/favicon-32.png">'
            '\n<link rel="icon" type="image/png" sizes="192x192" href="/assets/favicon-192.png">'
            '\n<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">', 1)

    extra = ''
    if key == 'home':
        n_mute = s.count('muted=0')
        s = s.replace('muted=0', 'muted=1')
        s, n_ig = IG_RE.subn(lambda m: m.group(1) + 'assets/instagram/' + m.group(2) + '.jpg' + m.group(3), s)
        s, n_learn = LEARN_RE.subn('', s)
        extra = f'  muted={n_mute} ig={n_ig} learnAboutRemoved={n_learn}'
    elif key == 'tint':
        # Recent Tint Work: tint-truck-door.jpg is the same grey Raptor door as the
        # newly added tint-build-6280.jpg (duplicate row); show the Civic shot instead.
        n_civic = s.count('assets/tint-truck-door.jpg')
        s = s.replace('assets/tint-truck-door.jpg', 'assets/tint-civic.png')
        extra = f'  truckDoor->civic={n_civic}'
    elif key == 'correction':
        # Hero: the GT3 banner ships anchored to the bottom (object-position ...100%),
        # which clips the car's roof on tall/wide screens. Center it vertically (70%) so
        # the whole car stays in frame at every viewport size.
        s, n_hero = re.subn(
            r'(<img src="assets/banner-correction[^"]*"[^>]*object-position:)[^;"]*',
            r'\g<1>60% 70%', s)
        extra = f'  heroObjPos={n_hero}'

    open(os.path.join(REPO, dest), 'w', encoding='utf-8').write(s)
    print(f'  {dest:26} logoLinks={n_logo}{extra}')

# runtime + shared components (reviews widgets, video player, mobile responsive
# overrides). mobile.css/mobile.js carry the design's mobile fixes and are linked
# from every page's <head>; without them the live site has no mobile styles.
comps = ['support.js', 'VideoPlayer.dc.html', 'mobile.css', 'mobile.js'] + sorted(
    os.path.basename(p) for p in glob.glob(os.path.join(EX, 'GoogleReviews*.dc.html')))
for c in comps:
    src_c = os.path.join(EX, c)
    if os.path.isfile(src_c):
        shutil.copy(src_c, os.path.join(REPO, c))
print('\ncomponents:', ', '.join(comps))

# Mobile hero height (repo-only override): the design ships the mobile hero at
# `calc(100svh + 64px)` (taller than the screen), which pushes the text far below
# the car with a big gap. Shrink it so the whole hero fits one screen and the text
# sits close to the image. Desktop heroes are intentionally left unchanged.
mcss = os.path.join(REPO, 'mobile.css')
if os.path.isfile(mcss):
    m = open(mcss, encoding='utf-8').read()
    m2 = m.replace('[data-mhero] { min-height: calc(100svh + 64px);',
                   '[data-mhero] { min-height: calc(100svh - 150px);')
    if m2 != m:
        open(mcss, 'w', encoding='utf-8').write(m2)
        print('mobile.css: hero height 100svh+64px -> 100svh-150px')
    else:
        print('mobile.css: hero-height rule not found (design may have changed it)')

# assets (additive: never delete assets/instagram/ or other repo-only files).
# Content-only exports (e.g. the Dec 2026 award-copy update) ship NO assets/
# folder: the repo's already-committed assets carry over, so just skip the copy.
adir = os.path.join(REPO, 'assets')
os.makedirs(adir, exist_ok=True)
n_assets = 0
ex_assets = os.path.join(EX, 'assets')
if os.path.isdir(ex_assets):
    for f in os.listdir(ex_assets):
        sp = os.path.join(ex_assets, f)
        if os.path.isfile(sp):
            shutil.copy(sp, os.path.join(adir, f)); n_assets += 1
    print(f'assets synced: {n_assets}')
else:
    print('assets: no assets/ in export (content-only update) — repo assets kept')

# Downscale the "Choose Your Coverage" diagram PNGs. The design ships them at
# 1024x1024 (~900KB), but they display ~310px wide; at full size iOS Safari hits
# its image-decode memory budget and renders them BLANK on phones (fine on desktop).
# Resize to 640px so they decode on mobile. (Runs every sync; idempotent.)
COVER_MAX = 640
try:
    from PIL import Image
    n_shrunk = 0
    for pat in ('ppf-pkg-*.png', 'tint-diagram-*.png'):
        for fp in glob.glob(os.path.join(adir, pat)):
            im = Image.open(fp); w, h = im.size
            if max(w, h) <= COVER_MAX:
                continue
            sc = COVER_MAX / max(w, h)
            im.convert('RGB').resize((round(w * sc), round(h * sc)),
                                     Image.LANCZOS).save(fp, 'PNG', optimize=True)
            n_shrunk += 1
    print(f'coverage PNGs downscaled to {COVER_MAX}px: {n_shrunk}')
except ImportError:
    print('  !! Pillow not installed: coverage PNGs NOT downscaled (iOS may blank them)')

# uploads/: the export ships a large WP-style media library; copy ONLY the files
# actually referenced by the pages (gallery "Fresh From The Studio", etc.)
udir = os.path.join(REPO, 'uploads')
os.makedirs(udir, exist_ok=True)
ref_re = re.compile(r"(?<!wp-content/)uploads/([^'\"<>]+?\.(?:jpg|jpeg|png|webp|gif|mp4))")
refs = set()
for _k, _s, dest, _url in PAGES:
    fp = os.path.join(REPO, dest)
    if os.path.isfile(fp):
        refs.update(ref_re.findall(open(fp, encoding='utf-8').read()))
n_up = 0
for fn in sorted(refs):
    sp = os.path.join(EX, 'uploads', fn)
    if os.path.isfile(sp):
        shutil.copy(sp, os.path.join(udir, fn)); n_up += 1
    else:
        print(f'  !! uploads file missing in export: {fn}')
print(f'uploads synced: {n_up} (of {len(refs)} referenced)')

# "Fresh From The Studio" (now on the Projects page): the Green Matte Audi build
# (full-body matte PPF, matte ceramic coating, window tint) belongs in all three categories.
gp = os.path.join(REPO, 'projects.dc.html')
if os.path.isfile(gp):
    g = open(gp, encoding='utf-8').read()
    AUDI_VID = '1215367940'
    added = []
    for title in ['Paint Protection Film', 'Ceramic Coating', 'Window Tint']:
        m = re.search(r"title: '" + re.escape(title) + r"', vids: \[([^\]]*)\]", g)
        if m and AUDI_VID not in m.group(1):
            g = g[:m.start(1)] + "'" + AUDI_VID + "', " + m.group(1) + g[m.end(1):]
            added.append(title)
    if added:
        open(gp, 'w', encoding='utf-8').write(g)
    print(f'projects gallery: Green Matte Audi video added to {added or "(already present)"}')

# Retire the standalone gallery page (merged into Projects).
stale = os.path.join(REPO, 'gallery.dc.html')
if os.path.isfile(stale):
    os.remove(stale)
    print('removed stale gallery.dc.html (merged into Projects)')

rewrites = [{"source": url, "destination": '/' + dest}
            for _k, _s, dest, url in PAGES if url != '/']
# Gallery was merged into Projects; 301 the old standalone URL so bookmarks/SEO survive.
redirects = [{"source": "/gallery", "destination": "/projects", "permanent": True}]
open(os.path.join(REPO, 'vercel.json'), 'w').write(
    json.dumps({"rewrites": rewrites, "redirects": redirects}, indent=2))
print(f'vercel.json: {len(rewrites)} clean-URL rewrites, {len(redirects)} redirect')
print('\nDone. Verify locally, then commit + `vercel deploy --prod`.')
