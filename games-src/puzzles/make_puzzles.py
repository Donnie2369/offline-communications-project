#!/usr/bin/env python3
"""Make the phone-friendly puzzle pages (2026-10-25) from Simon Tatham's Portable Puzzle Collection 1.3.2 (MIT).
   make_puzzles.py <sgt source dir> <built js dir> <output dir>"""
import html, os, re, shutil, sys

SRC, BUILT, OUT = sys.argv[1:4]
R, D = 'right', 'digits'
# key: (title, one line, group, right-click used, keypad)
P = {
 'fifteen':   ('Fifteen', 'The classic sliding puzzle: put the tiles in order', 'easy', False, None),
 'sixteen':   ('Sixteen', 'Slide whole rows and columns to put the numbers in order', 'easy', False, None),
 'flip':      ('Flip', 'Each tap flips a pattern of squares; turn them all off', 'easy', True, None),
 'flood':     ('Flood', 'Fill the board with one colour in as few moves as you can', 'easy', False, None),
 'samegame':  ('Same Game', 'Clear groups of the same colour; bigger groups score more', 'easy', False, None),
 'pegs':      ('Pegs', 'Peg solitaire: jump pegs over each other until one is left', 'easy', False, None),
 'untangle':  ('Untangle', 'Drag the dots until no lines cross', 'easy', False, None),
 'net':       ('Net', 'Turn the tiles so every computer joins one network', 'easy', True, None),
 'netslide':  ('Netslide', 'Like Net, but you slide whole rows and columns', 'easy', False, None),
 'twiddle':   ('Twiddle', 'Turn blocks of numbers to put them in order', 'easy', True, None),
 'inertia':   ('Inertia', 'Slide across the ice to collect every gem; avoid the mines', 'easy', False, None),
 'cube':      ('Cube', 'Roll the cube to pick up all the blue squares', 'easy', False, None),
 'mines':     ('Mines', 'Find the safe squares; this version never makes you guess', 'logic', True, None),
 'solo':      ('Solo', 'Sudoku, in many sizes and difficulty levels', 'numbers', True, D),
 'keen':      ('Keen', 'Fill the grid so each cage makes its sum or product', 'numbers', True, D),
 'towers':    ('Towers', 'Place towers of different heights so the clues see the right number', 'numbers', True, D),
 'unequal':   ('Unequal', 'Fill the grid so every < and > sign is true', 'numbers', True, D),
 'filling':   ('Filling', 'Divide the grid into areas the size of their number', 'numbers', False, D),
 'dominosa':  ('Dominosa', 'Find where every domino lies in a grid of numbers', 'numbers', True, None),
 'magnets':   ('Magnets', 'Place magnets so the + and - counts are right', 'numbers', True, None),
 'pattern':   ('Pattern', 'Paint a hidden picture from the row and column clues', 'logic', True, None),
 'lightup':   ('Light Up', 'Place lights so every square is lit and no two lights see each other', 'logic', True, None),
 'loopy':     ('Loopy', 'Draw one loop that passes the numbers the right number of times', 'logic', True, None),
 'pearl':     ('Pearl', 'Draw one loop through the black and white pearls', 'logic', True, None),
 'bridges':   ('Bridges', 'Join the islands with bridges so every island has its number', 'logic', True, None),
 'tents':     ('Tents', 'Pitch one tent next to every tree', 'logic', True, None),
 'singles':   ('Singles', 'Shade squares so no number repeats in a row or column', 'logic', True, None),
 'unruly':    ('Unruly', 'Black and white squares: no three in a row, equal counts', 'logic', True, None),
 'range':     ('Range', 'Shade squares so each number sees exactly that many squares', 'logic', True, None),
 'slant':     ('Slant', 'Draw a diagonal in every square without making a loop', 'logic', True, None),
 'tracks':    ('Tracks', 'Lay a railway from A to B using the counts on the edges', 'logic', True, None),
 'map':       ('Map', 'Colour the map with four colours so neighbours differ', 'logic', True, None),
 'rect':      ('Rectangles', 'Split the grid into rectangles, one number in each', 'logic', False, None),
 'galaxies':  ('Galaxies', 'Split the grid into shapes that are symmetric about their dot', 'logic', True, None),
 'signpost':  ('Signpost', 'Number the arrows to make one path from start to finish', 'logic', False, None),
 'undead':    ('Undead', 'Place ghosts, vampires and zombies using the mirrors', 'logic', True, 'gvz'),
 'blackbox':  ('Black Box', 'Find the hidden balls by firing lasers into the box', 'logic', True, None),
 'guess':     ('Guess', 'Crack the hidden colour code in as few tries as you can', 'logic', True, None),
}
GROUPS = [('easy', 'Easy to pick up', 'Quick to learn, good for all ages.'),
          ('numbers', 'Number puzzles', 'Sudoku and its cousins. A number pad appears under the puzzle.'),
          ('logic', 'Logic puzzles', 'No guessing needed: every one can be solved by reasoning.')]

