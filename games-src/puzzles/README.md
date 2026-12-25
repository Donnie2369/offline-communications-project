# Puzzle collection (Simon Tatham's Portable Puzzle Collection 1.3.2, MIT)

Built for the offline website on 2026-10-25. `build.sh` rebuilds `site/info/games/puzzles/` from source.

Changes from the original 1.3.2 (`sgt-puzzles-1.3.2-kj6ttn.patch`), all for a newer Emscripten (3.1.6):
- `Pointer_stringify` → `UTF8ToString` (removed from Emscripten);
- `main()` renamed and started through `puzzle_start()`, because Emscripten now drops an unexported `main`;
- `setCapture` only where it exists (Firefox-only; it threw an error in Chrome and Safari on every click);
- `initPuzzle` kept from the optimiser.

Added for phones (`phone.js`, `puzzles.css`, page layout from `make_puzzles.py`): touch (tap, drag, press-and-hold = right-click,
a "Tap = right-click" switch), a number pad for the number puzzles, and fitting the puzzle to the screen.
Built as plain JavaScript (no WebAssembly) so older phones can run it; about 200 KB per puzzle.
