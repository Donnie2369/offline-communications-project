/* Computer player for Chess (2026-10-25): runs js-chess-engine (MIT) away from the page so the board never freezes. */
importScripts('engine.js');
onmessage = function (e) {
  try {
    var g = new jsChessEngine.Game(e.data.board);
    var level = e.data.level;
    var res = g.ai({level: level, randomness: level <= 2 ? 60 : (level === 3 ? 20 : 0)});
    postMessage({ok: true, move: res.move, board: g.exportJson()});
  } catch (err) { postMessage({ok: false, error: String(err)}); }
};