os.makedirs(OUT, exist_ok=True)
for name, (title, line, group, right, pad) in P.items():
    js = os.path.join(BUILT, name + '.js')
    assert os.path.exists(js), js
    shutil.copy(js, os.path.join(OUT, name + '.js'))
    raw = open(os.path.join(SRC, 'html', name + '.html'), encoding='latin-1').read()
    first, instructions = raw.split('\n', 1)
    instructions = re.sub(r'<a href="[^"]*"[^>]*>(.*?)</a>', r'\1', instructions, flags=re.S)   # links point at the author's site
    phone = ['<p><strong>On a phone or tablet:</strong> tap where the instructions say "click"; drag works too.']
    if right:
        phone.append(' Where they say <em>right-click</em>, press and hold for half a second, or switch on '
                     '"Tap = right-click" under the puzzle.')
    if pad == D:
        phone.append(' To enter a number, tap a square and then a number on the pad; ✕ clears it.')
    if pad == 'gvz':
        phone.append(' Tap a square, then G (ghost), V (vampire) or Z (zombie) on the pad.')
    phone.append(' Use the menu above the puzzle for other sizes and difficulty levels.</p>')
    padhtml = ''
    if pad:
        keys = [str(i) for i in range(1, 10)] if pad == D else ['G', 'V', 'Z']
        padhtml = ('<div class="keypad" id="keypad">' +
                   ''.join('<button type="button" data-k="%s">%s</button>' % (k, k) for k in keys) +
                   '<button type="button" data-k="Backspace" aria-label="Clear">✕</button></div>')
    page = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><script src="/info/js/compat.js"></script>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} – Puzzles</title><link rel="stylesheet" href="../games.css"><link rel="stylesheet" href="puzzles.css">
<script src="{name}.js"></script>
</head>
<body><div class="wrap">
  <a class="back" href="./">&#8592; Puzzles</a>
  <h1>{html.escape(title)}</h1>
  <p class="how">{html.escape(line)}.</p>
  <div id="puzzle" style="display: none">
    <div class="tools">
      <button type="button" class="ghost" id="new">New</button>
      <button type="button" class="ghost" id="restart">Restart</button>
      <button type="button" class="ghost" id="undo">Undo</button>
      <button type="button" class="ghost" id="redo">Redo</button>
      <button type="button" class="ghost" id="solve">Solve</button>
      <select id="gametype" aria-label="Size and difficulty"></select>
    </div>
    <div class="board"><div id="resizable" style="position:relative; left:0; top:0">
      <canvas style="display: block" id="puzzlecanvas" width="1" height="1" tabindex="1" aria-label="{html.escape(title)} puzzle"></canvas>
      <div id="statusbarholder" style="display: block"></div>
    </div></div>
    {padhtml}
    {'<label class="opt"><input type="checkbox" id="rightmode"> Tap = right-click</label>' if right else ''}
    <div hidden><button type="button" id="specific">Game ID</button><button type="button" id="random">Seed</button>
      <a id="permalink-desc">id</a><a id="permalink-seed">seed</a></div>
  </div>
  <div id="apology" class="msg">Loading the puzzle… If it never appears, this browser is too old for it; try another game.</div>
  <details open><summary>How to play</summary>
  {''.join(phone)}
  {instructions}
  </details>
  <p class="credit">From Simon Tatham's Portable Puzzle Collection (free software, MIT licence). <a href="credits.html">Credits</a></p>
</div>
<script src="phone.js"></script>
</body></html>
'''
    open(os.path.join(OUT, name + '.html'), 'w', encoding='utf-8').write(page)

# the list page
groups_html = []
for key, gtitle, gnote in GROUPS:
    items = [(n, v) for n, v in P.items() if v[2] == key]
    tiles = ''.join(f'<a class="game" href="{n}.html"><strong>{html.escape(v[0])}</strong><span>{html.escape(v[1])}</span></a>'
                    for n, v in items)
    groups_html.append(f'<h2>{gtitle} <small>({len(items)})</small></h2><p class="note">{gnote}</p><div class="games">{tiles}</div>')
index = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><script src="/info/js/compat.js"></script>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Puzzles</title><link rel="stylesheet" href="../games.css"><link rel="stylesheet" href="puzzles.css">
</head>
<body><div class="wrap list">
  <a class="back" href="/info/entertainment/#games">&#8592; Games</a>
  <h1>Puzzles</h1>
  <p class="how">{len(P)} puzzle games. Each one makes a new puzzle every time, in many sizes and levels, so they never run out. All work with no internet.</p>
  {''.join(groups_html)}
  <p class="credit">From Simon Tatham's Portable Puzzle Collection, free software under the MIT licence. <a href="credits.html">Credits and licence</a></p>
</div></body></html>
'''
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(index)
lic = open(os.path.join(SRC, 'LICENCE'), encoding='latin-1').read()
credits = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Puzzles: credits</title><link rel="stylesheet" href="../games.css"></head>
<body><div class="wrap"><a class="back" href="./">&#8592; Puzzles</a><h1>Credits</h1>
<p>These puzzles are Simon Tatham's Portable Puzzle Collection, version 1.3.2, built for this server's offline website
(phone controls and page layout added for the shelter, 2026). It is free software under this licence:</p>
<pre style="white-space: pre-wrap; font-size: 14px">{html.escape(lic)}</pre></div></body></html>
'''
open(os.path.join(OUT, 'credits.html'), 'w', encoding='utf-8').write(credits)
shutil.copy(os.path.join(SRC, 'LICENCE'), os.path.join(OUT, 'LICENCE.txt'))
print(len(P), 'puzzles written to', OUT)
