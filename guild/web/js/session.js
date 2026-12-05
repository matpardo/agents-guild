function readToken() {
  var match = /^#t=([A-Za-z0-9_-]+)$/.exec(window.location.hash);
  if (match === null) {
    try {
      return window.sessionStorage.getItem("guild-token");
    } catch (error) {
      return null;
    }
  }
  try {
    window.sessionStorage.setItem("guild-token", match[1]);
  } catch (error) {
    console.error(error);
  }
  window.history.replaceState(null, "", window.location.pathname + window.location.search);
  return match[1];
}

export var TOKEN_HASH_PATTERN = /^#t=[A-Za-z0-9_-]+$/;

var currentToken = readToken();

export function sessionToken() {
  return currentToken;
}

export function refreshToken() {
  currentToken = readToken();
}
