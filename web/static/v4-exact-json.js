/* Preserve integer JSON tokens across browser review and re-submission. */
(function (scope) {
  "use strict";
  const tokens = /"(?:\\[\s\S]|[^"\\])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
  const integer = /^-?(?:0|[1-9]\d*)$/;
  const stringToken = /"(?:\\[\s\S]|[^"\\])*"/g;
  const fromInteger = token => {
    const exact = BigInt(token);
    return exact >= BigInt(Number.MIN_SAFE_INTEGER) && exact <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(exact) : exact;
  };
  function parse(text) {
    if (typeof text !== "string") return JSON.parse(text);
    const parts = text.match(tokens) || [];
    if (!parts.some(t => integer.test(t) && !Number.isSafeInteger(Number(t)))) return JSON.parse(text);
    // Select a marker absent from every decoded string, including escaped literals.
    const strings = parts.filter(t => t.startsWith('"')).map(t => JSON.parse(t));
    let mark = "\u0000AlgoXRayInteger:";
    while (strings.some(s => s.startsWith(mark))) mark += ":";
    const prepared = text.replace(tokens, token =>
      integer.test(token) && !Number.isSafeInteger(Number(token)) ? JSON.stringify(mark + token) : token);
    return JSON.parse(prepared, (_key, value) =>
      typeof value === "string" && value.startsWith(mark) ? BigInt(value.slice(mark.length)) : value);
  }
  function stringify(value, _replacer, space) {
    if (typeof JSON.rawJSON === "function")
      return JSON.stringify(value, (_key, item) => typeof item === "bigint" ? JSON.rawJSON(item.toString()) : item, space);
    let mark = "\u0000AlgoXRayInteger:";
    for (;;) {
      let collision = false, count = 0;
      const output = JSON.stringify(value, (key, item) => {
        if (key.startsWith(mark) || typeof item === "string" && item.startsWith(mark)) collision = true;
        if (typeof item === "bigint") { count++; return mark + item.toString(); }
        return item;
      }, space);
      if (collision) { mark += ":"; continue; }
      if (!count) return output;
      return output.replace(stringToken, token => {
        const decoded = JSON.parse(token);
        return decoded.startsWith(mark) ? decoded.slice(mark.length) : token;
      });
    }
  }
  scope.AlgoXRayJSON = Object.freeze({parse, stringify, fromInteger});
})(globalThis);
