import { sessionToken } from "./session.js";

export function askUrl(askId, action) {
  return "/api/asks/" + askId + "/" + action;
}

export function prUrl(ref, action) {
  var parts = ref.split("#");
  return "/api/prs/" + parts[0] + "/" + parts[1] + "/" + action;
}

export function noticeUrl(noticeId, action) {
  return "/api/notices/" + noticeId + "/" + action;
}

export function memoryUrl(party, seq) {
  return "/api/memory/" + party + "/" + seq + "/rm";
}

export function adventurerDismissUrl(adventurerId) {
  return "/api/adventurers/" + adventurerId + "/dismiss";
}

export function partyHandoffUrl(party) {
  return "/api/parties/" + party + "/hand-off";
}

export function partyReviveUrl(party) {
  return "/api/parties/" + party + "/revive";
}

export function partyGotoUrl(party) {
  return "/api/parties/" + party + "/goto";
}

export function adventurerReviveUrl(adventurerId) {
  return "/api/adventurers/" + adventurerId + "/revive";
}

export function taskMoveUrl(quest, tid) {
  return "/api/quests/" + quest + "/tasks/" + tid + "/move";
}

export function realmInboxActionUrl(fileId, action) {
  return "/api/realm/inbox/" + fileId + "/" + action;
}

export function errorMessage(body) {
  if (body && typeof body.error === "string") {
    return body.error;
  }
  return "request failed";
}

export function apiGet(url) {
  if (sessionToken() === null) {
    return Promise.resolve({ ok: false, status: 403 });
  }
  return fetch(url, { headers: { "X-Guild-Token": sessionToken() } });
}

export function sendPost(url, payload) {
  return fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Guild-Token": sessionToken(),
    },
    body: JSON.stringify(payload),
  })
    .then(function (response) {
      return response.json().then(
        function (body) {
          return { ok: response.ok, body: body };
        },
        function () {
          return { ok: false, body: null };
        }
      );
    })
    .catch(function () {
      return { ok: false, body: null };
    });
}

export var NO_SESSION_MESSAGE = "session token missing, reopen the URL printed by guild web";
