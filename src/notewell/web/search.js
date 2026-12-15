/* Notewell search: mirrors notewell/search.py so the prebuilt index works client-side. */
(function (root) {
  "use strict";
  var STOP = {};
  ("a an and are as at be but by for if in into is it no not of on or such that the their " +
    "then there these they this to was will with").split(" ").forEach(function (w) { STOP[w] = 1; });

  function fold(s) {
    return String(s).normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }
  function stem(t) {
    if (t.length > 5 && /ing$/.test(t)) return t.slice(0, -3);
    if (t.length > 4 && /ed$/.test(t)) return t.slice(0, -2);
    if (t.length > 3 && /s$/.test(t) && !/ss$/.test(t)) return t.slice(0, -1);
    return t;
  }
  function rawTokens(text) {
    return (fold(text).match(/[a-z0-9]+/g) || []).filter(function (t) { return !STOP[t]; });
  }
  function search(index, query, limit) {
    var terms = rawTokens(query);
    if (!terms.length) return [];
    var keys = Object.keys(index.index);
    var scores = null;
    for (var i = 0; i < terms.length; i++) {
      var raw = terms[i], exact = stem(raw), part = {};
      for (var k = 0; k < keys.length; k++) {
        var key = keys[k], factor;
        if (key === exact) factor = 1;
        else if (i === terms.length - 1 && key.indexOf(raw) === 0) factor = 0.5;
        else continue;
        var entry = index.index[key];
        for (var p = 0; p < entry[1].length; p++) {
          var d = entry[1][p][0];
          part[d] = (part[d] || 0) + factor * entry[0] * entry[1][p][1];
        }
      }
      if (scores === null) scores = part;
      else {
        var merged = {};
        Object.keys(scores).forEach(function (d) { if (d in part) merged[d] = scores[d] + part[d]; });
        scores = merged;
      }
      if (!Object.keys(scores).length) return [];
    }
    var docs = index.docs;
    var r4 = function (x) { return Math.round(x * 10000) / 10000; };
    return Object.keys(scores).map(function (d) { return [Number(d), scores[d]]; })
      .sort(function (a, b) {
        var sa = r4(a[1]), sb = r4(b[1]);
        if (sa !== sb) return sb - sa;
        return docs[a[0]].id < docs[b[0]].id ? -1 : docs[a[0]].id > docs[b[0]].id ? 1 : 0;
      })
      .slice(0, limit === undefined ? 10 : limit)
      .map(function (e) {
        var doc = docs[e[0]];
        return { id: doc.id, title: doc.title, tags: doc.tags, snippet: doc.snippet, score: r4(e[1]) };
      });
  }
  var api = { fold: fold, stem: stem, rawTokens: rawTokens, search: search };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.NotewellSearch = api;
})(typeof self !== "undefined" ? self : this);
