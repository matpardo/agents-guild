var boardRefresh = null;

export function setBoardRefresh(fn) {
  boardRefresh = fn;
}

export function refreshBoard() {
  if (boardRefresh === null) {
    throw new Error("board refresh is not set");
  }
  boardRefresh();
}
